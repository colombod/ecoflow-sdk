/-!
# The telemetry merge: `TelemetryState.updated` (review §4.4)

Model of `TelemetryState.updated` (`python/src/ecoflow/telemetry.py:50-92`), used
by STREAM, Smart Meter and Smart Plug devices to accumulate partial pushes.

Python merges nested dicts recursively: an incoming dict is merged into a dict
already present; any other incoming value (scalar, list, `None`) replaces what
was there, and replacing a subtree (or a scalar by a dict) forgets the old
receipt times beneath it.

The model represents a tree by its leaves: a list of `(path, value)` pairs,
where a path is the list of keys from the root. `get t q` is the leaf at `q`.
Merging puts every incoming leaf in, and keeps an old leaf exactly when the
incoming payload neither has a leaf at the same path nor *touches* it, that
is, has a leaf at a proper prefix (a scalar replacing the subtree) or at a
proper extension (a dict replacing the scalar).

Assumptions:
* Payload trees contain no empty dicts (`{}`): an empty dict has no leaf. The
  property tests generate trees without them. (Python keeps an empty dict as
  a value; the leaf model does not see it.)
* Paths are key lists. Python also keys its receipt times by key tuples, so a
  flat key `"a.b"` and the nested path `a → b` are different paths. Only the
  public `field_received_at` view joins paths with dots. The generated property
  trees use keys without dots; `test_dotted_flat_key_keeps_receipt_time`
  checks a flat dotted key.
* Timestamps are opaque values (`τ`); `updated s d t` stamps every incoming
  leaf with `t`, as Python does with `received_at`.
-/

namespace EcoflowModel.Merge

abbrev Path := List String

/-- `r` is a proper prefix of `q`. -/
def ppre (r q : Path) : Bool := r.isPrefixOf q && r != q

/-- The payload `d` has a leaf at a proper prefix or a proper extension of `q`. -/
def touches {α : Type} (d : List (Path × α)) (q : Path) : Bool :=
  d.any fun x => ppre x.1 q || ppre q x.1

def get {α : Type} (t : List (Path × α)) (q : Path) : Option α := t.lookup q

/-- Right-biased deep merge on leaf lists. -/
def merge {α : Type} (s d : List (Path × α)) : List (Path × α) :=
  d ++ s.filter fun x => (d.lookup x.1).isNone && !touches d x.1

/-- Attach a receipt time to every leaf of a payload. -/
def stamp {α τ : Type} (t : τ) (d : List (Path × α)) : List (Path × (α × τ)) :=
  d.map fun x => (x.1, (x.2, t))

/-- `TelemetryState.updated(d, received_at=t)` on a state with receipt times. -/
def updated {α τ : Type} (s : List (Path × (α × τ))) (d : List (Path × α)) (t : τ) :
    List (Path × (α × τ)) :=
  merge s (stamp t d)

/-- Two payloads are shape-compatible when no leaf of one sits on a proper
prefix of a leaf of the other: neither replaces a subtree of the other by a
scalar or a scalar by a dict. -/
def Compatible {α β : Type} (a : List (Path × α)) (b : List (Path × β)) : Prop :=
  ∀ x ∈ a, ∀ y ∈ b, ppre x.1 y.1 = false ∧ ppre y.1 x.1 = false

/-! ## Lemmas -/

theorem lookup_filter_key {α : Type} (p : Path → Bool) (s : List (Path × α)) (q : Path) :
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

/-- The defining equation of the merge, leaf by leaf. -/
theorem get_merge {α : Type} (s d : List (Path × α)) (q : Path) :
    get (merge s d) q =
      match get d q with
      | some v => some v
      | none => if touches d q then none else get s q := by
  unfold get merge
  rw [List.lookup_append]
  have := lookup_filter_key (fun k => (d.lookup k).isNone && !touches d k) s q
  rw [this]
  cases h : d.lookup q with
  | some v => rfl
  | none => by_cases ht : touches d q <;> simp [ht]

