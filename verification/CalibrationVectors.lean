import Physics
open Physics

def row (x delta a stated k corr : Rat) : String :=
  let values := [x, delta, a, stated, k, corr, correctedTemperature x delta,
    calibrationVariance a (stated / k) corr]
  String.intercalate "," (values.map fun v => s!"{v.num}/{v.den}")

def main : IO Unit := do
  IO.println (row 300 (-1/4) (3/10) (4/5) 2 0)
  IO.println (row 280 (1/2) (3/10) (2/5) 1 (1/2))
  IO.println (row 270 (-1/2) (3/10) (2/5) 1 (-1/2))
  IO.println (row 273 (1/8) (1/5) (3/5) 3 (-99/100))
  IO.println (row 320 0 (1/5) (1/10) 1 0)
