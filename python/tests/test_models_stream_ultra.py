"""Tests for StreamUltraStatus model (STREAM Ultra and STREAM AC Pro).

Covers from_quota_payload() with real MQTT vectors confirmed from live devices
BK11XXXXXXXXXX (STREAM Ultra master) and BK31 (STREAM AC Pro slave), 2026-05-29.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

VECTORS_DIR = Path(__file__).parent / "vectors"


def load_vector(device: str, name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load a test vector pair (payload + expected) for a device."""
    base = VECTORS_DIR / device
    payload: dict[str, Any] = json.loads((base / f"{name}.json").read_text())
    expected: dict[str, Any] = json.loads((base / f"{name}.expected.json").read_text())
    return payload, expected


def test_stream_ultra_from_quota_vector() -> None:
    """StreamUltraStatus.from_quota_payload maps the real MQTT vector to expected.

    Real data from live device BK11XXXXXXXXXX, confirmed 2026-05-29.
    """
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload, expected = load_vector("stream_ultra", "payload_status")
    status = StreamUltraStatus.from_quota_payload("BK11TESTSN000001", payload)

    assert status.batt_soc == pytest.approx(expected["batt_soc"])  # pyright: ignore[reportUnknownMemberType]
    assert status.cascade_soc == expected["cascade_soc"]
    assert status.grid_power_watts == pytest.approx(expected["grid_power_watts"])  # pyright: ignore[reportUnknownMemberType]
    assert status.load_power_watts == pytest.approx(expected["load_power_watts"])  # pyright: ignore[reportUnknownMemberType]
    assert status.battery_power_watts == pytest.approx(expected["battery_power_watts"])  # pyright: ignore[reportUnknownMemberType]
    assert status.pv_power_watts == pytest.approx(expected["pv_power_watts"])  # pyright: ignore[reportUnknownMemberType]
    assert status.input_watts == pytest.approx(expected["input_watts"])  # pyright: ignore[reportUnknownMemberType]
    assert status.temp == pytest.approx(expected["temp"])  # pyright: ignore[reportUnknownMemberType]
    assert status.cycles == expected["cycles"]
    assert status.health == pytest.approx(expected["health"])  # pyright: ignore[reportUnknownMemberType]
    assert status.max_charge_soc == expected["max_charge_soc"]
    assert status.min_discharge_soc == expected["min_discharge_soc"]


def test_stream_ultra_sn_is_set() -> None:
    """from_quota_payload stores the SN on the status object."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    sn = "BK11TESTSN000001"
    status = StreamUltraStatus.from_quota_payload(sn, {})
    assert status.sn == sn


def test_stream_ultra_online_true() -> None:
    """from_quota_payload marks device as online=True."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    status = StreamUltraStatus.from_quota_payload("X", {})
    assert status.online is True


def test_stream_ultra_default_soc_fields() -> None:
    """Empty payload yields safe defaults for SOC limits."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    status = StreamUltraStatus.from_quota_payload("X", {})
    assert status.max_charge_soc == 95
    assert status.min_discharge_soc == 10


def test_stream_ultra_relay_flags() -> None:
    """relay2Onoff / relay3Onoff are parsed as booleans."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"relay2Onoff": True, "relay3Onoff": False}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.relay2_on is True
    assert status.relay3_on is False


def test_stream_ultra_updated_at_is_set() -> None:
    """from_quota_payload sets updated_at to a non-None datetime."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    status = StreamUltraStatus.from_quota_payload("X", {})
    assert status.updated_at is not None


def test_stream_ultra_feed_grid_mode() -> None:
    """feedGridMode is stored as int."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"feedGridMode": 2}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.feed_grid_mode == 2


def test_stream_ultra_battery_power() -> None:
    """powGetBpCms maps to battery_power_watts as float."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"powGetBpCms": -500.0}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.battery_power_watts == pytest.approx(-500.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_backup_reserve_soc() -> None:
    """backupReverseSoc (API typo: 'Reverse' not 'Reserve') → backup_reserve_soc."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"backupReverseSoc": 13}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.backup_reserve_soc == 13


