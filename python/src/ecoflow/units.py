"""Unit-scaling factors for raw EcoFlow telemetry, in one place.

Each parser converts a raw field to an SI-ish unit with one of these
constants. ``*_FACTOR`` constants multiply the raw value; ``*_PER_*``
constants divide it. The values *and* the operation are part of the public
numbers: ``x * 0.1`` and ``x / 10`` differ in floating point, so a site that
divides must keep dividing. Pinned by ``tests/properties/test_units_properties.py``
and the Lean ``EcoflowModel.Units`` theorems.

================  ===========================  ========  ==============================
Device / layout   Raw field                    Raw unit  Conversion
================  ===========================  ========  ==============================
Plug REST         ``2_1.watts``                0.1 W     × PLUG_WATTS_FACTOR
Plug REST         ``2_1.current``              mA        / MILLI_PER_UNIT
Plug REST         ``2_1.volt``, ``2_1.temp``   V, °C     none (Quirk: already native)
Plug REST         ``2_1.brightness``           0–1023    / PLUG_BRIGHTNESS_RAW_MAX × 100
Plug heartbeat    ``watts``                    0.1 W     × PLUG_WATTS_FACTOR
Plug heartbeat    ``vol``                      0.1 V     × PLUG_HEARTBEAT_VOLT_FACTOR
Plug heartbeat    ``curr``                     0.01 A    × PLUG_HEARTBEAT_CURRENT_FACTOR
Plug heartbeat    ``watth5``                   0.1 Wh    × PLUG_HEARTBEAT_ENERGY_FACTOR
Plug heartbeat    ``temp``                     0.1 °C    / DECI_PER_UNIT
STREAM            ``vBat`` / pack ``vol``      mV        / MILLI_PER_UNIT
STREAM            ``min/maxCellVol``           mV        / MILLI_PER_UNIT
STREAM            ``remain/fullCap`` × mV      mAh·mV    / MAH_MV_PER_WH → Wh
STREAM            temps, powers, energies      °C, W, Wh none
DELTA/RIVER BMS   ``vol``, ``amp``             mV, mA    / MILLI_PER_UNIT
DELTA/RIVER BMS   ``min/maxCellVol``           mV        / MILLI_PER_UNIT
DELTA/RIVER BMS   ``temp``, cell temps         0.1 °C    / DECI_PER_UNIT
DELTA/RIVER inv   ``invInTemp``                0.1 °C    / DECI_PER_UNIT
DELTA/RIVER MPPT  ``inVol``                    0.1 V     / DECI_PER_UNIT
DELTA/RIVER MPPT  ``inAmp``                    0.01 A    / CENTI_PER_UNIT
Wave 3 (private)  ``bms_batt_vol/amp``         mV, mA    / MILLI_PER_UNIT
Wave 3, Meter     temps, powers, energies      °C, W, Wh none
================  ===========================  ========  ==============================
"""

from __future__ import annotations

# Divisors (raw / constant).
MILLI_PER_UNIT: float = 1000.0
"""mV → V, mA → A."""

DECI_PER_UNIT: float = 10.0
"""0.1 V → V, 0.1 °C → °C."""

CENTI_PER_UNIT: float = 100.0
"""0.01 A → A."""

MAH_MV_PER_WH: int = 1_000_000
"""mAh × mV → Wh. An int, so integer products divide exactly as before."""

PLUG_BRIGHTNESS_RAW_MAX: int = 1023
"""Smart Plug LED brightness: raw 0–1023 maps to 0–100 % in the app."""

# Multipliers (raw × constant).
# QUIRK: the Smart Plug raw 'watts' field is 10× actual wattage, on both REST
# and the heartbeat. Confirmed against Smart Plug firmware v1.x, 2024-11, and
# vector tests/vectors/smart_plug/payload_power.json (raw=2640 → 264.0 W).
PLUG_WATTS_FACTOR: float = 0.1

# Heartbeat-only (``plug_heartbeat`` layout, ``SmartPlugData.from_mqtt_payload``).
# REST quota/all uses different scaling for volt and temp (see table above).
PLUG_HEARTBEAT_VOLT_FACTOR: float = 0.1
"""raw=2300 → 230.0 V."""

PLUG_HEARTBEAT_CURRENT_FACTOR: float = 0.01
"""raw=54 → 0.54 A."""

PLUG_HEARTBEAT_ENERGY_FACTOR: float = 0.1
"""raw=456 → 45.6 Wh."""
