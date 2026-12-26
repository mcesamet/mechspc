import Physics
open Physics

def fraction (x : Rat) : String := s!"{x.num}/{x.den}"

def row (mhz km kms n d roll t bw rate p pct aux minutes dt : Rat) : String :=
  let f := mhz * 1000000
  let power := bus p (pct / 100) aux
  let values := [mhz, km, kms, n, d, roll, t, bw, rate, p, pct, aux, minutes, dt,
    wave f, sample f n, period f, photon f, delay (km*1000)*1000, shift f (kms*1000),
    boundary f d, occupied rate roll, noise t (bw*1000), power, chargeEnergy power minutes,
    mass 1250 (27/10), drift 20 dt 23, focus 2 n,
    wasteHeat p (pct/100) aux, dispersion 2 (n+1/64) (n-1/64)]
  String.intercalate "," (values.map fraction)

def main : IO Unit := do
  IO.println (row 2200 1200 3 1 1 0 290 500 250 2 40 1 8 40)
  IO.println (row 1 (1/1000) (-100) (3/2) (1/1000) 1 (1/10) (1/1000)
    (1/1000) (1/1000000) 100 0 0 (-40))
  IO.println (row 100000 1000000000 100 100 1000 (1/2) 1000000 10000000
    10000000 100000 (1/100) 100000 1440 0)
  IO.println (row (875/2) 450 0 (7/4) (13/10) (7/20) 125 135 100 3 65 (1/4) (5/2) 15)
