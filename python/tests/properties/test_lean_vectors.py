"""Differential tests: the SDK against values computed by the Lean models.

``lean_vectors.json`` is written by ``lake exe export-vectors`` in ``lean/``;
CI regenerates it and fails if it differs from the committed copy.
"""

from __future__ import annotations

import asyncio
import json
from fractions import Fraction
from pathlib import Path
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock

import pytest

from ecoflow.devices.plug import SmartPlugDevice
from ecoflow.models.plug import SmartPlugData
from ecoflow.models.stream_ultra import StreamUltraStatus
from ecoflow.telemetry import TelemetryState
from ecoflow.transport.payload import normalize_quota_payload
from tests.properties._model import close, frac, leaves

VECTORS: dict[str, Any] = json.loads(
    (Path(__file__).parent / "lean_vectors.json").read_text()
)


def _cases(name: str) -> list[Any]:
    return cast(list[Any], VECTORS[name])


@pytest.mark.parametrize("case", _cases("units"), ids=lambda c: str(c["raw"]))
def test_units_vectors(case: dict[str, Any]) -> None:
    """Lean: EcoflowModel.Units.plugWatts, plugVolt, plugCurrent, plugTemp"""
    raw = case["raw"]
    rest = SmartPlugData.from_quota_payload(
        "SP1", {"2_1.watts": raw, "2_1.volt": raw, "2_1.current": raw, "2_1.temp": raw}
    )
    heartbeat = SmartPlugData.from_mqtt_payload(
        "SP1", {"watts": raw, "vol": raw, "curr": raw, "temp": raw}
    )
    assert close(rest.power_watts, frac(case["watts"]))
    assert close(rest.voltage, frac(case["volt_rest"]))
    assert close(rest.current, frac(case["current_rest"]))
    assert close(rest.temp, frac(case["temp_rest"]))
    assert close(heartbeat.power_watts, frac(case["watts"]))
    assert close(heartbeat.voltage, frac(case["volt_heartbeat"]))
    assert close(heartbeat.current, frac(case["current_heartbeat"]))
    assert close(heartbeat.temp, frac(case["temp_heartbeat"]))


@pytest.mark.parametrize("case", _cases("brightness"), ids=lambda c: str(c[0]))
def test_brightness_vectors(case: list[int]) -> None:
    """Lean: EcoflowModel.Units.brightnessPct"""
    raw, expected = case
    data = SmartPlugData.from_quota_payload("SP1", {"2_1.brightness": raw})
    assert data.brightness == expected


@pytest.mark.parametrize("case", _cases("stream_wh"), ids=lambda c: f"{c[0]}x{c[1]}")
def test_stream_wh_vectors(case: list[Any]) -> None:
    """Lean: EcoflowModel.Units.whOf"""
    mah, mv, expected = case
    status = StreamUltraStatus.from_quota_payload("BK1", {"remainCap": mah, "vBat": mv})
    assert close(status.remaining_cap_wh, frac(expected))


def _soc_id(case: dict[str, Any]) -> str:
    return f"{case['bmsBattSoc']}-{case['soc']}-{case['cmsBattSoc']}"


@pytest.mark.parametrize("case", _cases("soc"), ids=_soc_id)
def test_soc_vectors(case: dict[str, Any]) -> None:
    """The SDK computes Lean's `select` exactly, including "unknown" (None).

    `pythonSelect` models the code before the fix, which read missing keys as
    0 and reported unknown SOC as 0 %; it still agrees whenever `select` knows
    the SOC.

    Lean: EcoflowModel.Soc.select, select_unknown, python_agrees_when_known
    """
    payload = {
        key: float(Fraction(case[key]))
        for key in ("bmsBattSoc", "soc", "cmsBattSoc")
        if case[key] is not None
    }
    got = StreamUltraStatus.from_quota_payload("BK1", payload).batt_soc
    if case["desired"] is None:
        assert got is None
    else:
        assert got == float(Fraction(case["desired"]))
        assert got == float(Fraction(case["python_current"]))


@pytest.mark.parametrize(
    "case", _cases("normalize"), ids=lambda c: json.dumps(c["input"])[:40]
)
def test_normalize_vectors(case: dict[str, Any]) -> None:
    """Lean: EcoflowModel.Normalize.normalize"""
    assert normalize_quota_payload(case["input"]) == case["expected"]


@pytest.mark.parametrize(
    "case", _cases("volt_filter"), ids=lambda c: json.dumps(c["pushes"])[:40]
)
def test_volt_filter_vectors(case: dict[str, Any]) -> None:
    """Lean: EcoflowModel.VoltFilter.seed, onMessage"""
    rest = MagicMock()
    rest.get_quota = AsyncMock(return_value=case["rest"])
    plug = SmartPlugDevice(sn="SP1", product_name="Smart Plug", rest=rest)
    if case["rest"]:
        asyncio.run(plug.refresh())
    for push in case["pushes"]:
        plug._on_message("SP1", push)  # pyright: ignore[reportPrivateUsage]
    assert plug._mqtt_telemetry.values == case["expected"]  # pyright: ignore[reportPrivateUsage]


def _tree(leaf_list: list[list[Any]]) -> dict[str, Any]:
    tree: dict[str, Any] = {}
    for path, value in leaf_list:
        node = tree
        for key in path[:-1]:
            node = node.setdefault(key, {})
        node[path[-1]] = value
    return tree


@pytest.mark.parametrize(
    "case", _cases("merge"), ids=lambda c: json.dumps(c["incoming"])[:40]
)
def test_merge_vectors(case: dict[str, Any]) -> None:
    """Lean: EcoflowModel.Merge.merge"""
    state = TelemetryState().updated(_tree(case["state"]))
    after = state.updated(_tree(case["incoming"]))
    expected = {tuple(path): value for path, value in case["expected"]}
    assert leaves(after.values) == expected