# ---------------------------------------------------------------------------
# New tests for bmsBattSoc / cmsBattSoc SOC logic (Finding 2)
# ---------------------------------------------------------------------------


def test_stream_ultra_batt_soc_uses_bms_batt_soc_primary() -> None:
    """batt_soc is populated from bmsBattSoc (individual battery SOC) as primary."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"bmsBattSoc": 47.0, "cmsBattSoc": 45.0}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.batt_soc == pytest.approx(47.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_batt_soc_falls_back_to_cms_when_bms_zero() -> None:
    """batt_soc falls back to cmsBattSoc when bmsBattSoc is 0 (master-only quirk)."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"bmsBattSoc": 0.0, "cmsBattSoc": 45.0}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.batt_soc == pytest.approx(45.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_slave_unit_batt_soc() -> None:
    """Slave STREAM AC Pro: cmsBattSoc=0, bmsBattSoc=47 → batt_soc=47 (not 0)."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    # This is the exact scenario seen from live STREAM AC Pro slave unit
    payload = {"bmsBattSoc": 47.0, "cmsBattSoc": 0.0}
    status = StreamUltraStatus.from_quota_payload("BK31SLAVE", payload)
    assert status.batt_soc == pytest.approx(47.0)  # pyright: ignore[reportUnknownMemberType]


# Battery-pack MQTT push, as recorded live 2026-09-27 (BK11 and BK31 alike):
# flat, no bmsBattSoc / vBat — the pack reports "soc" and "vol" (mV).
PACK_PUSH: dict[str, Any] = {
    "num": 0,
    "soc": 13,
    "f32ShowSoc": 12.770642,
    "vol": 19251,
    "cycles": 308,
    "designCap": 100000,
    "fullCap": 100000,
    "remainCap": 12770,
    "soh": 100,
    "temp": 25,
}


def test_stream_pack_push_populates_soc_and_voltage() -> None:
    from ecoflow.models.stream_ultra import StreamUltraStatus

    status = StreamUltraStatus.from_quota_payload("X", PACK_PUSH)
    assert status.batt_soc == pytest.approx(13.0)  # pyright: ignore[reportUnknownMemberType]
    assert status.battery_voltage == pytest.approx(19.251)  # pyright: ignore[reportUnknownMemberType]
    assert status.remaining_cap_wh == pytest.approx(12770 * 19251 / 1_000_000)  # pyright: ignore[reportUnknownMemberType]


def test_stream_slave_pack_soc_beats_zero_cms_soc() -> None:
    """Cascade slave: REST cmsBattSoc=0 merged with its pack push → real SOC."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    status = StreamUltraStatus.from_quota_payload(
        "BK31SLAVE", {"cmsBattSoc": 0.0, **PACK_PUSH}
    )
    assert status.batt_soc == pytest.approx(13.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_bms_batt_soc_still_primary_over_pack_soc() -> None:
    from ecoflow.models.stream_ultra import StreamUltraStatus

    status = StreamUltraStatus.from_quota_payload(
        "X", {"bmsBattSoc": 47.0, "vBat": 20135, **PACK_PUSH}
    )
    assert status.batt_soc == pytest.approx(47.0)  # pyright: ignore[reportUnknownMemberType]
    assert status.battery_voltage == pytest.approx(20.135)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_cascade_soc() -> None:
    """cascadeSysSoc maps to cascade_soc as int."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"cascadeSysSoc": 44}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.cascade_soc == 44


def test_stream_ultra_charge_discharge_state() -> None:
    """chgDsgState maps to charge_discharge_state unchanged."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"chgDsgState": 2}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.charge_discharge_state == 2


# Observed live 2026-09-27/28 on a STREAM Ultra (BK11…) acting as cascade master
# (recordings live-20260927 / live-20260928). The grid-charging and
# covering-load values below were seen live but are not in a committed recording:
#   idle at reserve:  chgDsgState=0, powGetBpCms ≈ +30 W (noise)
#   grid charging:    chgDsgState=2, powGetBpCms ≈ +5258 W, SOC rising
#   covering load:    powGetBpCms = -608 W (grid 695 W + battery 608 W = load 1303 W)
@pytest.mark.parametrize(
    ("payload", "charging"),
    [
        ({"chgDsgState": 2, "powGetBpCms": 5258.0}, True),
        ({"chgDsgState": 0, "powGetBpCms": 36.0}, False),
        ({"powGetBpCms": -608.4}, False),
    ],
)
def test_stream_is_charging_follows_recorded_states(
    payload: dict[str, Any], charging: bool
) -> None:
    from ecoflow.models.stream_ultra import StreamUltraStatus

    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.is_charging is charging


def test_stream_ultra_input_output_watts() -> None:
    """inputWatts / outputWatts map to input_watts / output_watts."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"inputWatts": 970, "outputWatts": 0}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.input_watts == pytest.approx(970.0)  # pyright: ignore[reportUnknownMemberType]
    assert status.output_watts == pytest.approx(0.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_temperature() -> None:
    """temp maps to temp field in °C."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"temp": 35}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.temp == pytest.approx(35.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_battery_voltage_mv_to_v() -> None:
    """vBat (mV) is converted to V on battery_voltage."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"vBat": 20135}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.battery_voltage == pytest.approx(20.135)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_cycles() -> None:
    """cycles maps to cycles field as int."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"cycles": 219}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.cycles == 219


def test_stream_ultra_remaining_cap_wh() -> None:
    """remaining_cap_wh is computed as remainCap_mAh × vBat_mV / 1_000_000.

    UNIT FIX: remainCap is in mAh (not 10mAh units as previously assumed).
    Wh = (mAh × mV) / 1_000_000. Returns 0.0 when vBat is absent.
    Source: tolwi/hassio-ecoflow-cloud research 2026-05-29.
    """
    from ecoflow.models.stream_ultra import StreamUltraStatus

    # With vBat: (46495 mAh × 20135 mV) / 1_000_000 ≈ 936.18 Wh
    payload = {"remainCap": 46495, "vBat": 20135}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.remaining_cap_wh == pytest.approx(936.18, abs=1.0)  # pyright: ignore[reportUnknownMemberType]

    # Without vBat: should return 0.0
    payload_no_vbat = {"remainCap": 46495}
    status2 = StreamUltraStatus.from_quota_payload("X", payload_no_vbat)
    assert status2.remaining_cap_wh == pytest.approx(0.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_full_cap_wh() -> None:
    """full_cap_wh is computed as fullCap_mAh × vBat_mV / 1_000_000.

    UNIT FIX: fullCap is in mAh (not 10mAh units as previously assumed).
    Source: tolwi/hassio-ecoflow-cloud research 2026-05-29.
    """
    from ecoflow.models.stream_ultra import StreamUltraStatus

    # With vBat: (100000 mAh × 20135 mV) / 1_000_000 ≈ 2013.5 Wh
    payload = {"fullCap": 100000, "vBat": 20135}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.full_cap_wh == pytest.approx(2013.5, abs=1.0)  # pyright: ignore[reportUnknownMemberType]

    # Without vBat: should return 0.0
    payload_no_vbat = {"fullCap": 100000}
    status2 = StreamUltraStatus.from_quota_payload("X", payload_no_vbat)
    assert status2.full_cap_wh == pytest.approx(0.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_health() -> None:
    """soh (state of health %) maps to health field."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"soh": 100}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.health == pytest.approx(100.0)  # pyright: ignore[reportUnknownMemberType]


# ---------------------------------------------------------------------------
# Step 4 new tests: soc_precise, raw mAh capacity fields, Wh via mAh×vBat/1e6
# ---------------------------------------------------------------------------


def test_stream_ultra_soc_precise_from_f32ShowSoc() -> None:
    """f32ShowSoc maps to soc_precise as float (what the EcoFlow app displays)."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"f32ShowSoc": 45.540928}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.soc_precise == pytest.approx(45.540928)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_soc_precise_default_zero() -> None:
    """Empty payload yields soc_precise=0.0."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    status = StreamUltraStatus.from_quota_payload("X", {})
    assert status.soc_precise == pytest.approx(0.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_remaining_cap_mah_raw() -> None:
    """remainCap maps to remaining_cap_mah as int (raw mAh)."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"remainCap": 46495}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.remaining_cap_mah == 46495


def test_stream_ultra_full_cap_mah_raw() -> None:
    """fullCap maps to full_cap_mah as int (raw mAh)."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"fullCap": 100000}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.full_cap_mah == 100000


def test_stream_ultra_design_cap_mah_raw() -> None:
    """designCap maps to design_cap_mah as int (factory capacity in mAh)."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"designCap": 100000}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.design_cap_mah == 100000


def test_stream_ultra_remaining_cap_wh_uses_vbat_formula() -> None:
    """remaining_cap_wh = (remainCap_mAh × vBat_mV) / 1_000_000."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    # 46495 mAh × 20135 mV / 1_000_000 = 936.18 Wh (approximately)
    payload = {"remainCap": 46495, "vBat": 20135}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.remaining_cap_wh == pytest.approx(936.18, abs=1.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_full_cap_wh_uses_vbat_formula() -> None:
    """full_cap_wh = (fullCap_mAh × vBat_mV) / 1_000_000."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    # 100000 mAh × 20135 mV / 1_000_000 = 2013.5 Wh
    payload = {"fullCap": 100000, "vBat": 20135}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.full_cap_wh == pytest.approx(2013.5, abs=1.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_cap_wh_zero_when_no_vbat() -> None:
    """remaining_cap_wh and full_cap_wh are 0.0 when vBat is absent/zero."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"remainCap": 46495, "fullCap": 100000}  # no vBat
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.remaining_cap_wh == pytest.approx(0.0)  # pyright: ignore[reportUnknownMemberType]
    assert status.full_cap_wh == pytest.approx(0.0)  # pyright: ignore[reportUnknownMemberType]


# ---------------------------------------------------------------------------
# Step 4 new tests: load source breakdown, Schuko outlets, system grid, time
# ---------------------------------------------------------------------------


def test_stream_ultra_load_from_battery() -> None:
    """powGetSysLoadFromBp maps to load_from_battery_watts."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"powGetSysLoadFromBp": 300.0}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.load_from_battery_watts == pytest.approx(300.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_load_from_grid() -> None:
    """powGetSysLoadFromGrid maps to load_from_grid_watts."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"powGetSysLoadFromGrid": 450.0}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.load_from_grid_watts == pytest.approx(450.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_load_from_pv() -> None:
    """powGetSysLoadFromPv maps to load_from_pv_watts."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"powGetSysLoadFromPv": 200.0}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.load_from_pv_watts == pytest.approx(200.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_schuko_outlets() -> None:
    """powGetSchuko1/2 map to schuko1_watts/schuko2_watts."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"powGetSchuko1": 110.0, "powGetSchuko2": 220.0}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.schuko1_watts == pytest.approx(110.0)  # pyright: ignore[reportUnknownMemberType]
    assert status.schuko2_watts == pytest.approx(220.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_system_grid_power() -> None:
    """sysGridConnectionPower maps to system_grid_power_watts."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"sysGridConnectionPower": -500.0}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.system_grid_power_watts == pytest.approx(-500.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_remaining_time() -> None:
    """remainTime maps to remaining_time_min as int."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"remainTime": 120}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.remaining_time_min == 120


def test_stream_ultra_charge_time_remaining() -> None:
    """bmsChgRemTime maps to charge_time_remaining_min as int."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"bmsChgRemTime": 45}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.charge_time_remaining_min == 45


def test_stream_ultra_discharge_time_remaining() -> None:
    """bmsDsgRemTime maps to discharge_time_remaining_min as int."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload = {"bmsDsgRemTime": 300}
    status = StreamUltraStatus.from_quota_payload("X", payload)
    assert status.discharge_time_remaining_min == 300


def test_stream_ultra_vector_new_fields() -> None:
    """Vector test: new fields are parsed from the real MQTT payload."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    payload, expected = load_vector("stream_ultra", "payload_status")
    status = StreamUltraStatus.from_quota_payload("BK11TESTSN000001", payload)

    assert status.soc_precise == pytest.approx(expected["soc_precise"])  # pyright: ignore[reportUnknownMemberType]
    assert status.remaining_cap_mah == expected["remaining_cap_mah"]
    assert status.full_cap_mah == expected["full_cap_mah"]
    wh_approx = pytest.approx(expected["remaining_cap_wh"], abs=5.0)  # pyright: ignore[reportUnknownMemberType]
    assert status.remaining_cap_wh == wh_approx


# ---------------------------------------------------------------------------
# Real device relay2 ON/OFF snapshots (BK11TESTSN000001, 2026-06-01)
# ---------------------------------------------------------------------------
#
# Captured via REST /quota/all after set_relay2(on=False) and set_relay2(on=True).
# Raw camelCase field names are exactly what the EcoFlow REST API returns.
# relay2Onoff: 0 = OFF, 1 = ON  (integer, converted via bool() in from_quota_payload).
#
# Context: device was charging from grid at ~89 % SOC. Load stayed at ~864–866 W
# across both states; only relay2Onoff toggled. relay3 remained 0 in both states.
# feed_grid_mode=2 (auto), backup_reserve_soc=13 (configured prior to test).

RELAY_OFF_PAYLOAD: dict[str, Any] = {
    # Battery
    "bmsBattSoc": 89.0,
    # Power flows
    "powGetSysGrid": 78.0,
    "powGetSysLoad": 863.8072,
    "powGetBpCms": -786.7334,
    "powGetPvSum": 0.0,
    # Settings
    "cmsMaxChgSoc": 95,
    "cmsMinDsgSoc": 10,
    "feedGridMode": 2,
    "backupReverseSoc": 13,
    # Relays — OFF state
    "relay2Onoff": 0,
    "relay3Onoff": 0,
}

RELAY_ON_PAYLOAD: dict[str, Any] = {
    # Battery
    "bmsBattSoc": 89.0,
    # Power flows (slight natural variation between readings)
    "powGetSysGrid": 82.0,
    "powGetSysLoad": 866.09973,
    "powGetBpCms": -784.09973,
    "powGetPvSum": 0.0,
    # Settings (unchanged)
    "cmsMaxChgSoc": 95,
    "cmsMinDsgSoc": 10,
    "feedGridMode": 2,
    "backupReverseSoc": 13,
    # Relays — ON state (relay2 toggled, relay3 unchanged)
    "relay2Onoff": 1,
    "relay3Onoff": 0,
}


class TestStreamUltraRealRelaySnapshots:
    """Tests using real REST snapshots from live BK11 STREAM Ultra (2026-06-01).

    RELAY_OFF_PAYLOAD: after set_relay2(on=False) — relay2Onoff=0.
    RELAY_ON_PAYLOAD:  after set_relay2(on=True)  — relay2Onoff=1.
    """

    def test_relay2_off_payload_relay2_on_is_false(self) -> None:
        """relay2Onoff=0 in REST payload → relay2_on=False."""
        from ecoflow.models.stream_ultra import StreamUltraStatus

        status = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_OFF_PAYLOAD
        )
        assert status.relay2_on is False

    def test_relay2_on_payload_relay2_on_is_true(self) -> None:
        """relay2Onoff=1 in REST payload → relay2_on=True."""
        from ecoflow.models.stream_ultra import StreamUltraStatus

        status = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_ON_PAYLOAD
        )
        assert status.relay2_on is True

    def test_relay2_off_payload_relay3_on_is_false(self) -> None:
        """relay3Onoff=0 in RELAY_OFF state → relay3_on=False."""
        from ecoflow.models.stream_ultra import StreamUltraStatus

        status = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_OFF_PAYLOAD
        )
        assert status.relay3_on is False

    def test_relay2_on_payload_relay3_on_is_false(self) -> None:
        """relay3Onoff=0 unchanged when relay2 toggled ON → relay3_on=False."""
        from ecoflow.models.stream_ultra import StreamUltraStatus

        status = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_ON_PAYLOAD
        )
        assert status.relay3_on is False

    def test_relay2_off_payload_batt_soc(self) -> None:
        """bmsBattSoc=89.0 from live device in relay=OFF state."""
        from ecoflow.models.stream_ultra import StreamUltraStatus

        status = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_OFF_PAYLOAD
        )
        assert status.batt_soc == pytest.approx(89.0)  # pyright: ignore[reportUnknownMemberType]

    def test_relay2_on_payload_batt_soc(self) -> None:
        """bmsBattSoc=89.0 unchanged from live device in relay=ON state."""
        from ecoflow.models.stream_ultra import StreamUltraStatus

        status = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_ON_PAYLOAD
        )
        assert status.batt_soc == pytest.approx(89.0)  # pyright: ignore[reportUnknownMemberType]

    def test_relay2_off_payload_feed_grid_mode(self) -> None:
        """feedGridMode=2 (auto) preserved from live device snapshot."""
        from ecoflow.models.stream_ultra import StreamUltraStatus

        status = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_OFF_PAYLOAD
        )
        assert status.feed_grid_mode == 2

    def test_relay2_on_payload_backup_reserve_soc(self) -> None:
        """backupReverseSoc=13 preserved in relay=ON state."""
        from ecoflow.models.stream_ultra import StreamUltraStatus

        status = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_ON_PAYLOAD
        )
        assert status.backup_reserve_soc == 13

    def test_relay_toggle_only_changes_relay2_on(self) -> None:
        """Toggling relay2 only changes relay2_on; other fields stay consistent."""
        from ecoflow.models.stream_ultra import StreamUltraStatus

        s_off = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_OFF_PAYLOAD
        )
        s_on = StreamUltraStatus.from_quota_payload(
            "BK11TESTSN000001", RELAY_ON_PAYLOAD
        )

        # Only relay2_on should differ
        assert s_off.relay2_on is False
        assert s_on.relay2_on is True

        # relay3, SOC, charge limits — unchanged between snapshots
        assert s_off.relay3_on == s_on.relay3_on
        assert s_off.batt_soc == pytest.approx(s_on.batt_soc)  # pyright: ignore[reportUnknownMemberType]
        assert s_off.max_charge_soc == s_on.max_charge_soc
        assert s_off.min_discharge_soc == s_on.min_discharge_soc
        assert s_off.backup_reserve_soc == s_on.backup_reserve_soc


