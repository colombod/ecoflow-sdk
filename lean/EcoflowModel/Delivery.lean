/-!
# Message delivery under wall-clock steps (review C3)

Model of `BaseDevice._handle_message` (`python/src/ecoflow/devices/base.py:135-146`).

Before PR #34 the method dropped a message when the previous local receipt
time was later than now, and did not move `_last_updated` back when it did.
After an NTP step back of Δ, every message was dropped for Δ. PR #34 delivers
every message; MQTT already delivers in order on one session.

Receipt times are the values `datetime.now()` returned, as naturals; they need
not be monotone (the wall clock can be stepped).
-/

namespace EcoflowModel.Delivery

/-- Current behaviour: every message reaches `_on_message`, in arrival order. -/
def deliver {M : Type} (msgs : List (Nat × M)) : List M := msgs.map Prod.snd

/-- The guard removed by PR #34: drop when `last > now`, keeping `last`. -/
def deliverGuarded {M : Type} : Option Nat → List (Nat × M) → List M
  | _, [] => []
  | none, (now, m) :: rest => m :: deliverGuarded (some now) rest
  | some last, (now, m) :: rest =>
    if last > now then deliverGuarded (some last) rest
    else m :: deliverGuarded (some now) rest

/-- Every delivered message reaches `_on_message`, in order, whatever the clock does. -/
theorem deliver_all {M : Type} (msgs : List (Nat × M)) :
    (deliver msgs).length = msgs.length ∧ deliver msgs = msgs.map Prod.snd :=
  ⟨by simp [deliver], rfl⟩

/-- The old guard was harmless on a monotone clock: it delivered everything. -/
theorem guarded_monotone {M : Type} (msgs : List (Nat × M)) (last : Nat)
    (hmono : (last :: msgs.map Prod.fst).Pairwise (· ≤ ·)) :
    deliverGuarded (some last) msgs = deliver msgs := by
  induction msgs generalizing last with
  | nil => rfl
  | cons x rest ih =>
    obtain ⟨now, m⟩ := x
    simp only [List.map_cons, List.pairwise_cons, List.mem_cons, forall_eq_or_imp] at hmono
    have hle : last ≤ now := hmono.1.1
    have : ¬ (last > now) := Nat.not_lt.mpr hle
    simp only [deliverGuarded, deliver, List.map_cons, this, ↓reduceIte]
    congr 1
    exact ih now (List.pairwise_cons.mpr hmono.2)

/-- ...but a clock step back dropped every message until the clock caught up. -/
theorem guarded_drops_on_step_back :
    deliverGuarded none [(100, 1), (40, 2), (60, 3), (101, 4)] = [1, 4] := by
  decide

end EcoflowModel.Delivery
