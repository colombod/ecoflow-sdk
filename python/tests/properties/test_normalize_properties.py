"""Property tests for MQTT envelope normalisation (lean/EcoflowModel/Normalize.lean)."""

from __future__ import annotations

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from ecoflow.transport.payload import TYPE_CODE_PREFIX, normalize_quota_payload

scalars = st.one_of(
    st.none(), st.booleans(), st.integers(), st.floats(allow_nan=False), st.text()
)
json_values: st.SearchStrategy[Any] = st.recursive(
    scalars,
    lambda inner: st.one_of(
        st.lists(inner, max_size=3),
        st.dictionaries(st.text(max_size=5), inner, max_size=3),
    ),
    max_leaves=10,
)
envelope_keys = {"params", "param"}
inner_keys = st.text(max_size=8).filter(lambda k: k not in envelope_keys)
inner_objects = st.dictionaries(inner_keys, json_values, max_size=5)
metadata = st.fixed_dictionaries(
    {}, optional={"id": st.integers(), "version": st.text(), "timestamp": st.integers()}
)


@given(value=st.one_of(scalars, st.lists(json_values, max_size=3)))
def test_normalize_non_object_is_empty(value: Any) -> None:
    """Total on all JSON: a value that is not an object normalises to {}.

    Lean: EcoflowModel.Normalize.normalize_non_object, normalize_is_object
    """
    assert normalize_quota_payload(value) == {}


@given(payload=st.dictionaries(st.text(max_size=8), json_values, max_size=6))
def test_normalize_flat_identity(payload: dict[str, Any]) -> None:
    """Payloads without a params/param object pass through unchanged.

    Lean: EcoflowModel.Normalize.normalize_flat_id
    """
    inner = payload.get("params", payload.get("param"))
    if not isinstance(inner, dict):
        assert normalize_quota_payload(payload) == payload


@given(
    func=st.integers(min_value=0, max_value=99),
    cmd=st.integers(min_value=0, max_value=99),
    inner=inner_objects,
    meta=metadata,
    key=st.sampled_from(["params", "param"]),
)
def test_normalize_plug_layout(
    func: int, cmd: int, inner: dict[str, Any], meta: dict[str, Any], key: str
) -> None:
    """{cmdFunc f, cmdId i, params m} → {"f_i.k": v}; metadata dropped, values kept.

    Lean: EcoflowModel.Normalize.normalize_plug_layout, prefixKeys_keys,
    prefixKeys_lookup, prefixKeys_length
    """
    payload = {**meta, "cmdFunc": func, "cmdId": cmd, key: inner}
    out = normalize_quota_payload(payload)
    prefix = f"{func}_{cmd}."
    assert out == {prefix + k: v for k, v in inner.items()}
    assert len(out) == len(inner)
    for k, v in inner.items():
        assert out[prefix + k] == v


@given(
    type_code=st.one_of(st.sampled_from(sorted(TYPE_CODE_PREFIX)), st.text(max_size=8)),
    inner=inner_objects,
)
def test_normalize_typecode_layout(type_code: str, inner: dict[str, Any]) -> None:
    """A string typeCode wins over cmdFunc/cmdId and maps through TYPE_CODE_PREFIX.

    Lean: EcoflowModel.Normalize.normalize_typecode_layout
    """
    payload = {"typeCode": type_code, "cmdFunc": 2, "cmdId": 1, "params": inner}
    prefix = TYPE_CODE_PREFIX.get(type_code, type_code) + "."
    assert normalize_quota_payload(payload) == {prefix + k: v for k, v in inner.items()}


@given(params=inner_objects, param=inner_objects)
def test_params_over_param(params: dict[str, Any], param: dict[str, Any]) -> None:
    """Lean: EcoflowModel.Normalize.params_over_param"""
    assert normalize_quota_payload({"params": params, "param": param}) == params


@given(
    inner=inner_objects,
    envelope=st.sampled_from(
        [{}, {"cmdFunc": 2, "cmdId": 1}, {"typeCode": "pdStatus"}, {"typeCode": "x"}]
    ),
)
def test_normalize_idempotent_given_precondition(
    inner: dict[str, Any], envelope: dict[str, Any]
) -> None:
    """Idempotent when the unwrapped keys do not form a new envelope.

    Lean: EcoflowModel.Normalize.normalize_idem
    """
    once = normalize_quota_payload({**envelope, "params": inner})
    assert normalize_quota_payload(once) == once


def test_normalize_not_idempotent_on_nested_envelope() -> None:
    """The precondition is needed (the model's #guard counter-example)."""
    payload = {"params": {"params": {"x": 1}}}
    once = normalize_quota_payload(payload)
    assert normalize_quota_payload(once) != once
