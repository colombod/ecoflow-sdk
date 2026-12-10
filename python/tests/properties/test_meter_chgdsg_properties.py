"""Property tests for meter counters and chgDsgState.

Models: lean/EcoflowModel/Meter.lean and lean/EcoflowModel/ChgDsg.lean.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from hypothesis import given
from hypothesis import strategies as st

from ecoflow.models.meter import SmartMeterData
from ecoflow.models.stream_ultra import StreamUltraStatus

RECORDINGS = Path(__file__).resolve().parents[1] / "recordings"
counters = st.integers(min_value=0, max_value=10**9)


@given(tot_a=counters, tot_r=counters, today=counters, l1=counters)
def test_meter_parse_is_projection(tot_a: int, tot_r: int, today: int, l1: int) -> None:
    """Lean: EcoflowModel.Meter.parse_projection"""
    record = {
        "totalActiveEnergy": tot_a,
        "totalReactiveEnergy": tot_r,
        "todayActive": today,
        "todayActiveL1": l1,
    }
    data = SmartMeterData.from_quota_payload(
        "BK21", {"gridConnectionDataRecord": record}
    )
    assert data.total_active_energy_wh == tot_a
    assert data.total_exported_energy_wh == tot_r
    assert data.today_active_energy_wh == today
    assert data.lifetime_energy_l1_wh == l1


def _grid_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in sorted(RECORDINGS.glob("live-*/recording.json")):
        recording = json.loads(path.read_text())
        for message in recording["mqtt"]:
            payload = message.get("payload")
            if isinstance(payload, dict):
                record = cast(dict[str, Any], payload).get("gridConnectionDataRecord")
                if isinstance(record, dict):
                    records.append(cast(dict[str, Any], record))
    return records


def test_meter_today_is_lifetime_sum_in_recordings() -> None:
    """In every recorded push, 'todayActive' = lifetime import + export (C6), so
    today_active_energy_wh is never below total_active_energy_wh.

    Lean: EcoflowModel.Meter.today_is_lifetime_sum, today_ge_lifetime (hypothesis
    `Observed` checked here against the recordings)
    """
    records = _grid_records()
    assert records, "no gridConnectionDataRecord in the recordings"
    for record in records:
        if not {"todayActive", "totalActiveEnergy", "totalReactiveEnergy"} <= set(
            record
        ):
            continue
        assert record["todayActive"] == (
            record["totalActiveEnergy"] + record["totalReactiveEnergy"]
        )
        data = SmartMeterData.from_quota_payload(
            "BK21", {"gridConnectionDataRecord": record}
        )
        assert data.today_active_energy_wh >= data.total_active_energy_wh


@given(code=st.one_of(st.none(), st.integers(min_value=0, max_value=10)))
def test_is_charging_iff_code_2(code: int | None) -> None:
    """Lean: EcoflowModel.ChgDsg.is_charging_iff, missing_code_not_charging"""
    payload = {} if code is None else {"chgDsgState": code}
    status = StreamUltraStatus.from_quota_payload("BK11", payload)
    assert status.is_charging == (code == 2)
