import EcoflowModel.ChgDsg

/-!
# Open conjectures

Statements that are claimed in docs or code but neither proved here nor backed
by a committed recording. Each is a `def … : Prop`: it is neither proved nor
assumed, nothing in the build depends on it, and `lake build` proves nothing
about it.

* `code2_means_charging` (review C7): the pack code `chgDsgState = 2` occurs
  only while `powGetBpCms` exceeds the noise band. `docs/history.md:94` says
  "2 = charging during a 5.2 kW grid charge", but in both recordings the pack
  code is always 0, and the *system* codes show 2 at +29.7 W (inside the noise
  band), which contradicts the analogous claim for those keys. Settle it with a
  recording that contains a real grid charge and a real discharge.
* `today_resets_at_midnight` (review C6): the property a field named
  `today_active_energy_wh` (now deprecated for
  `lifetime_import_export_energy_wh`) would need. The recordings refute it for
  `todayActive` (it rises across midnight UTC and equals lifetime import +
  export), so it is stated to name the gap, not because it is expected to hold.
-/

namespace EcoflowModel.Conjectures

open EcoflowModel.ChgDsg

/-- A pack push sample: the raw `chgDsgState` and `powGetBpCms` (W) of the same unit. -/
structure Sample where
  code : Nat
  battPower : Int

/-- Open (C7): every recorded code-2 sample has power above the noise band `θ`. -/
def code2_means_charging (θ : Int) (samples : List Sample) : Prop :=
  ∀ s ∈ samples, s.code = 2 → classify θ s.battPower = .charging

/-- Open, and refuted by the recordings (C6): a daily counter is not above the
previous reading after a local midnight. -/
def today_resets_at_midnight (readings : List (Nat × Bool × Nat)) : Prop :=
  -- (todayActive, crossedMidnightSincePrevious, previous todayActive)
  ∀ r ∈ readings, r.2.1 = true → r.1 ≤ r.2.2

end EcoflowModel.Conjectures
