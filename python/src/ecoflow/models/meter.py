"""Smart meter device models for EcoFlow grid energy monitoring."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass
class SmartMeterData:
    """Live grid data from an EcoFlow Smart Home Meter (3-phase capable).

    NOTE: Smart Meter returns empty {} from REST /quota/all.
    Data arrives exclusively via MQTT topic /open/{user_id}/{sn}/quota.
    Confirmed from live device BK21XXXXXXXXXX on 2026-05-29.
    """

    sn: str = ""
    product_name: str = ""
    online: bool = False

    # System-level totals
    grid_power_watts: float = 0.0
    """Total grid power. Positive = importing, negative = exporting.

    From powGetSysGrid.
    """
    grid_status: str = ""
    """Grid connection status string (e.g. 'PANEL_GRID_IN'). From gridConnectionSta."""
    power_factor: float = 0.0

    # Per-phase readings (L1/L2/L3 — L2 and L3 are 0.0 on single-phase installs)
    voltage_l1: float = 0.0
    voltage_l2: float = 0.0
    voltage_l3: float = 0.0
    power_l1: float = 0.0
    power_l2: float = 0.0
    power_l3: float = 0.0
    current_l1: float = 0.0
    current_l2: float = 0.0
    current_l3: float = 0.0
    phase_l1_active: bool = False
    phase_l2_active: bool = False
    phase_l3_active: bool = False

    # Energy totals (units are Wh based on field scale)
    total_active_energy_wh: float = 0.0
    today_active_energy_wh: float = 0.0
    """Deprecated: use ``lifetime_import_export_energy_wh`` (same value).

    Despite its name this is not a daily figure. It is read from
    ``todayActive``, which in every recorded push equals
    ``totalActiveEnergy + totalReactiveEnergy`` (lifetime import + export) and
    does not reset at midnight. Kept for compatibility; it will be removed in a
    later release."""
    total_exported_energy_wh: float = 0.0
    """Lifetime energy exported to the grid (Wh).
    QUIRK: EcoFlow names this field 'totalReactiveEnergy' but it measures exported Wh,
    not reactive power in VAr·h. Confirmed by tolwi/hassio-ecoflow-cloud research
    2026-05-29."""

    # Per-phase lifetime energy
    lifetime_energy_l1_wh: float = 0.0
    """Lifetime cumulative per-phase energy L1 (Wh). From todayActiveL1.
    QUIRK: EcoFlow names these 'todayActiveL1/L2/L3' but they represent lifetime
    cumulative per-phase energy, not daily. Source: research 2026-05-29."""
    lifetime_energy_l2_wh: float = 0.0
    """Lifetime cumulative per-phase energy L2 (Wh). From todayActiveL2.
    See lifetime_energy_l1_wh for naming quirk notes."""
    lifetime_energy_l3_wh: float = 0.0
    """Lifetime cumulative per-phase energy L3 (Wh). From todayActiveL3.
    See lifetime_energy_l1_wh for naming quirk notes."""

    updated_at: datetime | None = None

    lifetime_import_export_energy_wh: float = 0.0
    """Lifetime energy imported plus exported (Wh). From ``todayActive``.

    QUIRK: EcoFlow names the key 'todayActive', but in all 311 recorded
    ``gridConnectionDataRecord`` pushes it equals
    ``totalActiveEnergy + totalReactiveEnergy`` exactly
    (``total_active_energy_wh + total_exported_energy_wh``) and keeps rising
    across midnight. Lean: ``EcoflowModel.Meter.today_is_lifetime_sum``."""

    @classmethod
    def from_quota_payload(cls, sn: str, data: dict[str, Any]) -> SmartMeterData:
        """Parse MQTT quota payload for Smart Home Meter (BK21 devices).

        NOTE: Smart Meter returns empty {} from REST /quota/all.
        Data arrives exclusively via MQTT topic /open/{user_id}/{sn}/quota.
        """
        record: dict[str, Any] = data.get("gridConnectionDataRecord", {})
        return cls(
            sn=sn,
            online=bool(data),
            grid_power_watts=float(data.get("powGetSysGrid", 0)),
            grid_status=str(data.get("gridConnectionSta", "")),
            power_factor=float(data.get("gridConnectionPowerFactor", 0)),
            voltage_l1=float(data.get("gridConnectionVolL1", 0)),
            voltage_l2=float(data.get("gridConnectionVolL2", 0)),
            voltage_l3=float(data.get("gridConnectionVolL3", 0)),
            power_l1=float(data.get("gridConnectionPowerL1", 0)),
            power_l2=float(data.get("gridConnectionPowerL2", 0)),
            power_l3=float(data.get("gridConnectionPowerL3", 0)),
            current_l1=float(data.get("gridConnectionAmpL1", 0)),
            current_l2=float(data.get("gridConnectionAmpL2", 0)),
            current_l3=float(data.get("gridConnectionAmpL3", 0)),
            phase_l1_active=bool(data.get("gridConnectionFlagL1", False)),
            phase_l2_active=bool(data.get("gridConnectionFlagL2", False)),
            phase_l3_active=bool(data.get("gridConnectionFlagL3", False)),
            total_active_energy_wh=float(record.get("totalActiveEnergy", 0)),
            today_active_energy_wh=float(record.get("todayActive", 0)),
            lifetime_import_export_energy_wh=float(record.get("todayActive", 0)),
            total_exported_energy_wh=float(record.get("totalReactiveEnergy", 0)),
            lifetime_energy_l1_wh=float(record.get("todayActiveL1", 0)),
            lifetime_energy_l2_wh=float(record.get("todayActiveL2", 0)),
            lifetime_energy_l3_wh=float(record.get("todayActiveL3", 0)),
            updated_at=datetime.now(UTC) if data else None,
        )

    # Alias for clarity when called from MQTT dispatch path.
    from_mqtt_payload = from_quota_payload
