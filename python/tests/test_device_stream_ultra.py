"""Tests for StreamUltraDevice and StreamAcProDevice abstractions."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

_QUOTA_PAYLOAD = {
    "cmsBattSoc": 13.0,
    "powGetSysGrid": 1112.0,
    "powGetSysLoad": 1112.0,
    "powGetPvSum": 0.0,
    "cmsMaxChgSoc": 95,
    "cmsMinDsgSoc": 10,
    "feedGridMode": 2,
    "gridConnectionPower": 0.0,
    "relay2Onoff": False,
    "relay3Onoff": False,
    "powGetBpCms": 0.0,
    "backupReverseSoc": 13,
}


def make_stream_ultra(product_name: str = "STREAM Ultra"):  # type: ignore[return]
    from ecoflow.devices.stream_ultra import StreamUltraDevice

    rest = MagicMock()
    rest.get_quota = AsyncMock(return_value=_QUOTA_PAYLOAD)
    return StreamUltraDevice(
        sn="BK11TESTSN000001", product_name=product_name, rest=rest
    )


@pytest.mark.asyncio
async def test_stream_ultra_refresh_returns_status() -> None:
    """refresh() returns a StreamUltraStatus with the expected batt_soc."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    device = make_stream_ultra()
    status = await device.refresh()
    assert isinstance(status, StreamUltraStatus)
    assert status.batt_soc == pytest.approx(13.0)  # pyright: ignore[reportUnknownMemberType]


async def test_refresh_keeps_pack_soc_learned_over_mqtt() -> None:
    """Seen live: a cascade-slave AC Pro's REST has cmsBattSoc=0; its real SOC
    only arrives in the MQTT battery-pack push. refresh() must merge REST into
    the MQTT state, not replace it, or the SOC drops back to 0."""
    device = make_stream_ultra(product_name="STREAM AC Pro")
    device._rest.get_quota.return_value = {**_QUOTA_PAYLOAD, "cmsBattSoc": 0.0}  # pyright: ignore[reportPrivateUsage, reportAttributeAccessIssue, reportUnknownMemberType]
    device._handle_message(device.sn, {"soc": 13, "vol": 19251, "cycles": 294})  # pyright: ignore[reportPrivateUsage]
    status = await device.refresh()
    assert status.batt_soc == pytest.approx(13.0)  # pyright: ignore[reportUnknownMemberType]
    assert status.cycles == 294
    assert status.relay2_on is False  # REST values still land


async def test_refresh_rest_values_override_older_mqtt_values() -> None:
    device = make_stream_ultra()
    device._handle_message(device.sn, {"powGetSysLoad": 5.0})  # pyright: ignore[reportPrivateUsage]
    status = await device.refresh()
    assert status.load_power_watts == pytest.approx(1112.0)  # pyright: ignore[reportUnknownMemberType]


@pytest.mark.asyncio
async def test_stream_ultra_refresh_sets_product_name() -> None:
    """refresh() attaches product_name to the returned status."""
    device = make_stream_ultra(product_name="STREAM Ultra")
    status = await device.refresh()
    assert status.product_name == "STREAM Ultra"


@pytest.mark.asyncio
async def test_stream_ultra_refresh_stores_status() -> None:
    """refresh() stores status on device.status."""
    device = make_stream_ultra()
    status = await device.refresh()
    assert device.status is status


@pytest.mark.asyncio
async def test_stream_ultra_set_charge_limit_valid() -> None:
    """set_charge_limit(soc_pct=80) publishes cmsMaxChgSoc."""
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_charge_limit(soc_pct=80)
    mock_pub.assert_called_once_with({"cmsMaxChgSoc": 80})


@pytest.mark.asyncio
async def test_stream_ultra_set_charge_limit_rejects_below_50() -> None:
    """set_charge_limit() raises ValueError for soc_pct < 50."""
    device = make_stream_ultra()
    with pytest.raises(ValueError):
        await device.set_charge_limit(soc_pct=49)


@pytest.mark.asyncio
async def test_stream_ultra_set_charge_limit_rejects_above_100() -> None:
    """set_charge_limit() raises ValueError for soc_pct > 100."""
    device = make_stream_ultra()
    with pytest.raises(ValueError):
        await device.set_charge_limit(soc_pct=101)


@pytest.mark.asyncio
async def test_stream_ultra_set_discharge_limit_valid() -> None:
    """set_discharge_limit(soc_pct=20) publishes cmsMinDsgSoc."""
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_discharge_limit(soc_pct=20)
    mock_pub.assert_called_once_with({"cmsMinDsgSoc": 20})


@pytest.mark.asyncio
async def test_stream_ultra_set_discharge_limit_rejects_above_30() -> None:
    """set_discharge_limit() raises ValueError for soc_pct > 30."""
    device = make_stream_ultra()
    with pytest.raises(ValueError):
        await device.set_discharge_limit(soc_pct=31)


