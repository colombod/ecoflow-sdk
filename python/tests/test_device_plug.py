"""Tests for SmartPlugDevice — on/off/toggle/brightness/max_watts controls."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ecoflow.devices.plug import SmartPlugDevice
from ecoflow.models.plug import SmartPlugData

# Real REST /quota/all flat format (confirmed from live HW52-series device, 2026-05)
_QUOTA_RESPONSE_ON = {
    "2_1.switchSta": True,
    "2_1.watts": 1230,
    "2_1.volt": 230,
    "2_1.current": 540,
    "2_1.temp": 30,
    "2_1.brightness": 1023,
    "2_1.runTime": 3600,
}

_QUOTA_RESPONSE_OFF = {
    "2_1.switchSta": False,
    "2_1.watts": 0,
    "2_1.volt": 230,
    "2_1.current": 0,
    "2_1.temp": 25,
    "2_1.brightness": 0,
    "2_1.runTime": 0,
}


def make_plug(*, is_on: bool = True) -> SmartPlugDevice:
    """Create a SmartPlugDevice with a mocked REST client returning quota/all format."""
    rest = MagicMock()
    rest.get_quota = AsyncMock(
        return_value=_QUOTA_RESPONSE_ON if is_on else _QUOTA_RESPONSE_OFF
    )
    return SmartPlugDevice(sn="SP00001", product_name="Smart Plug", rest=rest)


@pytest.mark.asyncio
async def test_plug_refresh_returns_data() -> None:
    """refresh() returns a SmartPlugData with is_on=True."""
    plug = make_plug(is_on=True)
    data = await plug.refresh()
    assert isinstance(data, SmartPlugData)
    assert data.is_on is True


@pytest.mark.asyncio
async def test_turn_on_publishes_cmdcode_format() -> None:
    """turn_on() publishes WN511_SOCKET_SET_PLUG_SWITCH_MESSAGE with plugSwitch=1."""
    plug = make_plug()
    with patch.object(plug, "_publish", new_callable=AsyncMock) as mock_publish:
        await plug.turn_on()
    mock_publish.assert_called_once_with(
        {
            "cmdCode": "WN511_SOCKET_SET_PLUG_SWITCH_MESSAGE",
            "params": {"plugSwitch": 1},
        }
    )


@pytest.mark.asyncio
async def test_turn_off_publishes_cmdcode_format() -> None:
    """turn_off() publishes WN511_SOCKET_SET_PLUG_SWITCH_MESSAGE with plugSwitch=0."""
    plug = make_plug()
    with patch.object(plug, "_publish", new_callable=AsyncMock) as mock_publish:
        await plug.turn_off()
    mock_publish.assert_called_once_with(
        {
            "cmdCode": "WN511_SOCKET_SET_PLUG_SWITCH_MESSAGE",
            "params": {"plugSwitch": 0},
        }
    )


@pytest.mark.asyncio
async def test_toggle_turns_off_when_on() -> None:
    """After refresh() with is_on=True, toggle() publishes cmdCode with plugSwitch=0."""
    plug = make_plug(is_on=True)
    await plug.refresh()
    with patch.object(plug, "_publish", new_callable=AsyncMock) as mock_publish:
        await plug.toggle()
    mock_publish.assert_called_once_with(
        {
            "cmdCode": "WN511_SOCKET_SET_PLUG_SWITCH_MESSAGE",
            "params": {"plugSwitch": 0},
        }
    )


@pytest.mark.asyncio
async def test_set_brightness_validates_max_range() -> None:
    """set_brightness() raises ValueError for level > 1023."""
    plug = make_plug()
    with pytest.raises(ValueError, match="1023"):
        await plug.set_brightness(1024)


@pytest.mark.asyncio
async def test_set_brightness_validates_min_range() -> None:
    """set_brightness() raises ValueError for level < 0."""
    plug = make_plug()
    with pytest.raises(ValueError):
        await plug.set_brightness(-1)


@pytest.mark.asyncio
async def test_set_brightness_publishes_cmdcode_format() -> None:
    """set_brightness() publishes cmdCode=WN511_SOCKET_SET_BRIGHTNESS_PACK."""
    plug = make_plug()
    with patch.object(plug, "_publish", new_callable=AsyncMock) as mock_publish:
        await plug.set_brightness(512)
    mock_publish.assert_called_once_with(
        {
            "cmdCode": "WN511_SOCKET_SET_BRIGHTNESS_PACK",
            "params": {"brightness": 512},
        }
    )


@pytest.mark.asyncio
async def test_set_brightness_accepts_boundary_values() -> None:
    """set_brightness() accepts 0 and 1023 (boundary values)."""
    plug = make_plug()
    with patch.object(plug, "_publish", new_callable=AsyncMock):
        await plug.set_brightness(0)
        await plug.set_brightness(1023)


@pytest.mark.asyncio
async def test_set_max_watts_publishes_cmdcode_format() -> None:
    """set_max_watts() publishes cmdCode=WN511_SOCKET_SET_MAX_WATTS."""
    plug = make_plug()
    with patch.object(plug, "_publish", new_callable=AsyncMock) as mock_publish:
        await plug.set_max_watts(1500)
    mock_publish.assert_called_once_with(
        {
            "cmdCode": "WN511_SOCKET_SET_MAX_WATTS",
            "params": {"maxWatts": 1500},
        }
    )


@pytest.mark.asyncio
async def test_set_max_watts_validates_max_range() -> None:
    """set_max_watts() raises ValueError for max_watts > 2500."""
    plug = make_plug()
    with pytest.raises(ValueError, match="2500"):
        await plug.set_max_watts(2501)


@pytest.mark.asyncio
async def test_set_max_watts_validates_min_range() -> None:
    """set_max_watts() raises ValueError for max_watts < 0."""
    plug = make_plug()
    with pytest.raises(ValueError):
        await plug.set_max_watts(-1)


@pytest.mark.asyncio
async def test_set_max_watts_accepts_boundary_values() -> None:
    """set_max_watts() accepts 0 and 2500 (boundary values)."""
    plug = make_plug()
    with patch.object(plug, "_publish", new_callable=AsyncMock):
        await plug.set_max_watts(0)
        await plug.set_max_watts(2500)


def test_transient_zero_volt_push_keeps_known_voltage() -> None:
    """Recorded live (4 of 4 cases, live-20260927/28): the plug pushes
    ``volt: 0`` ~2 s before the real mains voltage. A powered plug cannot see
    0 V, so the known voltage is kept instead of glitching to 0."""
    plug = make_plug()
    plug._on_message(plug.sn, {"2_1.volt": 247, "2_1.watts": 1030})  # pyright: ignore[reportPrivateUsage]
    plug._on_message(plug.sn, {"2_1.volt": 0, "2_1.watts": 1040})  # pyright: ignore[reportPrivateUsage]
    assert plug.data is not None
    assert plug.data.voltage == 247.0
    assert plug.data.power_watts == pytest.approx(104.0)  # pyright: ignore[reportUnknownMemberType]
    plug._on_message(plug.sn, {"2_1.volt": 240})  # pyright: ignore[reportPrivateUsage]
    assert plug.data.voltage == 240.0


def test_zero_volt_before_any_real_reading_stays_zero() -> None:
    plug = make_plug()
    plug._on_message(plug.sn, {"2_1.volt": 0})  # pyright: ignore[reportPrivateUsage]
    assert plug.data is not None and plug.data.voltage == 0.0


async def test_partial_push_after_refresh_keeps_rest_only_fields() -> None:
    """The plug never pushes ``switchSta``, ``current``, ``brightness`` or
    ``maxWatts`` over MQTT (live-20260927/28). A push must update only what it
    carries; it used to reset the rest, reporting a loaded plug as off."""
    plug = make_plug(is_on=True)
    await plug.refresh()
    plug._handle_message(plug.sn, {"2_1.watts": 1030, "2_1.volt": 240})  # pyright: ignore[reportPrivateUsage]
    assert plug.data is not None
    assert plug.data.is_on is True
    assert plug.data.power_watts == pytest.approx(103.0)  # pyright: ignore[reportUnknownMemberType]
    assert plug.data.voltage == 240.0
    assert plug.data.current == pytest.approx(0.54)  # pyright: ignore[reportUnknownMemberType]
    assert plug.data.brightness == 100


async def test_toggle_after_partial_push_turns_off_a_plug_that_is_on() -> None:
    plug = make_plug(is_on=True)
    await plug.refresh()
    plug._handle_message(plug.sn, {"2_1.watts": 1030})  # pyright: ignore[reportPrivateUsage]
    with (
        patch.object(plug, "turn_off", new=AsyncMock()) as off,
        patch.object(plug, "turn_on", new=AsyncMock()) as on,
    ):
        await plug.toggle()
    off.assert_awaited_once()
    on.assert_not_awaited()


async def test_first_zero_volt_push_after_refresh_keeps_rest_voltage() -> None:
    """Quirk 15 also applies to the first push of a session once REST has a
    real reading: the transient 0 V must not replace it."""
    plug = make_plug(is_on=True)
    await plug.refresh()
    plug._handle_message(plug.sn, {"2_1.volt": 0, "2_1.watts": 1030})  # pyright: ignore[reportPrivateUsage]
    assert plug.data is not None
    assert plug.data.voltage == 230.0


async def test_recorded_session_keeps_plug_on_while_loaded() -> None:
    """Replay the real live-20260928 plug traffic through the device."""
    import json
    from pathlib import Path

    from ecoflow.transport.payload import normalize_quota_payload

    rec = json.loads(
        (
            Path(__file__).parent / "recordings" / "live-20260928" / "recording.json"
        ).read_text()
    )
    sn = next(s for s in rec["rest"]["quota"] if s.startswith("HW52"))
    rest = MagicMock()
    rest.get_quota = AsyncMock(return_value=dict(rec["rest"]["quota"][sn]["data"]))
    plug = SmartPlugDevice(sn=sn, product_name="Smart Plug", rest=rest)
    first = await plug.refresh()
    assert first.is_on is True
    pushes = [m for m in rec["mqtt"] if m["sn"] == sn]
    assert pushes
    for m in pushes:
        plug._handle_message(sn, normalize_quota_payload(m["payload"]))  # pyright: ignore[reportPrivateUsage]
        assert plug.data is not None
        assert plug.data.is_on is True
        assert plug.data.brightness == first.brightness
        assert plug.data.voltage > 0
