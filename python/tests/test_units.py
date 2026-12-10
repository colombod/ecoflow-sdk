"""ecoflow.units: the named factors reproduce the old inline arithmetic exactly.

Moving the factors into one module must not change a single float. Each test
compares a parser's output with ``==`` (not approx) against the expression the
parser used before the move, written out with the original literals.
"""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from ecoflow import units
from ecoflow.models.battery import BatteryStatus, BmsModule, SolarInput
from ecoflow.models.plug import WATTS_RAW_FACTOR, SmartPlugData
from ecoflow.models.stream_ultra import StreamUltraStatus
from ecoflow.models.wave3 import Wave3Status

raw = st.integers(min_value=-(10**7), max_value=10**7)


def test_values_and_types_are_pinned() -> None:
    assert units.MILLI_PER_UNIT == 1000.0
    assert units.DECI_PER_UNIT == 10.0
    assert units.CENTI_PER_UNIT == 100.0
    assert units.MAH_MV_PER_WH == 1_000_000
    assert type(units.MAH_MV_PER_WH) is int
    assert units.PLUG_BRIGHTNESS_RAW_MAX == 1023
    assert type(units.PLUG_BRIGHTNESS_RAW_MAX) is int
    assert units.PLUG_WATTS_FACTOR == 0.1
    assert units.PLUG_HEARTBEAT_VOLT_FACTOR == 0.1
    assert units.PLUG_HEARTBEAT_CURRENT_FACTOR == 0.01
    assert units.PLUG_HEARTBEAT_ENERGY_FACTOR == 0.1
    assert WATTS_RAW_FACTOR is units.PLUG_WATTS_FACTOR


@given(current=raw, brightness=raw)
def test_plug_rest_identical(current: int, brightness: int) -> None:
    d = SmartPlugData.from_quota_payload(
        "SP1", {"2_1.current": current, "2_1.brightness": brightness}
    )
    assert d.current == current / 1000.0
    assert d.brightness == (round(brightness / 1023 * 100) if brightness > 0 else 0)


@given(vol=raw, curr=raw, energy=raw, temp=raw)
def test_plug_heartbeat_identical(vol: int, curr: int, energy: int, temp: int) -> None:
    d = SmartPlugData.from_mqtt_payload(
        "SP1", {"vol": vol, "curr": curr, "watth5": energy, "temp": temp}
    )
    assert d.voltage == float(vol) * 0.1
    assert d.current == float(curr) * 0.01
    assert d.daily_energy_wh == float(energy) * 0.1
    assert d.temp == float(temp) / 10.0


@given(vol=raw, amp=raw, temp=raw, cell_t=raw, cell_v=raw)
def test_bms_identical(vol: int, amp: int, temp: int, cell_t: int, cell_v: int) -> None:
    m = BmsModule.from_mqtt_payload(
        {
            "vol": vol,
            "amp": amp,
            "temp": temp,
            "minCellTemp": cell_t,
            "maxCellVol": cell_v,
        }
    )
    assert m.voltage == float(vol) / 1000
    assert m.current == float(amp) / 1000
    assert m.temp == float(temp) / 10
    assert m.min_cell_temp == float(cell_t) / 10
    assert m.max_cell_vol == float(cell_v) / 1000


@given(in_vol=raw, in_amp=raw, inv_temp=raw)
def test_mppt_and_inverter_identical(in_vol: int, in_amp: int, inv_temp: int) -> None:
    s = SolarInput.from_mqtt_payload({"inVol": in_vol, "inAmp": in_amp})
    assert s.voltage == float(in_vol) / 10
    assert s.current == float(in_amp) / 100
    b = BatteryStatus.from_mqtt_payload("R1", {"inv.invInTemp": inv_temp})
    assert b.inverter_temp == float(inv_temp) / 10


@given(remain=raw, full=raw, vbat=raw, cell_v=raw)
def test_stream_identical(remain: int, full: int, vbat: int, cell_v: int) -> None:
    s = StreamUltraStatus.from_quota_payload(
        "BK1",
        {"remainCap": remain, "fullCap": full, "vBat": vbat, "minCellVol": cell_v},
    )
    assert s.battery_voltage == vbat / 1000.0
    assert s.remaining_cap_wh == ((remain * vbat) / 1_000_000 if vbat > 0 else 0.0)
    assert s.full_cap_wh == ((full * vbat) / 1_000_000 if vbat > 0 else 0.0)
    assert s.min_cell_voltage == cell_v / 1000.0


@given(vol=raw, amp=raw)
def test_wave3_identical(vol: int, amp: int) -> None:
    w = Wave3Status.from_mqtt_payload({"bms_batt_vol": vol, "bms_batt_amp": amp})
    assert w.battery_voltage == float(vol) / 1000.0
    assert w.battery_current_amps == float(amp) / 1000.0