theorem mem_of_lookup {α : Type} {l : List (Path × α)} {q : Path} {v : α}
    (h : l.lookup q = some v) : (q, v) ∈ l := by
  induction l with
  | nil => simp at h
  | cons x l ih =>
    obtain ⟨k, w⟩ := x
    by_cases hk : q = k
    · subst hk; simp at h; subst h; simp
    · have hne : (q == k) = false := by simp [hk]
      simp only [List.lookup_cons, hne] at h
      exact List.mem_cons_of_mem _ (ih h)

theorem touches_iff {α : Type} (d : List (Path × α)) (q : Path) :
    touches d q = true ↔ ∃ x ∈ d, (ppre x.1 q || ppre q x.1) = true := by
  simp [touches, List.any_eq_true]

theorem touches_merge_of_right {α : Type} (a b : List (Path × α)) (q : Path)
    (h : touches b q = true) : touches (merge a b) q = true := by
  simp only [touches, merge, List.any_append] at h ⊢
  simp [h]

/-! ## Theorems -/

/-- Last writer wins: every incoming leaf is in the result. -/
theorem merge_right_bias {α : Type} (s d : List (Path × α)) (q : Path) (v : α)
    (h : get d q = some v) : get (merge s d) q = some v := by
  rw [get_merge, h]

/-- Untouched leaves are preserved. -/
theorem merge_untouched {α : Type} (s d : List (Path × α)) (q : Path)
    (h1 : get d q = none) (h2 : touches d q = false) : get (merge s d) q = get s q := by
  rw [get_merge, h1]; simp [h2]

/-- A leaf under a replaced subtree (or a scalar replaced by a dict) is gone. -/
theorem merge_forgets_replaced {α : Type} (s d : List (Path × α)) (q : Path)
    (h1 : get d q = none) (h2 : touches d q = true) : get (merge s d) q = none := by
  rw [get_merge, h1]; simp [h2]

/-- Merging the same payload twice is the same as once. -/
theorem merge_idem {α : Type} (s d : List (Path × α)) (q : Path) :
    get (merge (merge s d) d) q = get (merge s d) q := by
  rw [get_merge (merge s d) d q]
  cases h : get d q with
  | some v => exact (merge_right_bias s d q v h).symm
  | none =>
    by_cases ht : touches d q
    · simp [ht, merge_forgets_replaced s d q h ht]
    · simp [ht]

/-- Successive merges are associative when the two payloads are
shape-compatible. (They are not in general: see `merge_not_assoc`.) -/
theorem merge_assoc {α : Type} (s a b : List (Path × α)) (q : Path) (hc : Compatible a b) :
    get (merge (merge s a) b) q = get (merge s (merge a b)) q := by
  rw [get_merge (merge s a) b q, get_merge s (merge a b) q, get_merge a b q]
  cases hb : get b q with
  | some v => rfl
  | none =>
    by_cases tb : touches b q
    · simp [tb, touches_merge_of_right a b q tb]
    · simp only [tb, Bool.false_eq_true, ↓reduceIte]
      rw [get_merge s a q]
      cases ha : get a q with
      | some v => rfl
      | none =>
        -- the merged payload touches `q` exactly when `a` does
        have key : touches (merge a b) q = touches a q := by
          apply Bool.eq_iff_iff.mpr
          constructor
          · intro h
            obtain ⟨x, hx, hrel⟩ := (touches_iff _ _).mp h
            simp only [merge, List.mem_append, List.mem_filter] at hx
            rcases hx with hx | ⟨hx, _⟩
            · exact absurd ((touches_iff b q).mpr ⟨x, hx, hrel⟩) (by simp [tb])
            · exact (touches_iff a q).mpr ⟨x, hx, hrel⟩
          · intro h
            obtain ⟨x, hx, hrel⟩ := (touches_iff _ _).mp h
            apply (touches_iff _ _).mpr
            refine ⟨x, ?_, hrel⟩
            simp only [merge, List.mem_append, List.mem_filter]
            refine Or.inr ⟨hx, ?_⟩
            have hnt : touches b x.1 = false := by
              cases htb : touches b x.1 with
              | false => rfl
              | true =>
                obtain ⟨y, hy, hr⟩ := (touches_iff b x.1).mp htb
                have := hc x hx y hy
                simp [this.1, this.2] at hr
            have hnl : (b.lookup x.1).isNone = true := by
              cases hl : b.lookup x.1 with
              | none => rfl
              | some w =>
                have hm := mem_of_lookup hl
                exact absurd ((touches_iff b q).mpr ⟨(x.1, w), hm, hrel⟩) (by simp [tb])
            simp [hnt, hnl]
        simp [key]

