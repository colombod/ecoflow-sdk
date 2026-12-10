"""Property tests for the plug MQTT view and message delivery.

Models: lean/EcoflowModel/VoltFilter.lean and lean/EcoflowModel/Delivery.lean.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from hypothesis import given
from hypothesis import strategies as st

import ecoflow.devices.base as base_module
from ecoflow.devices.plug import SmartPlugDevice
from tests.properties._model import VOLT, on_message, seed

volts = st.one_of(st.just(0), st.integers(min_value=200, max_value=250))
pushes = st.fixed_dictionaries(
    {},
    optional={
        VOLT: volts,
        "2_1.watts": st.integers(min_value=0, max_value=40_000),
        "2_1.runTime": st.integers(min_value=0, max_value=10**6),
    },
)
rest_snapshots = st.fixed_dictionaries(
    {
        "2_1.switchSta": st.booleans(),
        "2_1.volt": st.integers(min_value=200, max_value=250),
        "2_1.current": st.integers(min_value=0, max_value=16_000),
        "2_1.brightness": st.integers(min_value=0, max_value=1023),
        "2_1.maxWatts": st.integers(min_value=0, max_value=2500),
        "2_1.watts": st.integers(min_value=0, max_value=40_000),
    }
)


def _plug(rest_snapshot: dict[str, Any] | None = None) -> SmartPlugDevice:
    rest = MagicMock()
    rest.get_quota = AsyncMock(return_value=rest_snapshot or {})
    plug = SmartPlugDevice(sn="SP1", product_name="Smart Plug", rest=rest)
    if rest_snapshot is not None:
        asyncio.run(plug.refresh())
    return plug


def _view(plug: SmartPlugDevice) -> dict[str, Any]:
    return plug._mqtt_telemetry.values  # pyright: ignore[reportPrivateUsage]


def _push(plug: SmartPlugDevice, push: dict[str, Any]) -> None:
    plug._on_message("SP1", dict(push))  # pyright: ignore[reportPrivateUsage]


@given(rest=st.one_of(st.none(), rest_snapshots), trace=st.lists(pushes, max_size=8))
def test_plug_view_matches_model(
    rest: dict[str, Any] | None, trace: list[dict[str, Any]]
) -> None:
    """The retained MQTT view equals the model after REST seeding and every push.

    Lean: EcoflowModel.VoltFilter.seed, onMessage
    """
    plug = _plug(rest)
    model = seed({}, rest or {})
    assert _view(plug) == model
    for push in trace:
        _push(plug, push)
        model = on_message(model, push)
        assert _view(plug) == model


@given(rest=st.one_of(st.none(), rest_snapshots), trace=st.lists(pushes, max_size=8))
def test_volt_trace_safety(
    rest: dict[str, Any] | None, trace: list[dict[str, Any]]
) -> None:
    """Once a non-zero voltage is known, no later snapshot shows 0 V.

    Lean: EcoflowModel.VoltFilter.trace_safety, keeps_known, accepts_real
    """
    plug = _plug(rest)
    known = bool(rest)
    for push in trace:
        _push(plug, push)
        if push.get(VOLT):
            known = True
            assert plug.data is not None and plug.data.voltage == push[VOLT]
        if known and plug.data is not None:
            assert plug.data.voltage != 0


@given(known=st.integers(min_value=200, max_value=250), watts=st.integers(0, 40_000))
def test_volt_zero_with_other_keys(known: int, watts: int) -> None:
    """`volt: 0` arriving with `watts` drops only the voltage (recorded t=300.4 s).

    Lean: EcoflowModel.VoltFilter.only_volt_dropped, keeps_known
    """
    plug = _plug()
    _push(plug, {VOLT: known})
    _push(plug, {VOLT: 0, "2_1.watts": watts})
    assert plug.data is not None
    assert plug.data.voltage == known
    assert plug.data.power_watts == watts * 0.1


@given(rest=rest_snapshots, trace=st.lists(pushes, min_size=1, max_size=8))
def test_rest_fields_survive_pushes(
    rest: dict[str, Any], trace: list[dict[str, Any]]
) -> None:
    """After refresh(), pushes that never carry switchSta/brightness/maxWatts/current
    keep their REST values (C1, fixed in PR #34).

    Lean: EcoflowModel.VoltFilter.rest_field_survives_push, seed_adds_missing,
    untouched_kept
    """
    plug = _plug(rest)
    for push in trace:
        _push(plug, push)
    data = plug.data
    assert data is not None
    assert data.is_on is rest["2_1.switchSta"]
    assert data.max_watts == rest["2_1.maxWatts"]
    assert data.current == rest["2_1.current"] / 1000.0
    raw = rest["2_1.brightness"]
    assert data.brightness == (round(raw / 1023 * 100) if raw > 0 else 0)


@given(rest=rest_snapshots, watts=st.integers(0, 40_000))
def test_seeded_first_zero_is_filtered(rest: dict[str, Any], watts: int) -> None:
    """With the REST seed, the first `volt: 0` of a session is filtered.

    Lean: EcoflowModel.VoltFilter.seeded_first_zero_filtered
    """
    plug = _plug(rest)
    _push(plug, {VOLT: 0, "2_1.watts": watts})
    assert plug.data is not None
    assert plug.data.voltage == rest[VOLT]


@given(mqtt_volt=st.integers(200, 250), rest=rest_snapshots)
def test_seed_keeps_mqtt_readings(mqtt_volt: int, rest: dict[str, Any]) -> None:
    """refresh() never overwrites a reading MQTT already delivered.

    Lean: EcoflowModel.VoltFilter.seed_keeps_mqtt
    """
    client = MagicMock()
    client.get_quota = AsyncMock(return_value=rest)
    plug = SmartPlugDevice(sn="SP1", product_name="Smart Plug", rest=client)
    _push(plug, {VOLT: mqtt_volt})
    asyncio.run(plug.refresh())
    assert _view(plug)[VOLT] == mqtt_volt


def test_unseeded_first_zero_is_visible() -> None:
    """Quirk C16 (current decision): with no voltage known at all, a first 0 shows.

    Lean: EcoflowModel.VoltFilter.unseeded_first_zero_visible
    """
    plug = _plug()
    _push(plug, {VOLT: 0})
    assert plug.data is not None and plug.data.voltage == 0


@given(
    offsets=st.lists(
        st.integers(min_value=-7200, max_value=7200), min_size=1, max_size=10
    )
)
def test_every_message_is_delivered(offsets: list[int]) -> None:
    """Every message reaches _on_message in order, however the wall clock steps.

    Lean: EcoflowModel.Delivery.deliver_all (the removed guard:
    EcoflowModel.Delivery.guarded_drops_on_step_back)
    """
    plug = _plug()
    seen: list[int] = []

    def record(data: Any) -> None:  # noqa: ANN401
        seen.append(data.on_time_seconds)

    plug.on_update(record)
    start = datetime(2026, 1, 1, 12, tzinfo=UTC)
    with patch.object(base_module, "datetime") as clock:
        for i, offset in enumerate(offsets):
            clock.now.return_value = start + timedelta(seconds=offset)
            plug._handle_message("SP1", {"2_1.runTime": i})  # pyright: ignore[reportPrivateUsage]
    assert seen == list(range(len(offsets)))
