"""FR-APP-03: which schemas can be registered and how a mismatch is reported."""

from webhooks.services.json_schema import schema_errors, schema_problem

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
