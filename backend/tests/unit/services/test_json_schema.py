"""FR-APP-03: which schemas can be registered and how a mismatch is reported."""

import time

from webhooks.services.json_schema import UNSUPPORTED, schema_errors, schema_problem

INVOICE = {
    "type": "object",
    "required": ["invoice_id"],
    "properties": {"invoice_id": {"type": "string"}, "lines": {"type": "array"}},
}


def test_a_valid_schema_has_no_problem() -> None:
    assert schema_problem(INVOICE) is None


def test_an_invalid_schema_is_refused() -> None:
    assert schema_problem({"type": "not-a-type"}) is not None


def test_remote_references_are_refused() -> None:
    assert schema_problem({"$ref": "https://example.com/s.json"}) is not None
    assert schema_problem({"$defs": {"a": {}}, "$ref": "#/$defs/a"}) is None


def test_errors_name_the_field_in_the_c83_style() -> None:
    assert schema_errors(INVOICE, {"invoice_id": "in_1"}) == []
    errors = schema_errors(INVOICE, {"invoice_id": 42})
    assert [(e["field"], e["code"]) for e in errors] == [("data.invoice_id", "schema_mismatch")]
    missing = schema_errors(INVOICE, {})
    assert [e["field"] for e in missing] == ["data"]


# P1-03: a tenant's regex runs in linear time, so one message cannot pin the event loop.
EVIL = "^(a+)+$"  # exponential on Python's backtracking `re` (24 chars took 2 s)


def test_a_catastrophic_pattern_stays_linear() -> None:
    schema = {"properties": {"s": {"type": "string", "pattern": EVIL}}}
    assert schema_problem(schema) is None
    started = time.perf_counter()
    errors = schema_errors(schema, {"s": "a" * 20_000 + "!"})
    assert time.perf_counter() - started < 1.0
    assert [e["field"] for e in errors] == ["data.s"]


def test_pattern_properties_also_stay_linear() -> None:
    schema = {"patternProperties": {EVIL: {}}, "additionalProperties": False}
    started = time.perf_counter()
    errors = schema_errors(schema, {"a" * 20_000 + "!": 1})
    assert time.perf_counter() - started < 1.0
    assert len(errors) == 1


def test_lookaround_and_backreferences_are_refused_on_save() -> None:
    for pattern in ("(?=a)a", "(?<!b)a", "(a)\\1"):
        assert schema_problem({"type": "string", "pattern": pattern}) is not None


def test_a_schema_saved_before_the_check_reports_one_clear_error() -> None:
    old = {"type": "string", "pattern": "(?=a)a"}  # stored before P1-03
    assert schema_errors(old, "a") == [
        {"field": "data", "code": "schema_mismatch", "message": UNSUPPORTED}
    ]


def test_a_dangling_local_reference_is_refused_on_save() -> None:
    assert schema_problem({"$ref": "#/$defs/missing"}) is not None


def test_array_indexes_render_in_brackets() -> None:
    schema = {"items": {"properties": {"id": {"type": "string"}}}}
    [error] = schema_errors(schema, [{"id": "a"}, {"id": 1}])
    assert error["field"] == "data[1].id"


def test_a_pattern_too_large_to_compile_is_refused_on_save() -> None:
    assert schema_problem({"type": "string", "pattern": "[\\p{L}\\p{N}]{300}"}) is not None
