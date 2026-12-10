"""Property tests for unit scaling per layout (lean/EcoflowModel/Units.lean)."""

from __future__ import annotations

from fractions import Fraction

from hypothesis import given
from hypothesis import strategies as st

from ecoflow.models.plug import SmartPlugData
from ecoflow.models.stream_ultra import StreamUltraStatus
from ecoflow.transport.payload import normalize_quota_payload
from tests.properties._model import close

raw_ints = st.integers(min_value=-1000, max_value=100_000)


@given(watts=raw_ints, volt=raw_ints, current=raw_ints, temp=raw_ints)
def test_rest_layout_scaling(watts: int, volt: int, current: int, temp: int) -> None:
    """REST quota layout: watts ×0.1, volt as-is, mA→A, temp as-is.

    Lean: EcoflowModel.Units.plugWatts_tenths, plugVolt_rest_identity,
    plugCurrent_rest_mA, plugTemp_rest_identity
    """
    data = SmartPlugData.from_quota_payload(
        "SP1",
        {
            "2_1.watts": watts,
            "2_1.volt": volt,
            "2_1.current": current,
            "2_1.temp": temp,
        },
    )
    assert close(data.power_watts, Fraction(watts, 10))
    assert data.voltage == volt
    assert close(data.current, Fraction(current, 1000))
    assert data.temp == temp


@given(watts=raw_ints, vol=raw_ints, curr=raw_ints, temp=raw_ints)
def test_heartbeat_layout_scaling(watts: int, vol: int, curr: int, temp: int) -> None:
    """Heartbeat layout: watts ×0.1, vol ×0.1, curr ×0.01, temp /10 (MQTT only).

    Lean: EcoflowModel.Units.plugWatts_layout_agree, plugVolt_heartbeat_tenths,
    plugTemp_heartbeat_tenths
    """
    data = SmartPlugData.from_mqtt_payload(
        "SP1",
        {"plug_heartbeat": {"watts": watts, "vol": vol, "curr": curr, "temp": temp}},
    )
    assert close(data.power_watts, Fraction(watts, 10))
    assert close(data.voltage, Fraction(vol, 10))
    assert close(data.current, Fraction(curr, 100))
    assert close(data.temp, Fraction(temp, 10))


@given(volt=raw_ints.filter(lambda v: v != 0))
def test_volt_layouts_differ(volt: int) -> None:
    """The two volt conventions disagree on every non-zero raw value.

    Lean: EcoflowModel.Units.plugVolt_layouts_differ
    """
    rest = SmartPlugData.from_quota_payload("SP1", {"2_1.volt": volt}).voltage
    heartbeat = SmartPlugData.from_mqtt_payload("SP1", {"vol": volt}).voltage
    assert rest != heartbeat


@given(a=raw_ints, b=raw_ints)
def test_watts_injective(a: int, b: int) -> None:
    """Lean: EcoflowModel.Units.plugWatts_injective"""
    wa = SmartPlugData.from_quota_payload("SP1", {"2_1.watts": a}).power_watts
    wb = SmartPlugData.from_quota_payload("SP1", {"2_1.watts": b}).power_watts
    assert (wa == wb) == (a == b)


@given(watts=st.integers(min_value=0, max_value=100_000))
def test_watts_nonneg(watts: int) -> None:
    """Lean: EcoflowModel.Units.plugWatts_nonneg"""
    assert (
        SmartPlugData.from_quota_payload("SP1", {"2_1.watts": watts}).power_watts >= 0
    )


@given(watts=st.integers(min_value=0, max_value=100_000))
def test_rest_and_mqtt_watts_agree(watts: int) -> None:
    """A plug MQTT envelope, normalised, parses to the same power as REST.

    Lean: EcoflowModel.Units.plugWatts_layout_agree with
    EcoflowModel.Normalize.normalize_plug_layout
    """
    push = {"cmdFunc": 2, "cmdId": 1, "id": 9, "param": {"watts": watts}}
    via_mqtt = SmartPlugData.from_quota_payload("SP1", normalize_quota_payload(push))
    via_rest = SmartPlugData.from_quota_payload("SP1", {"2_1.watts": watts})
    assert via_mqtt.power_watts == via_rest.power_watts


def _brightness(raw: int) -> int:
    return SmartPlugData.from_quota_payload("SP1", {"2_1.brightness": raw}).brightness


def test_brightness_matches_model_exhaustively() -> None:
    """Every raw value 0..1023 matches the integer rounding the model reasons about.

    Lean: EcoflowModel.Units.brightnessPct, brightness_range, brightness_full,
    brightness_mono, brightness_nearest
    """
    previous = 0
    for raw in range(1024):
        expected = (raw * 200 + 1023) // 2046 if raw > 0 else 0
        got = _brightness(raw)
        assert got == expected, raw
        assert 0 <= got <= 100
        assert got >= previous
        previous = got
    assert _brightness(1023) == 100


@given(
    remain=st.integers(min_value=0, max_value=200_000),
    extra=st.integers(min_value=0, max_value=200_000),
    mv=st.integers(min_value=-1000, max_value=60_000),
)
def test_stream_capacity_wh(remain: int, extra: int, mv: int) -> None:
    """mAh·mV/1e6 when mV > 0, else 0; remaining ≤ full carries over to Wh.

    Lean: EcoflowModel.Units.whOf, wh_mono, wh_zero_volt, streamVolt_mV
    """
    full = remain + extra
    status = StreamUltraStatus.from_quota_payload(
        "BK1", {"remainCap": remain, "fullCap": full, "vBat": mv}
    )
    expected_remain = Fraction(remain * mv, 1_000_000) if mv > 0 else Fraction(0)
    assert close(status.remaining_cap_wh, expected_remain)
    assert status.remaining_cap_wh <= status.full_cap_wh
    if mv > 0:
        assert close(status.battery_voltage, Fraction(mv, 1000))
