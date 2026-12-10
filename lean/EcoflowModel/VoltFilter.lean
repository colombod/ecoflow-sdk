/-!
# Smart Plug MQTT view: REST seeding and the transient volt-0 filter (review §4.5, C1, C16)

Model of `SmartPlugDevice.refresh` and `SmartPlugDevice._on_message`
(`python/src/ecoflow/devices/plug.py:21-64`, after the fix in PR #34).

* Quirk 15 (recorded live, 4 of 4 cases): the plug pushes `volt: 0` about 2 s
  before the real mains voltage. While a non-zero voltage is known, a pushed
  `2_1.volt = 0` is dropped; every other key in the same push is applied
  (`plug.py:47-48`).
* C1 (fixed in PR #34): MQTT pushes are partial (`switchSta`, `current`,
  `brightness`, `maxWatts` are never pushed). `refresh()` seeds the MQTT view
  with every REST field the view has never received (`plug.py:35-38`), so a
  later push keeps them.

The view is a flat map from REST keys (`2_1.*`) to integer readings; booleans
such as `switchSta` are 0/1. Flat keys never nest, so the merge is the flat
case of `Merge.merge`.

Assumption: a reading that Python tests for truth (`values.get("2_1.volt")`)
is an integer, so "truthy" is "present and non-zero".
-/

namespace EcoflowModel.VoltFilter

abbrev View := List (String × Int)

def voltKey : String := "2_1.volt"

/-- Flat right-biased merge (`TelemetryState.updated` on flat payloads). -/
def put (s d : View) : View := d ++ s.filter fun x => (d.lookup x.1).isNone

/-- Seed the MQTT view with the REST fields it has never received (`plug.py:35-38`). -/
def seed (mqtt rest : View) : View :=
  put mqtt (rest.filter fun x => (mqtt.lookup x.1).isNone)

/-- The volt-0 filter (`plug.py:47-48`). -/
def filterVolt (mqtt push : View) : View :=
  if push.lookup voltKey = some 0 ∧ (mqtt.lookup voltKey).getD 0 ≠ 0 then
    push.filter fun x => x.1 != voltKey
  else push

/-- One MQTT push (`plug.py:42-64`); an emptied push changes nothing. -/
def onMessage (mqtt push : View) : View :=
  let p := filterVolt mqtt push
  if p.isEmpty then mqtt else put mqtt p

/-! ## Lemmas -/

theorem lookup_filter_key (p : String → Bool) (s : View) (q : String) :
    (s.filter fun x => p x.1).lookup q = if p q then s.lookup q else none := by
  induction s with
  | nil => split <;> rfl
  | cons x s ih =>
    obtain ⟨k, v⟩ := x
    simp only [List.filter_cons]
    by_cases hk : q = k
    · subst hk
      by_cases hp : p q <;> simp [hp, ih]
    · have hne : (q == k) = false := by simp [hk]
      by_cases hp : p k <;> simp [hp, List.lookup_cons, hne, ih]

theorem lookup_put (s d : View) (q : String) :
    (put s d).lookup q = match d.lookup q with
      | some v => some v
      | none => s.lookup q := by
  unfold put
  rw [List.lookup_append, lookup_filter_key (fun k => (d.lookup k).isNone) s q]
  cases d.lookup q <;> simp

theorem lookup_onMessage_untouched (mqtt push : View) (k : String)
    (h : (filterVolt mqtt push).lookup k = none) : (onMessage mqtt push).lookup k = mqtt.lookup k := by
  unfold onMessage
  simp only
  split
  · rfl
  · rw [lookup_put, h]

theorem lookup_onMessage_some (mqtt push : View) (k : String) (v : Int)
    (h : (filterVolt mqtt push).lookup k = some v) : (onMessage mqtt push).lookup k = some v := by
  unfold onMessage
  simp only
  split
  · rename_i he
    simp only [List.isEmpty_iff] at he
    rw [he] at h; simp at h
  · rw [lookup_put, h]

/-! ## Theorems -/

/-- A known non-zero voltage is never replaced by a pushed 0. -/
theorem keeps_known (mqtt push : View) (v : Int) (hv : mqtt.lookup voltKey = some v) (hv0 : v ≠ 0)
    (hp : push.lookup voltKey = some 0) : (onMessage mqtt push).lookup voltKey = some v := by
  rw [lookup_onMessage_untouched mqtt push voltKey]
  · exact hv
  · unfold filterVolt
    have hc : push.lookup voltKey = some 0 ∧ (mqtt.lookup voltKey).getD 0 ≠ 0 := by
      simp [hp, hv, hv0]
    rw [show (if push.lookup voltKey = some 0 ∧ (mqtt.lookup voltKey).getD 0 ≠ 0 then
        push.filter (fun x => x.1 != voltKey) else push) = push.filter (fun x => x.1 != voltKey)
      from by split <;> simp_all]
    rw [lookup_filter_key (fun q => q != voltKey) push voltKey]
    simp

/-- A real (non-zero) voltage reading is always accepted, first or not. -/
theorem accepts_real (mqtt push : View) (x : Int) (hx : push.lookup voltKey = some x) (hx0 : x ≠ 0) :
    (onMessage mqtt push).lookup voltKey = some x := by
  apply lookup_onMessage_some
  unfold filterVolt
  simp [hx, hx0]

/-- Only the voltage is ever dropped: every other pushed key is applied
(recorded at t=300.4 s: `volt: 0` and `watts: 1020` together; watts applies). -/
theorem only_volt_dropped (mqtt push : View) (k : String) (w : Int) (hk : k ≠ voltKey)
    (hw : push.lookup k = some w) : (onMessage mqtt push).lookup k = some w := by
  apply lookup_onMessage_some
  unfold filterVolt
  split
  · rw [lookup_filter_key (fun q => q != voltKey) push k]; simp [hk, hw]
  · exact hw

/-- Keys a push does not carry keep their previous value (the C1 property:
REST-only fields such as `switchSta` survive every push). -/
theorem untouched_kept (mqtt push : View) (k : String) (h : push.lookup k = none) :
    (onMessage mqtt push).lookup k = mqtt.lookup k := by
  apply lookup_onMessage_untouched
  unfold filterVolt
  split
  · rw [lookup_filter_key (fun q => q != voltKey) push k]; simp [h]
  · exact h

/-- Trace safety: once a non-zero voltage is known, no later view shows 0 V
(or loses the voltage), whatever pushes follow. -/
theorem trace_safety (pushes : List View) (s : View) (v : Int)
    (hv : s.lookup voltKey = some v) (hv0 : v ≠ 0) :
    ∃ v', (pushes.foldl onMessage s).lookup voltKey = some v' ∧ v' ≠ 0 := by
  induction pushes generalizing s v with
  | nil => exact ⟨v, hv, hv0⟩
  | cons p ps ih =>
    simp only [List.foldl_cons]
    cases hp : p.lookup voltKey with
    | none => exact ih _ v (by rw [untouched_kept s p voltKey hp]; exact hv) hv0
    | some x =>
      by_cases hx : x = 0
      · subst hx; exact ih _ v (keeps_known s p v hv hv0 hp) hv0
      · exact ih _ x (accepts_real s p x hp hx) hx

/-- Seeding never overwrites a field MQTT has already delivered. -/
theorem seed_keeps_mqtt (mqtt rest : View) (k : String) (v : Int) (h : mqtt.lookup k = some v) :
    (seed mqtt rest).lookup k = some v := by
  unfold seed
  rw [lookup_put, lookup_filter_key (fun q => (mqtt.lookup q).isNone) rest k]
  simp [h]

/-- Seeding adds every REST field MQTT has never received. -/
theorem seed_adds_missing (mqtt rest : View) (k : String) (h : mqtt.lookup k = none) :
    (seed mqtt rest).lookup k = rest.lookup k := by
  unfold seed
  rw [lookup_put, lookup_filter_key (fun q => (mqtt.lookup q).isNone) rest k]
  cases hr : rest.lookup k <;> simp [h]

/-- C1: after `refresh()`, a push that does not carry a REST-only field keeps
the REST value (a plug that is on stays on). -/
theorem rest_field_survives_push (mqtt rest push : View) (k : String) (v : Int)
    (hm : mqtt.lookup k = none) (hr : rest.lookup k = some v) (hp : push.lookup k = none) :
    (onMessage (seed mqtt rest) push).lookup k = some v := by
  rw [untouched_kept _ push k hp, seed_adds_missing mqtt rest k hm, hr]

/-- With the REST seed, the very first MQTT `volt: 0` after `refresh()` is filtered. -/
theorem seeded_first_zero_filtered (mqtt rest push : View) (v : Int)
    (hm : mqtt.lookup voltKey = none) (hr : rest.lookup voltKey = some v) (hv0 : v ≠ 0)
    (hp : push.lookup voltKey = some 0) :
    (onMessage (seed mqtt rest) push).lookup voltKey = some v :=
  keeps_known _ push v (by rw [seed_adds_missing mqtt rest voltKey hm, hr]) hv0 hp

/-- Quirk C16, recorded as the current decision (not a desired property): with
no voltage known at all (no `refresh()`, no earlier push), a first `volt: 0`
is shown. `tests/test_device_plug.py` pins this; AGENTS.md says "0 is never
real", which argues for filtering it unconditionally. -/
theorem unseeded_first_zero_visible :
    (onMessage [] [(voltKey, 0)]).lookup voltKey = some 0 := by decide

/-! ## Bounded checks -/

-- Recorded pair at t=300.4 s: `volt: 0` with `watts: 1020` while 230 V is known.
#guard (onMessage [("2_1.volt", 230), ("2_1.switchSta", 1)]
          [("2_1.volt", 0), ("2_1.watts", 1020)]).lookup "2_1.volt" == some 230
#guard (onMessage [("2_1.volt", 230)] [("2_1.volt", 0), ("2_1.watts", 1020)]).lookup "2_1.watts"
  == some 1020
#guard (onMessage (seed [] [("2_1.switchSta", 1), ("2_1.volt", 231)])
          [("2_1.watts", 1030)]).lookup "2_1.switchSta" == some 1

end EcoflowModel.VoltFilter