/-- Disjoint, shape-compatible chunks commute: chunk order does not matter. -/
theorem merge_disjoint_comm {α : Type} (s a b : List (Path × α)) (q : Path)
    (hc : Compatible a b) (hd : ∀ x ∈ a, ∀ y ∈ b, x.1 ≠ y.1) :
    get (merge (merge s a) b) q = get (merge (merge s b) a) q := by
  -- a leaf of one payload is neither in nor touched by the other
  have na : ∀ v, get b q = some v → get a q = none ∧ touches a q = false := by
    intro v hv
    have hmb := mem_of_lookup hv
    constructor
    · cases hl : get a q with
      | none => rfl
      | some w => exact absurd rfl (hd (q, w) (mem_of_lookup hl) (q, v) hmb)
    · cases ht : touches a q with
      | false => rfl
      | true =>
        obtain ⟨x, hx, hr⟩ := (touches_iff a q).mp ht
        have := hc x hx (q, v) hmb
        simp [this.1, this.2] at hr
  have nb : ∀ v, get a q = some v → get b q = none ∧ touches b q = false := by
    intro v hv
    have hma := mem_of_lookup hv
    constructor
    · cases hl : get b q with
      | none => rfl
      | some w => exact absurd rfl (hd (q, v) hma (q, w) (mem_of_lookup hl))
    · cases ht : touches b q with
      | false => rfl
      | true =>
        obtain ⟨y, hy, hr⟩ := (touches_iff b q).mp ht
        have := hc (q, v) hma y hy
        simp [this.1, this.2] at hr
  rw [get_merge (merge s a) b q, get_merge (merge s b) a q]
  cases hb : get b q with
  | some v =>
    obtain ⟨h1, h2⟩ := na v hb
    simp [h1, h2, merge_right_bias s b q v hb]
  | none =>
    cases ha : get a q with
    | some v =>
      obtain ⟨h1, h2⟩ := nb v ha
      simp [h2, merge_right_bias s a q v ha]
    | none =>
      rw [get_merge s a q, get_merge s b q, ha, hb]
      by_cases ta : touches a q <;> by_cases tb : touches b q <;> simp [ta, tb]

/-- Associativity fails without compatibility: `{x:{y:1}}` merged with
`{x:5}` then `{x:{z:2}}` loses `x.y`, but merging the two payloads first keeps it. -/
theorem merge_not_assoc :
    get (merge (merge [(["x","y"], 1)] [(["x"], 5)]) [(["x","z"], 2)]) ["x","y"] ≠
    get (merge [(["x","y"], 1)] (merge [(["x"], 5)] [(["x","z"], (2 : Nat))])) ["x","y"] := by
  decide

/-! ### Receipt times -/

theorem lookup_stamp {α τ : Type} (t : τ) (d : List (Path × α)) (q : Path) :
    (stamp t d).lookup q = (d.lookup q).map (·, t) := by
  induction d with
  | nil => rfl
  | cons x d ih =>
    obtain ⟨k, v⟩ := x
    by_cases hk : q = k
    · subst hk; simp [stamp]
    · have hne : (q == k) = false := by simp [hk]
      simp only [stamp, List.map_cons, List.lookup_cons, hne] at ih ⊢
      exact ih

theorem touches_stamp {α τ : Type} (t : τ) (d : List (Path × α)) (q : Path) :
    touches (stamp t d) q = touches d q := by
  simp [touches, stamp, List.any_map, Function.comp_def]

