import Physics
import Timing
open Physics

-- Inputs are signed numerator / positive denominator pairs, never Lean code.
def parseValue (s : String) : Option Rat := do
  let [n, d] := s.splitOn "/" | none
  let den ← d.toNat?
  guard (den > 0)
  return (← n.toInt? : Int) / (den : Rat)

-- Convert the scenario's display units here, independently of the Rust solver.
def radioAudit (args : List String) : Option (List Rat) := do
  let [mhz, km, speed, n, aperture, rate, roll, temp, bw, p, pct, aux,
       minutes, volts, load, line] ← args.mapM parseValue | none
  guard (mhz > 0 && km > 0 && n ≥ 1 && aperture > 0 && rate > 0 && roll ≥ 0 &&
    temp > 0 && bw > 0 && p > 0 && pct > 0 && pct ≤ 100 && aux ≥ 0 &&
    minutes ≥ 0 && volts > 0 && load > 0 && line > 0)
  let f := mhz * 1000000
  let power := bus p (pct/100) aux
  return [wave f, sample f n, period f, photon f, delay (km*1000)*1000,
    shift f (speed*1000), boundary f aperture, occupied rate roll, noise temp (bw*1000),
    power, chargeEnergy power minutes, wasteHeat p (pct/100) aux,
    current power volts, payload rate minutes, max load line / min load line]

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

-- Fixed-width numeric groups. A legacy offset uses a zero anchor and rate.
def intervals : List Int → Option (List Timing.Interval)
  | [] => some []
  | t :: anchor :: utc :: rate :: err :: residual :: life :: rest => do
    let dt := t - anchor
    guard (0 ≤ anchor && 0 ≤ dt && dt ≤ life && 0 ≤ err && 0 ≤ residual)
    let box := Timing.corrected (utc + dt) err (dt * rate) (dt * residual)
    guard (0 ≤ box.lo && box.hi ≤ 9007199254740991)
    return box :: (← intervals rest)
  | _ => none

def timingAudit (args : List String) : Option (List Rat) := do
  let tolerance :: samples ← args.mapM String.toInt? | none
  let first :: rest ← intervals samples | none
  guard (0 ≤ tolerance && !rest.isEmpty && rest.length < 64)
  let span := Timing.width (Timing.envelope first rest)
  let endpoints := (first :: rest).flatMap fun box => [box.lo, box.hi]
  return (span :: (if span ≤ tolerance then 1 else 0) :: endpoints).map fun (x : Int) => (x : Rat)

def main (args : List String) : IO UInt32 := do
  let report := args.head? == some "--report"
  let result := match (if report then args.drop 1 else args) with
    | "timing" :: rest => timingAudit rest
    | "radio" :: rest => radioAudit rest
    | design => audit design
  match result with
  | none => return 2
  | some values =>
    if report then IO.println Lean.versionString
    for x in values do IO.println s!"{x.num}/{x.den}"
    return 0
