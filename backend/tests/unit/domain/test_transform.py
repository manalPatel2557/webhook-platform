"""Unit tests for declarative JSON transformations (FR-TRN-01, FR-TRN-02, D6)."""

from datetime import UTC, datetime

import pytest

from webhooks.domain.transform import (
    MAX_TEMPLATE_BYTES,
    MAX_TEMPLATE_DEPTH,
    TransformError,
    apply_template,
    build_transformed_envelope,
    validate_template,
)


def test_validate_template_accepts_constants_paths_and_lists() -> None:
    tpl = {
        "order": {"$path": "order.id"},
        "first_item": {"$path": "items.0.sku"},
        "tags": ["billing", {"$path": "tier"}],
        "meta": {"source": "webhooks", "live": True, "count": 2, "extra": None},
    }
    assert validate_template(tpl) is None


def test_validate_template_rejects_bad_types_operators_size_and_depth() -> None:
    assert validate_template(["not", "an", "object"]) is not None
    assert validate_template({"$exec": "os.system('id')"}) is not None
    assert validate_template({"nested": {"$path": "a.b", "extra": 1}}) is not None
    assert validate_template({"bad": {"$path": "../etc/passwd"}}) is not None
    assert validate_template({"bad": {"$path": ""}}) is not None

    oversized = {"big": "x" * MAX_TEMPLATE_BYTES}
    assert validate_template(oversized) is not None

    deep: dict[str, object] = {"leaf": {"$path": "ok"}}
    for _ in range(MAX_TEMPLATE_DEPTH):
        deep = {"wrap": deep}
    assert validate_template(deep) is not None


def test_apply_template_resolves_paths_and_raises_on_missing() -> None:
    tpl = {
        "id": {"$path": "invoice.id"},
        "amount": {"$path": "lines.1.amount"},
        "kind": "invoice",
    }
    data = {"invoice": {"id": "inv_1"}, "lines": [{"amount": 5}, {"amount": 9}]}
    assert apply_template(tpl, data) == {"id": "inv_1", "amount": 9, "kind": "invoice"}

    with pytest.raises(TransformError):
        apply_template(tpl, {"invoice": {"id": "inv_1"}, "lines": [{"amount": 5}]})


def test_build_transformed_envelope_enforces_256kib_cap() -> None:
    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
    env = build_transformed_envelope(
        "order.created", now, {"id": {"$path": "id"}, "fixed": 42}, {"id": "o_1"}
    )
    assert b'"type":"order.created"' in env
    assert b'"id":"o_1"' in env
    assert b'"fixed":42' in env

    huge_tpl = {"a": {"$path": "blob"}, "b": {"$path": "blob"}}
    with pytest.raises(TransformError):
        build_transformed_envelope("order.created", now, huge_tpl, {"blob": "x" * 150_000})


def test_validate_template_caps_path_selectors() -> None:
    ok = {f"k{i}": {"$path": "a"} for i in range(64)}
    assert validate_template(ok) is None
    too_many = {f"k{i}": {"$path": "a"} for i in range(65)}
    assert "selectors" in (validate_template(too_many) or "")