/-- Every incoming leaf gets the incoming value and the new receipt time. -/
theorem updated_right_bias {α τ : Type} (s : List (Path × (α × τ))) (d : List (Path × α))
    (t : τ) (q : Path) (v : α) (h : get d q = some v) :
    get (updated s d t) q = some (v, t) := by
  apply merge_right_bias
  simp [get, lookup_stamp, show d.lookup q = some v from h]

/-- An untouched leaf keeps its value *and* its receipt time. -/
theorem updated_untouched {α τ : Type} (s : List (Path × (α × τ))) (d : List (Path × α))
    (t : τ) (q : Path) (h1 : get d q = none) (h2 : touches d q = false) :
    get (updated s d t) q = get s q := by
  apply merge_untouched
  · simp [get, lookup_stamp, show d.lookup q = none from h1]
  · rw [touches_stamp]; exact h2

/-- No stale receipt time survives under a replaced subtree. -/
theorem updated_forgets_replaced {α τ : Type} (s : List (Path × (α × τ))) (d : List (Path × α))
    (t : τ) (q : Path) (h1 : get d q = none) (h2 : touches d q = true) :
    get (updated s d t) q = none := by
  apply merge_forgets_replaced
  · simp [get, lookup_stamp, show d.lookup q = none from h1]
  · rw [touches_stamp]; exact h2

/-- Re-applying a payload changes no value (only receipt times move to `t₂`). -/
theorem updated_idem_values {α τ : Type} (s : List (Path × (α × τ))) (d : List (Path × α))
    (t₁ t₂ : τ) (q : Path) :
    (get (updated (updated s d t₁) d t₂) q).map Prod.fst =
      (get (updated s d t₁) q).map Prod.fst := by
  unfold updated
  rw [get_merge (merge s (stamp t₁ d)) (stamp t₂ d) q, get_merge s (stamp t₁ d) q]
  simp only [get, lookup_stamp, touches_stamp]
  cases h : d.lookup q with
  | some v => rfl
  | none => by_cases ht : touches d q <;> simp [ht]

theorem stamp_merge {α τ : Type} (t : τ) (a b : List (Path × α)) :
    stamp t (merge a b) = merge (stamp t a) (stamp t b) := by
  unfold merge
  simp only [stamp, List.map_append, List.filter_map]
  congr 2
  apply List.filter_congr
  intro x _
  have := lookup_stamp t b x.1
  have h2 := touches_stamp t b x.1
  simp only [stamp] at this h2
  simp [this, h2]

theorem compatible_stamp {α τ : Type} (t : τ) (a b : List (Path × α)) (hc : Compatible a b) :
    Compatible (stamp t a) (stamp t b) := by
  intro x hx y hy
  simp only [stamp, List.mem_map] at hx hy
  obtain ⟨x', hx', rfl⟩ := hx
  obtain ⟨y', hy', rfl⟩ := hy
  exact hc x' hx' y' hy'

/-- Applying two compatible pushes one after the other equals applying their
merge once (at the same receipt time). -/
theorem updated_assoc {α τ : Type} (s : List (Path × (α × τ))) (a b : List (Path × α))
    (t : τ) (q : Path) (hc : Compatible a b) :
    get (updated (updated s a t) b t) q = get (updated s (merge a b) t) q := by
  unfold updated
  rw [stamp_merge]
  exact merge_assoc s (stamp t a) (stamp t b) q (compatible_stamp t a b hc)

/-! ## Bounded checks -/

#guard get (merge [(["a"], 1), (["b","c"], 2)] [(["b"], (3 : Nat))]) ["b","c"] == none
#guard get (merge [(["a"], 1), (["b","c"], 2)] [(["b","d"], (3 : Nat))]) ["b","c"] == some 2
#guard get (merge [(["a"], 1)] [(["a","x"], (3 : Nat))]) ["a"] == none

end EcoflowModel.Merge
