/-!
# A small JSON value type shared by the payload models

Objects are association lists in insertion order, as Python dicts are.
Assumption: object keys are unique (a JSON decoder keeps one value per key),
so `List.lookup` (first match) is the Python `dict.get`.
Numbers are integers; the models never inspect fractional values.
-/

namespace EcoflowModel

inductive Json where
  | null
  | bool (b : Bool)
  | num (n : Int)
  | str (s : String)
  | arr (xs : List Json)
  | obj (kvs : List (String × Json))
deriving Repr, Inhabited

namespace Json

/-- `isinstance(v, dict)` -/
def isObj : Json → Bool
  | .obj _ => true
  | _ => false

/-- Escape a string for a JSON string literal (enough for the generated vectors). -/
def escape (s : String) : String :=
  s.foldl (fun acc c =>
    if c = '"' then acc ++ "\\\""
    else if c = '\\' then acc ++ "\\\\"
    else if c = '\n' then acc ++ "\\n"
    else acc.push c) ""

/-- Serialise to JSON text. Used by `#guard` checks and the vector exporter. -/
partial def render : Json → String
  | .null => "null"
  | .bool b => if b then "true" else "false"
  | .num n => toString n
  | .str s => "\"" ++ escape s ++ "\""
  | .arr xs => "[" ++ ", ".intercalate (xs.map render) ++ "]"
  | .obj kvs => "{" ++ ", ".intercalate (kvs.map fun (k, v) => "\"" ++ escape k ++ "\": " ++ render v) ++ "}"

end Json

end EcoflowModel
