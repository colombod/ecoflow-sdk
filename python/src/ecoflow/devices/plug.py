"""SmartPlugDevice abstraction for EcoFlow Smart Plug devices."""

from __future__ import annotations

from typing import Any

from ecoflow.devices.base import BaseDevice
from ecoflow.models.plug import SmartPlugData
from ecoflow.telemetry import TelemetryState
from ecoflow.units import PLUG_BRIGHTNESS_RAW_MAX


class SmartPlugDevice(BaseDevice):
    """EcoFlow Smart Plug device with on/off/toggle/brightness/max_watts controls."""

    def __init__(self, **kwargs: Any) -> None:  # noqa: ANN401
        super().__init__(**kwargs)
        self.data: SmartPlugData | None = None
        # REST is a standalone view; MQTT retains its own partial readings.
        self._mqtt_telemetry = TelemetryState()

    async def refresh(self) -> SmartPlugData:
        """Fetch current device state via REST and return a SmartPlugData."""
        raw = await self._rest.get_quota(self.sn)
        # REST returns a standalone snapshot; its metadata must match that view.
        candidate = TelemetryState().updated(raw)
        data = SmartPlugData.from_quota_payload(self.sn, candidate.values)
        data.product_name = self.product_name
        self._telemetry = candidate
        # MQTT pushes are partial: the plug never pushes ``switchSta``,
        # ``current``, ``brightness`` or ``maxWatts`` (live-20260927/28). Seed
        # the MQTT view with the fields it has never received, so a later push
        # updates what it carries and keeps the rest, instead of resetting them
        # to parser defaults (which reported a plug drawing 103 W as off).
        # Fields MQTT already holds keep their MQTT values and receipt times.
        known = self._mqtt_telemetry.values
        missing = {k: v for k, v in raw.items() if k not in known}
        if missing:
            self._mqtt_telemetry = self._mqtt_telemetry.updated(missing)
        self.data = data
        return data

    def _on_message(self, sn: str, data: dict[str, Any]) -> None:  # type: ignore[type-arg]
        """Update data from an incoming MQTT payload, accumulating chunks."""
        # QUIRK (recorded live 2026-09-27/28, 4 of 4 cases): the plug pushes
        # ``volt: 0`` about 2 s before the real mains voltage. A plug that is
        # reporting is powered, so 0 V is never real — keep the known value.
        if data.get("2_1.volt") == 0 and self._mqtt_telemetry.values.get("2_1.volt"):
            data = {k: v for k, v in data.items() if k != "2_1.volt"}
        if not data:
            return
        candidate = self._mqtt_telemetry.updated(data)
        raw = candidate.values
        # Public-API pushes are normalised to the REST "2_1.*" key layout. Pick
        # the parser from this push's layout: the retained view can also hold
        # "2_1.*" fields seeded from REST.
        if "plug_heartbeat" not in data and any(k.startswith("2_1.") for k in raw):
            snapshot = SmartPlugData.from_quota_payload(sn, raw)
        else:
            snapshot = SmartPlugData.from_mqtt_payload(sn, raw)
        snapshot.product_name = self.product_name
        self._mqtt_telemetry = candidate
        self._telemetry = candidate
        self.data = snapshot
        self._notify_callbacks(snapshot)

    async def turn_on(self) -> None:
        """Turn the smart plug relay ON."""
        await self._publish(
            {
                "cmdCode": "WN511_SOCKET_SET_PLUG_SWITCH_MESSAGE",
                "params": {"plugSwitch": 1},
            }
        )

    async def turn_off(self) -> None:
        """Turn the smart plug relay OFF."""
        await self._publish(
            {
                "cmdCode": "WN511_SOCKET_SET_PLUG_SWITCH_MESSAGE",
                "params": {"plugSwitch": 0},
            }
        )

    async def toggle(self) -> None:
        """Toggle the smart plug on or off.

        If device state is unknown, refreshes first.
        """
        if self.data is None:
            await self.refresh()
        if self.data and self.data.is_on:
            await self.turn_off()
        else:
            await self.turn_on()

    async def set_brightness(self, brightness: int) -> None:
        """Set LED indicator brightness (0–1023 raw, maps to 0–100% in EcoFlow app).

        Raises:
            ValueError: if brightness is not between 0 and 1023 inclusive.
        """
        if not 0 <= brightness <= PLUG_BRIGHTNESS_RAW_MAX:
            raise ValueError(f"brightness must be 0–1023, got {brightness}")
        await self._publish(
            {
                "cmdCode": "WN511_SOCKET_SET_BRIGHTNESS_PACK",
                "params": {"brightness": brightness},
            }
        )

    async def set_max_watts(self, max_watts: int) -> None:
        """Set maximum load power limit in Watts (0–2500W).

        Raises:
            ValueError: if max_watts is not between 0 and 2500 inclusive.
        """
        if not 0 <= max_watts <= 2500:
            raise ValueError(f"max_watts must be 0–2500, got {max_watts}")
        await self._publish(
            {
                "cmdCode": "WN511_SOCKET_SET_MAX_WATTS",
                "params": {"maxWatts": max_watts},
            }
        )
