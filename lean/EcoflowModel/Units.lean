/-!
# Unit scaling per transport (review §4.1)

Desired behaviour of the raw-to-physical conversions in the Smart Plug and
STREAM parsers. Values are exact rationals (`Rat`); Python computes floats,
so the property tests compare within a relative tolerance of 1e-9.

Sources (paths relative to `python/`):
* `src/ecoflow/units.py:59`             `PLUG_WATTS_FACTOR = 0.1` (`models/plug.py:22` `WATTS_RAW_FACTOR`)
* `src/ecoflow/units.py:63-69`          MQTT heartbeat factors (vol ×0.1, curr ×0.01)
* `src/ecoflow/models/plug.py:48-74`    `SmartPlugData.from_mqtt_payload` (heartbeat layout)
* `src/ecoflow/models/plug.py:76-108`   `SmartPlugData.from_quota_payload` (REST `2_1.*` layout)
* `src/ecoflow/models/stream_ultra.py:218-225,254` STREAM mV→V and mAh·mV→Wh

Assumptions:
* There are two key *layouts*, not two transports. REST `quota/all` and every
  public-API MQTT push use the REST layout (MQTT pushes are normalised to
  `2_1.*` keys by `normalize_quota_payload`, see `Normalize.lean`). Only the
  legacy envelope-less `plug_heartbeat` push uses the heartbeat layout.
* Raw readings are integers (JSON numbers the device sends as integers).
-/

namespace EcoflowModel.Units

/-- The two raw key layouts the plug parser understands. -/
inductive Layout where
  /-- REST `quota/all`, and every public-API MQTT push after normalisation. -/
  | rest
  /-- Legacy MQTT `plug_heartbeat` push (`from_mqtt_payload`). -/
  | heartbeat
deriving Repr, DecidableEq

/-- Plug power in W from the raw `watts` reading: raw ×0.1 on both layouts
(`units.py:59`, `plug.py:22,62,94`). -/
def plugWatts (_ : Layout) (raw : Int) : Rat := (raw : Rat) / 10

/-- Plug voltage in V. REST `2_1.volt` is already in volts (`plug.py:95`);
the heartbeat `vol` is in 0.1 V (`units.py:63`, `plug.py:63`). -/
def plugVolt : Layout → Int → Rat
  | .rest, raw => (raw : Rat)
  | .heartbeat, raw => (raw : Rat) / 10

/-- Plug current in A. REST `2_1.current` is in mA (`plug.py:96`);
the heartbeat `curr` is in 0.01 A (`units.py:66`, `plug.py:64`). -/
def plugCurrent : Layout → Int → Rat
  | .rest, raw => (raw : Rat) / 1000
  | .heartbeat, raw => (raw : Rat) / 100

/-- Plug temperature in °C. REST `2_1.temp` is already °C (`plug.py:99`);
the heartbeat `temp` is in 0.1 °C (`plug.py:71`). -/
def plugTemp : Layout → Int → Rat
  | .rest, raw => (raw : Rat)
  | .heartbeat, raw => (raw : Rat) / 10

/-- REST brightness percent: `round(raw / 1023 * 100) if raw > 0 else 0`
(`plug.py:100-104`). `raw * 100 / 1023` is never exactly `k + 1/2` (1023 is odd),
so Python's round-half-even equals round-half-up here, which is
`(raw * 200 + 1023) / 2046` in natural-number division. -/
def brightnessPct (raw : Nat) : Nat :=
  if raw > 0 then (raw * 200 + 1023) / 2046 else 0

/-- STREAM battery voltage in V from `vBat`/pack `vol` in mV (`stream_ultra.py:254`). -/
def streamVolt (mv : Int) : Rat := (mv : Rat) / 1000

/-- STREAM capacity in Wh: `mAh * mV / 1_000_000` when `mV > 0`, else 0
(`stream_ultra.py:222-225`). -/
def whOf (mah : Nat) (mv : Int) : Rat :=
  if mv > 0 then ((mah : Rat) * (mv : Rat)) / 1000000 else 0

/-! ## Theorems -/

/-- Power uses the same ×0.1 factor whichever layout carried it. -/
theorem plugWatts_layout_agree (raw : Int) :
    plugWatts .rest raw = plugWatts .heartbeat raw := rfl

/-- Distinct raw readings give distinct wattages (no information lost). -/
theorem plugWatts_injective (l : Layout) (a b : Int)
    (h : plugWatts l a = plugWatts l b) : a = b := by
  unfold plugWatts at h
  have : (a : Rat) = b := by grind
  exact Rat.intCast_inj.mp this