# Fields confirmed against the tolwi reference AND the live recording
# (tests/recordings/live-20260927, STREAM Ultra values below).
def test_stream_reads_operating_modes_flat_and_nested() -> None:
    from ecoflow.models.stream_ultra import StreamUltraStatus

    flat = StreamUltraStatus.from_quota_payload(
        "X",
        {
            "energyStrategyOperateMode.operateSelfPoweredOpen": False,
            "energyStrategyOperateMode.operateIntelligentScheduleModeOpen": True,
        },
    )
    nested = StreamUltraStatus.from_quota_payload(
        "X",
        {
            "energyStrategyOperateMode": {
                "operateSelfPoweredOpen": True,
                "operateIntelligentScheduleModeOpen": False,
            }
        },
    )
    assert (flat.self_powered_mode, flat.ai_schedule_mode) == (False, True)
    assert (nested.self_powered_mode, nested.ai_schedule_mode) == (True, False)


def test_stream_reads_grid_voltage_health_cells_and_lifetime_energy() -> None:
    from ecoflow.models.stream_ultra import StreamUltraStatus

    status = StreamUltraStatus.from_quota_payload(
        "X",
        {
            "gridConnectionVol": 243.74815,
            "realSoh": 99.72002,
            "maxCellTemp": 25,
            "minCellTemp": 24,
            "maxCellVol": 3210,
            "minCellVol": 3207,
            "accuChgEnergy": 625564,
            "accuDsgEnergy": 591527,
        },
    )
    assert status.grid_voltage == pytest.approx(243.74815)  # pyright: ignore[reportUnknownMemberType]
    assert status.real_health == pytest.approx(99.72002)  # pyright: ignore[reportUnknownMemberType]
    assert (status.min_cell_temp, status.max_cell_temp) == (24, 25)
    assert status.min_cell_voltage == pytest.approx(3.207)  # pyright: ignore[reportUnknownMemberType]
    assert status.max_cell_voltage == pytest.approx(3.210)  # pyright: ignore[reportUnknownMemberType]
    assert status.lifetime_charge_energy_wh == 625564
    assert status.lifetime_discharge_energy_wh == 591527