@pytest.mark.asyncio
async def test_stream_ultra_set_discharge_limit_rejects_below_0() -> None:
    """set_discharge_limit() raises ValueError for soc_pct < 0."""
    device = make_stream_ultra()
    with pytest.raises(ValueError):
        await device.set_discharge_limit(soc_pct=-1)


def test_stream_ultra_handle_message_updates_status() -> None:
    """_handle_message() updates status from the MQTT payload."""
    from ecoflow.models.stream_ultra import StreamUltraStatus

    device = make_stream_ultra()
    device._handle_message("BK11TESTSN000001", _QUOTA_PAYLOAD)  # pyright: ignore[reportPrivateUsage]
    assert isinstance(device.status, StreamUltraStatus)
    assert device.status.batt_soc == pytest.approx(13.0)  # pyright: ignore[reportUnknownMemberType]


def test_stream_ultra_accumulates_mqtt_chunks() -> None:
    """MQTT data arrives in chunks; status must merge all chunks not just last."""
    from ecoflow.devices.stream_ultra import StreamUltraDevice

    rest = MagicMock()
    device = StreamUltraDevice(sn="BK11TEST", product_name="STREAM Ultra", rest=rest)

    # Chunk 1: grid power only — no SOC fields
    device._handle_message(  # pyright: ignore[reportPrivateUsage]
        "BK11TEST", {"powGetSysGrid": 1200.0, "powGetSysLoad": 500.0}
    )
    assert device.status is not None
    assert device.status.grid_power_watts == pytest.approx(1200.0)  # pyright: ignore[reportUnknownMemberType]
    assert device.status.batt_soc == pytest.approx(0.0)  # pyright: ignore[reportUnknownMemberType]  # SOC not arrived yet

    # Chunk 2: battery SOC only — grid power not repeated
    device._handle_message("BK11TEST", {"bmsBattSoc": 47.0, "cascadeSysSoc": 44})  # pyright: ignore[reportPrivateUsage]
    assert device.status is not None
    # Grid power MUST still be 1200W (preserved from chunk 1, not reset to 0)
    assert device.status.grid_power_watts == pytest.approx(1200.0)  # pyright: ignore[reportUnknownMemberType]
    assert device.status.batt_soc == pytest.approx(47.0)  # pyright: ignore[reportUnknownMemberType]  # populated from chunk 2


# ---------------------------------------------------------------------------
# Step 7 new tests: STREAM write commands (set_relay2, set_relay3, etc.)
# ---------------------------------------------------------------------------


def _assert_stream_envelope(
    mock_pub: AsyncMock,
    *,
    expected_params: dict[str, Any],
    sn: str = "BK11TESTSN000001",
) -> None:
    """Assert that _publish was called once with a complete STREAM envelope.

    STREAM devices require dirDest=1, dirSrc=1, dest=2, needAck=True plus a
    from/id/version outer wrapper — without these the device silently ignores
    commands.  The `id` field is a sequential counter so we only check it is a
    non-empty string rather than a specific value.
    """
    assert mock_pub.call_count == 1
    cmd: dict[str, Any] = mock_pub.call_args[0][0]
    assert cmd["from"] == "ecoflow-python"
    assert isinstance(cmd["id"], str) and len(cmd["id"]) > 0
    assert cmd["version"] == "1.0"
    assert cmd["sn"] == sn
    assert cmd["cmdId"] == 17
    assert cmd["cmdFunc"] == 254
    assert cmd["dirDest"] == 1
    assert cmd["dirSrc"] == 1
    assert cmd["dest"] == 2
    assert cmd["needAck"] is True
    assert cmd["params"] == expected_params


@pytest.mark.asyncio
async def test_stream_ultra_set_relay2_on() -> None:
    """set_relay2(on=True) publishes cfgRelay2Onoff=True with full STREAM envelope."""
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_relay2(on=True)
    _assert_stream_envelope(mock_pub, expected_params={"cfgRelay2Onoff": True})


@pytest.mark.asyncio
async def test_stream_ultra_set_relay2_off() -> None:
    """set_relay2(on=False) publishes cfgRelay2Onoff=False with full STREAM envelope."""
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_relay2(on=False)
    _assert_stream_envelope(mock_pub, expected_params={"cfgRelay2Onoff": False})


@pytest.mark.asyncio
async def test_stream_ultra_set_relay3_on() -> None:
    """set_relay3(on=True) publishes cfgRelay3Onoff=True with full STREAM envelope."""
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_relay3(on=True)
    _assert_stream_envelope(mock_pub, expected_params={"cfgRelay3Onoff": True})


@pytest.mark.asyncio
async def test_stream_ultra_set_grid_export_enabled() -> None:
    """set_grid_export(enabled=True) publishes cfgFeedGridMode=2 in full envelope."""
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_grid_export(enabled=True)
    _assert_stream_envelope(mock_pub, expected_params={"cfgFeedGridMode": 2})


