/-!
# STREAM charge/discharge state (review §4.6, C7)

Model of `StreamUltraStatus.is_charging` (`python/src/ecoflow/models/stream_ultra.py:182-185`)
and `charge_discharge_state = int(data.get("chgDsgState", 0))` (`stream_ultra.py:250`).

The code keeps the raw pack code and calls code 2 "charging". No committed
recording backs that mapping (C7): the pack `chgDsgState` is 0 in all 55 pack
pushes, and the system keys `bmsChgDsgState`/`cmsChgDsgState` show 2 at
+29.7 W, which the model's own docstring calls idle noise. So:

* `is_charging_iff` states the current mapping (proved, but unvalidated);
* `classify` is the desired power-based classification, with a noise band
  `θ` (in W) around 0 for `powGetBpCms`;
* whether code 2 implies `powGetBpCms > θ` is an empirical claim, recorded
  as an open conjecture in `Conjectures.lean`, not proved.
-/

namespace EcoflowModel.ChgDsg

/-- Raw pack code, kept uninterpreted. Missing key reads as 0 (`stream_ultra.py:250`). -/
def chargeCode (raw : Option Nat) : Nat := raw.getD 0

/-- `is_charging` (`stream_ultra.py:185`). -/
def isCharging (code : Nat) : Bool := code == 2

inductive ChargeState where
  | idle | charging | discharging
deriving Repr, DecidableEq

/-- Desired: classify battery power (W, positive = into the battery) with a noise band `θ`. -/
def classify (θ p : Int) : ChargeState :=
  if p > θ then .charging else if p < -θ then .discharging else .idle

theorem is_charging_iff (code : Nat) : isCharging code = true ↔ code = 2 := by
  simp [isCharging]

/-- The pack key, not the system keys, decides `is_charging`; a missing key is not charging. -/
theorem missing_code_not_charging : isCharging (chargeCode none) = false := by decide

theorem classify_charging (θ p : Int) (h : p > θ) : classify θ p = .charging := by
  simp [classify, h]

theorem classify_discharging (θ p : Int) (hθ : 0 ≤ θ) (h : p < -θ) :
    classify θ p = .discharging := by
  have : ¬ p > θ := by omega
  simp [classify, this, h]

/-- Readings inside the noise band are idle (e.g. +25…+40 W with θ = 50). -/
theorem classify_idle (θ p : Int) (h1 : p ≤ θ) (h2 : -θ ≤ p) : classify θ p = .idle := by
  have a : ¬ p > θ := by omega
  have b : ¬ p < -θ := by omega
  simp [classify, a, b]

/-- Charging and discharging exclude each other for any non-negative band. -/
theorem classify_sign (θ p : Int) (hθ : 0 ≤ θ) :
    (classify θ p = .charging → p > 0) ∧ (classify θ p = .discharging → p < 0) := by
  unfold classify
  constructor <;> intro h <;> split at h <;> (try split at h) <;> first | omega | cases h

end EcoflowModel.ChgDsg
