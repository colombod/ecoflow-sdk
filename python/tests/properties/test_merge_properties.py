"""Property tests for the telemetry merge (lean/EcoflowModel/Merge.lean).

Generated trees use keys without dots and contain no empty dicts, the two
assumptions in the model's header. ``test_dotted_flat_key_keeps_receipt_time``
shows what happens when a flat key contains a dot.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from ecoflow.telemetry import TelemetryState
from tests.properties._model import compatible, leaves, merge, stamped, touches

T0 = datetime(2026, 1, 1, tzinfo=UTC)
T1 = datetime(2026, 1, 1, 0, 0, 1, tzinfo=UTC)
T2 = datetime(2026, 1, 1, 0, 0, 2, tzinfo=UTC)

keys = st.sampled_from(["a", "b", "c", "d"])
scalars = st.one_of(st.integers(-5, 5), st.none(), st.booleans())
trees: st.SearchStrategy[dict[str, Any]] = st.recursive(
    st.dictionaries(keys, scalars, min_size=1, max_size=3),
    lambda inner: st.dictionaries(
        keys, st.one_of(scalars, inner), min_size=1, max_size=3
    ),
    max_leaves=12,
)


def _state(*payloads: dict[str, Any]) -> TelemetryState:
    state = TelemetryState()
    for i, payload in enumerate(payloads):
        state = state.updated(
            payload, received_at=datetime(2025, 1, 1, 0, 0, i, tzinfo=UTC)
        )
    return state


@given(s=trees, d=trees)
def test_updated_matches_model(s: dict[str, Any], d: dict[str, Any]) -> None:
    """Python's merge equals the model's leaf merge, values and receipt times.

    Lean: EcoflowModel.Merge.updated, get_merge
    """
    before = _state(s)
    after = before.updated(d, received_at=T1)
    old = stamped(leaves(before.values), before.field_received_at)
    new = {q: (v, T1) for q, v in leaves(d).items()}
    assert stamped(leaves(after.values), after.field_received_at) == merge(old, new)
    assert set(after.field_received_at) == {".".join(q) for q in leaves(after.values)}


@given(s=trees, d=trees)
def test_merge_right_bias_and_no_loss(s: dict[str, Any], d: dict[str, Any]) -> None:
    """Incoming leaves win with the new time; untouched leaves keep value and time;
    leaves under a replaced subtree are gone (no stale time).

    Lean: EcoflowModel.Merge.updated_right_bias, updated_untouched,
    updated_forgets_replaced
    """
    before = _state(s)
    after = before.updated(d, received_at=T1)
    old = stamped(leaves(before.values), before.field_received_at)
    new = stamped(leaves(after.values), after.field_received_at)
    incoming = leaves(d)
    for q, v in incoming.items():
        assert new[q] == (v, T1)
    for q, value_and_time in old.items():
        if q in incoming:
            continue
        if touches(incoming, q):
            assert q not in new
        else:
            assert new[q] == value_and_time


@given(s=trees, d=trees)
def test_merge_idempotent(s: dict[str, Any], d: dict[str, Any]) -> None:
    """Lean: EcoflowModel.Merge.updated_idem_values, merge_idem"""
    once = _state(s).updated(d, received_at=T1)
    twice = once.updated(d, received_at=T2)
    assert twice.values == once.values


@given(s=trees, a=trees, b=trees)
def test_merge_assoc_when_compatible(
    s: dict[str, Any], a: dict[str, Any], b: dict[str, Any]
) -> None:
    """Two compatible pushes in a row equal their merge applied once.

    Lean: EcoflowModel.Merge.updated_assoc, merge_assoc
    """
    assume(compatible(leaves(a), leaves(b)))
    base = _state(s)
    stepwise = base.updated(a, received_at=T1).updated(b, received_at=T1)
    combined = TelemetryState().updated(a).updated(b).values
    at_once = base.updated(combined, received_at=T1)
    assert stepwise.values == at_once.values
    assert stepwise.field_received_at == at_once.field_received_at


def test_merge_not_assoc_without_compatibility() -> None:
    """The precondition is needed. Lean: EcoflowModel.Merge.merge_not_assoc"""
    s, a, b = {"x": {"y": 1}}, {"x": 5}, {"x": {"z": 2}}
    stepwise = _state(s).updated(a).updated(b).values
    at_once = _state(s).updated(_state(a, b).values).values
    assert stepwise == {"x": {"z": 2}}
    assert at_once == {"x": {"y": 1, "z": 2}}


@given(s=trees, a=trees, b=trees)
def test_disjoint_chunks_commute(
    s: dict[str, Any], a: dict[str, Any], b: dict[str, Any]
) -> None:
    """Chunk order does not matter for disjoint, compatible chunks.

    Lean: EcoflowModel.Merge.merge_disjoint_comm
    """
    la, lb = leaves(a), leaves(b)
    assume(compatible(la, lb) and not set(la) & set(lb))
    ab = _state(s).updated(a).updated(b).values
    ba = _state(s).updated(b).updated(a).values
    assert leaves(ab) == leaves(ba)


@pytest.mark.xfail(
    strict=True,
    reason="Receipt times are keyed by dotted strings, so a scalar or dict at 'a' "
    "forgets the receipt time of a flat key 'a.b' whose value is kept "
    "(telemetry.py:47-50). Found by this model; not yet reported upstream.",
)
def test_dotted_flat_key_keeps_receipt_time() -> None:
    """An untouched leaf keeps its receipt time, also when its key has a dot.

    Lean: EcoflowModel.Merge.updated_untouched (paths are key lists)
    """
    state = TelemetryState().updated({"a.b": 1}, received_at=T0)
    after = state.updated({"a": 2}, received_at=T1)
    assert after.values["a.b"] == 1
    assert after.field_received_at.get("a.b") == T0
