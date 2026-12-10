import EcoflowModel.Json

/-!
# MQTT envelope normalisation to the REST key layout (review §4.3)

Model of `normalize_quota_payload` (`python/src/ecoflow/transport/payload.py:36-57`
after the fix in PR #34):

```python
if not isinstance(payload, dict):
    return {}
inner = payload.get("params", payload.get("param"))
if not isinstance(inner, dict):
    return payload
prefix = ""
type_code = payload.get("typeCode")
if isinstance(type_code, str):
    prefix = TYPE_CODE_PREFIX.get(type_code, type_code) + "."
elif "cmdFunc" in payload and "cmdId" in payload:
    prefix = f"{payload['cmdFunc']}_{payload['cmdId']}."
return {f"{prefix}{k}": v for k, v in inner.items()}
```

Desired behaviour proved here:
* total on every JSON value; a value that is not an object carries no
  readings and normalises to `{}` (review C2: the code before PR #34 raised
  `AttributeError` on `null`, numbers, lists and strings);
* payloads without a `params`/`param` object pass through unchanged (STREAM
  and Smart Meter pushes are flat);
* an envelope is unwrapped: every inner key gets the prefix, every inner
  value is kept, and the envelope metadata (`id`, `version`, `timestamp`,
  `cmdFunc`, ...) is dropped;
* `params` takes precedence over `param`, `typeCode` over `cmdFunc`/`cmdId`.

Assumptions: object keys are unique (see `Json.lean`). `cmdFunc`/`cmdId` are
rendered as Python's `str()` renders them for integers and strings; other
value kinds are not modelled precisely (`renderScalar`).
-/

namespace EcoflowModel.Normalize

open EcoflowModel

/-- `TYPE_CODE_PREFIX` (`payload.py:23-33`). -/
def typeCodePrefix : List (String × String) :=
  [("pdStatus", "pd"), ("mpptStatus", "mppt"), ("invStatus", "inv"),
   ("emsStatus", "bms_emsStatus"), ("bmsStatus", "bms_bmsStatus"),
   ("bmsInfo", "bms_bmsInfo"), ("bmsSlaveStatus", "bms_slave"),
   ("bmsSlaveStatus_1", "bms_slave_bmsSlaveStatus_1"),
   ("bmsSlaveStatus_2", "bms_slave_bmsSlaveStatus_2")]

/-- `TYPE_CODE_PREFIX.get(t, t)` -/
def tcPrefix (t : String) : String := (typeCodePrefix.lookup t).getD t

/-- Python `str(v)` for the envelope ids (exact for integers and strings). -/
def renderScalar : Json → String
  | .num n => toString n
  | .str s => s
  | .bool b => if b then "True" else "False"
  | .null => "None"
  | _ => "?"

/-- `payload.get("params", payload.get("param"))` -/
def envelopeInner (kvs : List (String × Json)) : Option Json :=
  match kvs.lookup "params" with
  | some v => some v
  | none => kvs.lookup "param"

/-- The REST key prefix of an envelope (`payload.py:50-55`). -/
def prefixOf (kvs : List (String × Json)) : String :=
  match kvs.lookup "typeCode" with
  | some (.str t) => tcPrefix t ++ "."
  | _ =>
    match kvs.lookup "cmdFunc", kvs.lookup "cmdId" with
    | some f, some i => renderScalar f ++ "_" ++ renderScalar i ++ "."
    | _, _ => ""

def prefixKeys (p : String) (m : List (String × Json)) : List (String × Json) :=
  m.map fun kv => (p ++ kv.1, kv.2)

/-- Desired `normalize_quota_payload`. -/
def normalize : Json → Json
  | .obj kvs =>
    match envelopeInner kvs with
    | some (.obj m) => .obj (prefixKeys (prefixOf kvs) m)
    | _ => .obj kvs
  | _ => .obj []

/-! ## Theorems -/

/-- Total: a JSON value that is not an object normalises to `{}`. -/
theorem normalize_non_object (j : Json) (h : ∀ kvs, j ≠ .obj kvs) :
    normalize j = .obj [] := by
  cases j with
  | obj kvs => exact absurd rfl (h kvs)
  | _ => rfl

/-- The result is always an object, whatever JSON arrived. -/
theorem normalize_is_object (j : Json) : ∃ kvs, normalize j = .obj kvs := by
  cases j with
  | obj kvs =>
    simp only [normalize]
    split
    · exact ⟨_, rfl⟩
    · exact ⟨_, rfl⟩
  | _ => exact ⟨[], rfl⟩

/-- Flat payloads (no `params`/`param` object) pass through unchanged. -/
theorem normalize_flat_id (kvs : List (String × Json))
    (h : ∀ m, envelopeInner kvs ≠ some (.obj m)) :
    normalize (.obj kvs) = .obj kvs := by
  cases he : envelopeInner kvs with
  | none => simp [normalize, he]
  | some v =>
    cases v with
    | obj m => exact absurd he (h m)
    | _ => simp [normalize, he]

/-- An envelope is replaced by its prefixed inner object. -/
theorem normalize_unwraps (kvs m : List (String × Json))
    (h : envelopeInner kvs = some (.obj m)) :
    normalize (.obj kvs) = .obj (prefixKeys (prefixOf kvs) m) := by
  simp [normalize, h]

/-- `params` wins over `param` when both are present. -/
theorem params_over_param (kvs : List (String × Json)) (v : Json)
    (h : kvs.lookup "params" = some v) : envelopeInner kvs = some v := by
  simp [envelopeInner, h]

/-- The output keys are exactly the inner keys with the prefix: envelope
metadata is dropped and nothing is added. -/
theorem prefixKeys_keys (p : String) (m : List (String × Json)) :
    (prefixKeys p m).map Prod.fst = (m.map Prod.fst).map (p ++ ·) := by
  simp [prefixKeys, List.map_map, Function.comp_def]

/-- No reading is lost or changed: the value at `prefix ++ k` is the inner value at `k`. -/
theorem prefixKeys_lookup (p k : String) (m : List (String × Json)) :
    (prefixKeys p m).lookup (p ++ k) = m.lookup k := by
  induction m with
  | nil => rfl
  | cons kv m ih =>
    obtain ⟨k', v⟩ := kv
    simp only [prefixKeys, List.map_cons, List.lookup_cons] at ih ⊢
    by_cases hk : k = k'
    · subst hk; simp
    · have h1 : (p ++ k == p ++ k') = false := by
        simp only [beq_eq_false_iff_ne, ne_eq, String.append_right_inj]; exact hk
      have h2 : (k == k') = false := by simp [hk]
      rw [h1, h2]; exact ih

/-- Prefixing keeps one output key per inner key. -/
theorem prefixKeys_length (p : String) (m : List (String × Json)) :
    (prefixKeys p m).length = m.length := by
  simp [prefixKeys]

/-- Plug / PowerStream layout: `{cmdFunc f, cmdId i, params m}` becomes
`{"f_i.k": v}` — the REST `2_1.*` keys for `f = 2, i = 1`. -/
theorem normalize_plug_layout (kvs m : List (String × Json)) (f i : Int)
    (ht : ∀ t, kvs.lookup "typeCode" ≠ some (.str t))
    (hf : kvs.lookup "cmdFunc" = some (.num f)) (hi : kvs.lookup "cmdId" = some (.num i))
    (h : envelopeInner kvs = some (.obj m)) :
    normalize (.obj kvs) = .obj (prefixKeys (toString f ++ "_" ++ toString i ++ ".") m) := by
  rw [normalize_unwraps kvs m h]
  have : prefixOf kvs = toString f ++ "_" ++ toString i ++ "." := by
    unfold prefixOf
    split
    · rename_i t htc; exact absurd htc (ht t)
    · simp [hf, hi, renderScalar]
  rw [this]

/-- DELTA 2 / RIVER 2 layout: a string `typeCode` takes precedence over
`cmdFunc`/`cmdId` and maps through `TYPE_CODE_PREFIX`. -/
theorem normalize_typecode_layout (kvs m : List (String × Json)) (t : String)
    (ht : kvs.lookup "typeCode" = some (.str t))
    (h : envelopeInner kvs = some (.obj m)) :
    normalize (.obj kvs) = .obj (prefixKeys (tcPrefix t ++ ".") m) := by
  rw [normalize_unwraps kvs m h]
  simp [prefixOf, ht]

/-- Idempotence, under the precondition that the unwrapped keys do not form
a new envelope (`params`/`param`). Without it idempotence fails: see the
`#guard` below for `{"params": {"params": {...}}}`. -/
theorem normalize_idem (kvs m : List (String × Json))
    (h : envelopeInner kvs = some (.obj m))
    (hk : (prefixKeys (prefixOf kvs) m).lookup "params" = none ∧
          (prefixKeys (prefixOf kvs) m).lookup "param" = none) :
    normalize (normalize (.obj kvs)) = normalize (.obj kvs) := by
  rw [normalize_unwraps kvs m h]
  apply normalize_flat_id
  intro m' hm'
  simp [envelopeInner, hk.1, hk.2] at hm'

/-! ## Bounded checks -/

def plugPush : Json :=
  .obj [("id", .num 7), ("version", .str "1.0"), ("cmdFunc", .num 2), ("cmdId", .num 1),
        ("param", .obj [("watts", .num 1030), ("volt", .num 230)])]

#guard (normalize plugPush).render == "{\"2_1.watts\": 1030, \"2_1.volt\": 230}"
#guard (normalize (.obj [("typeCode", .str "pdStatus"), ("params", .obj [("soc", .num 47)])])).render
  == "{\"pd.soc\": 47}"
#guard (normalize .null).render == "{}"
#guard (normalize (.arr [.num 1])).render == "{}"
-- Idempotence needs its precondition: a nested envelope unwraps twice.
#guard
  let p := Json.obj [("params", .obj [("params", .obj [("x", .num 1)])])]
  (normalize (normalize p)).render != (normalize p).render

end EcoflowModel.Normalize