/-- A non-negative raw reading never becomes a negative wattage. -/
theorem plugWatts_nonneg (l : Layout) (raw : Int) (h : 0 ≤ raw) :
    0 ≤ plugWatts l raw := by
  have := (Rat.intCast_nonneg).mpr h
  unfold plugWatts; grind

/-- Raw watts are tenths of a watt: ten times the result is the raw value. -/
theorem plugWatts_tenths (l : Layout) (raw : Int) : plugWatts l raw * 10 = raw := by
  unfold plugWatts; grind

/-- Quirk: REST volts are taken as-is. -/
theorem plugVolt_rest_identity (raw : Int) : plugVolt .rest raw = raw := rfl

/-- The heartbeat `vol` is in tenths of a volt. -/
theorem plugVolt_heartbeat_tenths (raw : Int) : plugVolt .heartbeat raw * 10 = raw := by
  simp only [plugVolt]; grind

/-- The two volt conventions disagree on every non-zero reading, so feeding
a REST value to the heartbeat parser (or the reverse) is always visible. -/
theorem plugVolt_layouts_differ (raw : Int) (h : raw ≠ 0) :
    plugVolt .rest raw ≠ plugVolt .heartbeat raw := by
  simp only [plugVolt]
  intro h2
  have : (raw : Rat) = 0 := by grind
  exact h (by simpa using this)

/-- REST current is in mA: the result times 1000 is the raw value. -/
theorem plugCurrent_rest_mA (raw : Int) : plugCurrent .rest raw * 1000 = raw := by
  simp only [plugCurrent]; grind

/-- Temperature is divided by 10 on the heartbeat layout only. -/
theorem plugTemp_rest_identity (raw : Int) : plugTemp .rest raw = raw := rfl

theorem plugTemp_heartbeat_tenths (raw : Int) : plugTemp .heartbeat raw * 10 = raw := by
  simp only [plugTemp]; grind

/-- Brightness stays within 0–100 % for every raw value the device accepts. -/
theorem brightness_range (raw : Nat) (h : raw ≤ 1023) : brightnessPct raw ≤ 100 := by
  unfold brightnessPct; split <;> omega

theorem brightness_full : brightnessPct 1023 = 100 := by decide

theorem brightness_zero : brightnessPct 0 = 0 := by decide

/-- Brightness is monotone in the raw value. -/
theorem brightness_mono (a b : Nat) (h : a ≤ b) : brightnessPct a ≤ brightnessPct b := by
  unfold brightnessPct; split <;> split <;> omega

/-- `brightnessPct` is the nearest integer to `raw * 100 / 1023`:
`|1023 * pct - 100 * raw| ≤ 1023 / 2`. -/
theorem brightness_nearest (raw : Nat) (h : 0 < raw) :
    2 * 100 * raw ≤ 1023 * (2 * brightnessPct raw + 1) ∧
    1023 * (2 * brightnessPct raw) ≤ 2 * 100 * raw + 1023 := by
  unfold brightnessPct; simp only [h, ↓reduceIte]; omega

/-- STREAM mV→V. -/
theorem streamVolt_mV (mv : Int) : streamVolt mv * 1000 = mv := by
  unfold streamVolt; grind

/-- With no voltage there is no energy figure. -/
theorem wh_zero_volt (mah : Nat) : whOf mah 0 = 0 := by
  simp [whOf]

/-- Remaining capacity never exceeds full capacity in Wh when it does in mAh. -/
theorem wh_mono (remain full : Nat) (mv : Int) (h : remain ≤ full) :
    whOf remain mv ≤ whOf full mv := by
  unfold whOf
  split
  · rename_i hv
    have h1 : (remain : Rat) ≤ (full : Rat) := by exact_mod_cast h
    have h2 : (0 : Rat) ≤ (mv : Rat) := (Rat.intCast_nonneg).mpr (by omega)
    have h3 : (remain : Rat) * mv ≤ (full : Rat) * mv := Rat.mul_le_mul_of_nonneg_right h1 h2
    grind
  · exact Rat.le_refl

/-! ## Bounded checks -/

#guard (List.range 1024).all fun r => brightnessPct r ≤ 100
#guard brightnessPct 1 = 0 ∧ brightnessPct 6 = 1 ∧ brightnessPct 512 = 50
#guard plugWatts .rest 1030 = (103 : Rat)

end EcoflowModel.Units
