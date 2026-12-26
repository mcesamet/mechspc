import Physics
open Physics

-- Inputs are signed numerator / positive denominator pairs, never Lean code.
def parseValue (s : String) : Option Rat := do
  let [n, d] := s.splitOn "/" | none
  let den ← d.toNat?
  guard (den > 0)
  return (← n.toInt? : Int) / (den : Rat)

def audit (args : List String) : Option (List Rat) := do
  let outer :: inner :: len :: density :: delta :: alpha :: k :: cp :: extra ←
    args.mapM parseValue | none
  guard (outer > inner && inner ≥ 0 && len > 0 && density > 0 && k > 0 && cp > 0)
  let piApprox : Rat := 314159265358979323846 / 10^20
  let volume := piApprox * (outer^2 - inner^2) * len / 4
  let basic := [volume, mass volume density, drift len delta alpha, diffusivity k density cp]
  match extra with
  | [] => return basic
  | [blue, d, red] =>
    guard (blue > d && d > red && red > 1)
    return basic ++ [focus len blue, focus len d, focus len red, focus len blue - focus len red]
  | _ => none

def main (args : List String) : IO UInt32 := do
  match audit args with
  | none => return 2
  | some values =>
    for x in values do IO.println s!"{x.num}/{x.den}"
    return 0
