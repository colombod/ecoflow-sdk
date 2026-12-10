/-!
# Smart Meter cumulative counters (review §4.7, C6)

Model of the energy fields of `SmartMeterData.from_quota_payload`
(`python/src/ecoflow/models/meter.py:86-120`) over `gridConnectionDataRecord`.

Observed behaviour (all 311 `gridConnectionDataRecord` pushes in
`tests/recordings/live-20260927` and `live-20260928`):
* `todayActive = totalActiveEnergy + totalReactiveEnergy` exactly, and it does
  not reset at midnight. So it is lifetime import + export, not a daily figure
  (C6). The SDK reads it as `lifetime_import_export_energy_wh`
  (`Parsed.lifetimeImportExportWh` here); the misnamed
  `today_active_energy_wh` is a deprecated alias with the same value.
* Single phase: `todayActiveL1 = totalActiveEnergy`.

Counters are Wh as natural numbers; the parser applies no scaling.
`energyDelta` is a desired helper (it does not exist in the SDK): the energy
between two readings, treating a decrease as a counter reset.
-/

namespace EcoflowModel.Meter

structure Record where
  totalActive : Nat
  totalReactive : Nat
  todayActive : Nat
  l1 : Nat
deriving Repr, DecidableEq

/-- Parsed energy fields (`meter.py:112-116`). -/
structure Parsed where
  totalActiveWh : Nat
  lifetimeImportExportWh : Nat
  totalExportedWh : Nat
  lifetimeL1Wh : Nat
deriving Repr, DecidableEq

def parse (r : Record) : Parsed :=
  { totalActiveWh := r.totalActive, lifetimeImportExportWh := r.todayActive,
    totalExportedWh := r.totalReactive, lifetimeL1Wh := r.l1 }

/-- The identity every recorded push satisfies. -/
def Observed (r : Record) : Prop := r.todayActive = r.totalActive + r.totalReactive

/-- Energy between two readings; a decrease means the counter restarted. -/
def energyDelta (prev cur : Nat) : Nat := if prev ≤ cur then cur - prev else cur

/-- Parsing is a projection: no scaling, every counter is copied. -/
theorem parse_projection (r : Record) :
    (parse r).totalActiveWh = r.totalActive ∧ (parse r).lifetimeImportExportWh = r.todayActive ∧
    (parse r).totalExportedWh = r.totalReactive ∧ (parse r).lifetimeL1Wh = r.l1 :=
  ⟨rfl, rfl, rfl, rfl⟩

/-- C6: under the recorded identity, `todayActive` is lifetime import + export. -/
theorem today_is_lifetime_sum (r : Record) (h : Observed r) :
    (parse r).lifetimeImportExportWh = (parse r).totalActiveWh + (parse r).totalExportedWh := h

/-- ...so it is never below lifetime import: it cannot be a daily figure that
restarts from 0 at midnight while any energy has ever been imported. -/
theorem today_ge_lifetime (r : Record) (h : Observed r) :
    (parse r).totalActiveWh ≤ (parse r).lifetimeImportExportWh := by
  rw [today_is_lifetime_sum r h]; exact Nat.le_add_right _ _

/-- Deltas are bounded by the current reading and equal the difference when
the counter did not reset. (Non-negative by type.) -/
theorem delta_no_reset (prev cur : Nat) (h : prev ≤ cur) :
    energyDelta prev cur + prev = cur := by
  simp only [energyDelta, h, ↓reduceIte]; omega

theorem delta_le_cur (prev cur : Nat) : energyDelta prev cur ≤ cur := by
  unfold energyDelta; split <;> omega

/-- Without resets, the deltas over a run of readings sum to last − first. -/
def deltaSum : Nat → List Nat → Nat
  | _, [] => 0
  | prev, cur :: rest => energyDelta prev cur + deltaSum cur rest

theorem deltaSum_telescopes (first : Nat) (xs : List Nat)
    (hmono : (first :: xs).Pairwise (· ≤ ·)) :
    deltaSum first xs + first = (first :: xs).getLast (by simp) := by
  induction xs generalizing first with
  | nil => simp [deltaSum]
  | cons x rest ih =>
    have h1 : first ≤ x := List.rel_of_pairwise_cons hmono (by simp)
    have h2 : (x :: rest).Pairwise (· ≤ ·) := (List.pairwise_cons.mp hmono).2
    have := ih x h2
    simp only [deltaSum, List.getLast_cons_cons]
    have := delta_no_reset first x h1
    omega

#guard energyDelta 12838812 12838900 = 88
#guard energyDelta 12838812 5 = 5

end EcoflowModel.Meter
