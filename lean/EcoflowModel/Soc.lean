/-!
# STREAM SOC selection with fallback (review §4.2)

Desired behaviour of the battery-SOC choice in
`StreamUltraStatus.from_quota_payload` (`python/src/ecoflow/models/stream_ultra.py:208-211`):

```python
bms_soc = float(data.get("bmsBattSoc", 0))
pack_soc = float(data.get("soc", 0))
cms_soc = float(data.get("cmsBattSoc", 0))
batt_soc = bms_soc or pack_soc or cms_soc
```

Sources, in order of preference: the unit's own BMS (`bmsBattSoc`), the
battery-pack push (`soc`), then the CMS aggregate (`cmsBattSoc`).

Quirk (recorded): a cascade *slave* reports `cmsBattSoc = 0` while its pack
reports the real SOC, so a zero from the CMS aggregate is never trusted.

A key that is *absent* is unknown, not 0 % (review C4, fixed). The model returns
`Option Rat`; `none` means "unknown", and Python's `select_batt_soc` returns
`None`. Before the fix, Python turned a missing key into `0` and reported
`batt_soc = 0.0` before the first SOC arrived, and permanently for a REST-only
cascade slave; `pythonSelect` below models that former code.

Assumption: SOC readings are in [0, 100]; the device sends no negative SOC.
-/

namespace EcoflowModel.Soc

/-- A reading that is present and positive. -/
def positive : Option Rat → Option Rat
  | some x => if 0 < x then some x else none
  | none => none

/-- Desired SOC selection: the first positive reading in preference order.
If none is positive, an explicit `0` from the unit's own BMS or pack is a real
0 %; the CMS aggregate's `0` is not (cascade-slave quirk), and missing keys
are unknown. -/
def select (bms pack cms : Option Rat) : Option Rat :=
  match positive bms with
  | some x => some x
  | none =>
    match positive pack with
    | some x => some x
    | none =>
      match positive cms with
      | some x => some x
      | none => if bms = some 0 ∨ pack = some 0 then some 0 else none

/-- The value the Python code computed before the C4 fix: missing keys read as
0 and `or` skipped zeros. Kept to show where the old and new behaviour agree. -/
def pythonSelect (bms pack cms : Option Rat) : Rat :=
  let b := bms.getD 0
  let p := pack.getD 0
  let c := cms.getD 0
  if b ≠ 0 then b else if p ≠ 0 then p else c

theorem positive_some {o : Option Rat} {x : Rat} (h : positive o = some x) :
    o = some x ∧ 0 < x := by
  cases o with
  | none => simp [positive] at h
  | some y =>
    simp only [positive] at h
    split at h
    · cases h; exact ⟨rfl, by assumption⟩
    · cases h

theorem positive_none {o : Option Rat} (h : positive o = none) :
    o = none ∨ ∃ x, o = some x ∧ ¬ 0 < x := by
  cases o with
  | none => exact Or.inl rfl
  | some y =>
    simp only [positive] at h
    split at h
    · cases h
    · exact Or.inr ⟨y, rfl, by assumption⟩

theorem positive_of_pos {x : Rat} (h : 0 < x) : positive (some x) = some x := by
  simp [positive, h]

/-- A positive BMS reading always wins. -/
theorem select_prefers_bms (bms pack cms : Option Rat) (x : Rat)
    (hb : bms = some x) (hx : 0 < x) : select bms pack cms = some x := by
  subst hb; simp [select, positive_of_pos hx]