@pytest.mark.asyncio
async def test_stream_ultra_set_grid_export_disabled() -> None:
    """set_grid_export(enabled=False) publishes cfgFeedGridMode=1 in full envelope."""
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_grid_export(enabled=False)
    _assert_stream_envelope(mock_pub, expected_params={"cfgFeedGridMode": 1})


@pytest.mark.asyncio
async def test_stream_ultra_set_backup_reserve_valid() -> None:
    """set_backup_reserve(soc_pct=20) publishes cfgBackupReverseSoc=20 in full envelope.

    Validates the complete STREAM command wrapper is present.
    """
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_backup_reserve(soc_pct=20)
    _assert_stream_envelope(mock_pub, expected_params={"cfgBackupReverseSoc": 20})


@pytest.mark.asyncio
async def test_stream_ultra_set_backup_reserve_rejects_below_3() -> None:
    """set_backup_reserve() raises ValueError for soc_pct < 3."""
    device = make_stream_ultra()
    with pytest.raises(ValueError):
        await device.set_backup_reserve(soc_pct=2)


@pytest.mark.asyncio
async def test_stream_ultra_set_backup_reserve_rejects_above_95() -> None:
    """set_backup_reserve() raises ValueError for soc_pct > 95."""
    device = make_stream_ultra()
    with pytest.raises(ValueError):
        await device.set_backup_reserve(soc_pct=96)


@pytest.mark.asyncio
async def test_stream_ultra_set_self_powered_mode_enabled() -> None:
    """set_self_powered_mode(enabled=True) publishes correct params in full envelope."""
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_self_powered_mode(enabled=True)
    _assert_stream_envelope(
        mock_pub,
        expected_params={
            "cfgEnergyStrategyOperateMode": {"operateSelfPoweredOpen": True}
        },
    )


@pytest.mark.asyncio
async def test_stream_ultra_set_ai_schedule_mode_enabled() -> None:
    """set_ai_schedule_mode(enabled=True) publishes correct params in full envelope."""
    device = make_stream_ultra()
    with patch.object(device, "_publish", new_callable=AsyncMock) as mock_pub:
        await device.set_ai_schedule_mode(enabled=True)
    _assert_stream_envelope(
        mock_pub,
        expected_params={
            "cfgEnergyStrategyOperateMode": {"operateIntelligentScheduleModeOpen": True}
        },
    )


def test_stream_ac_pro_is_stream_ultra_subclass() -> None:
    """StreamAcProDevice is a subclass of StreamUltraDevice."""
    from ecoflow.devices.stream_ac_pro import StreamAcProDevice
    from ecoflow.devices.stream_ultra import StreamUltraDevice

    assert issubclass(StreamAcProDevice, StreamUltraDevice)


@pytest.mark.asyncio
async def test_stream_ac_pro_refresh_returns_status() -> None:
    """StreamAcProDevice.refresh() returns StreamUltraStatus (same payload format)."""
    from ecoflow.devices.stream_ac_pro import StreamAcProDevice
    from ecoflow.models.stream_ultra import StreamUltraStatus

    rest = MagicMock()
    rest.get_quota = AsyncMock(return_value=_QUOTA_PAYLOAD)
    device = StreamAcProDevice(
        sn="BK31TESTSN000001", product_name="STREAM AC Pro", rest=rest
    )
    status = await device.refresh()
    assert isinstance(status, StreamUltraStatus)
    assert status.batt_soc == pytest.approx(13.0)  # pyright: ignore[reportUnknownMemberType]


async def test_command_ids_are_unique_across_device_families() -> None:
    """Regression: STREAM and plug/battery commands used two separate id
    counters, so a STREAM relay command and a plug command could both go out
    with ``id == "1"``. All envelopes now draw from one sequence."""
    from ecoflow.devices.plug import SmartPlugDevice

    mqtt = MagicMock()
    mqtt.connected = True
    mqtt.publish = AsyncMock()
    mqtt.creds.user_id = "user1"
    stream = make_stream_ultra()
    stream._mqtt = mqtt  # pyright: ignore[reportPrivateUsage]
    plug = SmartPlugDevice(
        sn="HW52TESTSN000001", product_name="Smart Plug", rest=MagicMock(), mqtt=mqtt
    )

    await plug.turn_on()
    await stream.set_relay2(on=True)
    await plug.turn_off()
    await stream.set_charge_limit(soc_pct=90)
    await stream.set_relay3(on=False)

    ids = [call.args[1]["id"] for call in mqtt.publish.call_args_list]
    assert len(ids) == 5
    assert len(set(ids)) == 5, ids
    assert [int(i) for i in ids] == sorted(int(i) for i in ids)