/-- Cascade-slave quirk: with no BMS reading (or a zero one) the pack SOC is
used, whatever the CMS aggregate says — in particular its `0`. -/
theorem select_slave_uses_pack (bms pack cms : Option Rat) (x : Rat)
    (hb : bms = none ∨ bms = some 0) (hp : pack = some x) (hx : 0 < x) :
    select bms pack cms = some x := by
  subst hp
  have hb' : positive bms = none := by
    rcases hb with h | h <;> subst h <;> simp [positive]
  simp [select, hb', positive_of_pos hx]

/-- The CMS aggregate is the last resort. -/
theorem select_cms_fallback (bms pack cms : Option Rat) (x : Rat)
    (hb : positive bms = none) (hp : positive pack = none)
    (hc : cms = some x) (hx : 0 < x) : select bms pack cms = some x := by
  subst hc; simp [select, hb, hp, positive_of_pos hx]

/-- The selection never invents a value: it is one of the inputs. -/
theorem select_no_invention (bms pack cms : Option Rat) (x : Rat)
    (h : select bms pack cms = some x) :
    bms = some x ∨ pack = some x ∨ cms = some x := by
  unfold select at h
  split at h
  · rename_i y hy; cases h; exact Or.inl (positive_some hy).1
  · split at h
    · rename_i y hy; cases h; exact Or.inr (Or.inl (positive_some hy).1)
    · split at h
      · rename_i y hy; cases h; exact Or.inr (Or.inr (positive_some hy).1)
      · split at h
        · cases h
          rename_i hz
          rcases hz with hz | hz
          · exact Or.inl hz
          · exact Or.inr (Or.inl hz)
        · cases h

/-- A 0 % result is only ever reported when the unit's own BMS or pack said
so; never from a missing key and never from the CMS aggregate alone. -/
theorem select_zero_only_from_unit (bms pack cms : Option Rat)
    (h : select bms pack cms = some 0) : bms = some 0 ∨ pack = some 0 := by
  unfold select at h
  split at h
  · rename_i y hy; cases h; exact absurd (positive_some hy).2 (Rat.lt_irrefl)
  · split at h
    · rename_i y hy; cases h; exact absurd (positive_some hy).2 (Rat.lt_irrefl)
    · split at h
      · rename_i y hy; cases h; exact absurd (positive_some hy).2 (Rat.lt_irrefl)
      · split at h
        · assumption
        · cases h

/-- Nothing known means unknown, not 0 % (C4, fixed: `batt_soc` is `None`). -/
theorem select_unknown : select none none none = none := by decide

/-- A REST-only cascade slave (only `cmsBattSoc = 0`) has unknown SOC
(C4, fixed: `batt_soc` is `None`). -/
theorem select_rest_only_slave_unknown : select none none (some 0) = none := by decide

/-- The result stays in [0, 100] when every input does. -/
theorem select_range (bms pack cms : Option Rat) (x : Rat)
    (hb : ∀ y, bms = some y → 0 ≤ y ∧ y ≤ 100)
    (hp : ∀ y, pack = some y → 0 ≤ y ∧ y ≤ 100)
    (hc : ∀ y, cms = some y → 0 ≤ y ∧ y ≤ 100)
    (h : select bms pack cms = some x) : 0 ≤ x ∧ x ≤ 100 := by
  rcases select_no_invention bms pack cms x h with e | e | e
  · exact hb x e
  · exact hp x e
  · exact hc x e

/-- Where the selection knows a value, the former code agreed with it. The two
differed only when the answer is "unknown" (C4, now fixed). -/
theorem python_agrees_when_known (bms pack cms : Option Rat) (x : Rat)
    (hb : ∀ y, bms = some y → 0 ≤ y) (hp : ∀ y, pack = some y → 0 ≤ y)
    (hc : ∀ y, cms = some y → 0 ≤ y)
    (h : select bms pack cms = some x) : pythonSelect bms pack cms = x := by
  have nonpos_zero : ∀ (o : Option Rat), (∀ y, o = some y → 0 ≤ y) →
      positive o = none → o.getD 0 = 0 := by
    intro o ho hpos
    rcases positive_none hpos with e | ⟨y, e, hy⟩
    · subst e; rfl
    · subst e; have := ho y rfl
      simp only [Option.getD_some]
      exact Rat.le_antisymm (Rat.not_lt.mp hy) this
  unfold select at h
  unfold pythonSelect
  split at h
  · rename_i y hy; cases h
    obtain ⟨e, hpos⟩ := positive_some hy; subst e
    simp [Rat.ne_of_gt hpos]
  · rename_i hbn
    have hb0 := nonpos_zero bms hb hbn
    split at h
    · rename_i y hy; cases h
      obtain ⟨e, hpos⟩ := positive_some hy; subst e
      simp [hb0, Rat.ne_of_gt hpos]
    · rename_i hpn
      have hp0 := nonpos_zero pack hp hpn
      split at h
      · rename_i y hy; cases h
        obtain ⟨e, _⟩ := positive_some hy; subst e
        simp [hb0, hp0]
      · rename_i hcn
        split at h
        · cases h
          have hc0 := nonpos_zero cms hc hcn
          simp [hb0, hp0, hc0]
        · cases h

/-! ## Bounded checks over a small grid of readings -/

def grid : List (Option Rat) := [none, some 0, some 1, some 50, some 100]

def triples : List (Option Rat × Option Rat × Option Rat) :=
  grid.flatMap fun b => grid.flatMap fun p => grid.map fun c => (b, p, c)

-- Every known answer agrees with the Python value.
#guard triples.all fun (b, p, c) =>
  match select b p c with
  | some x => pythonSelect b p c == x
  | none => true
-- The grid reaches the "unknown" case, where Python reports 0.
#guard triples.any fun (b, p, c) => select b p c == none && pythonSelect b p c == 0

end EcoflowModel.Soc
