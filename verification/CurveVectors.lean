import Physics
open Physics

def row (x low high a b u ua ub r : Rat) : String :=
  let w := (x-low)/(high-low)
  let slope := 1+(b-a)/(high-low)
  let values := [x, low, high, a, b, u, ua, ub, r,
    curveTemperature x a b w, curveVariance u slope ua ub w r]
  String.intercalate "," (values.map fun v => s!"{v.num}/{v.den}")

def main : IO Unit := do
  IO.println (row 300 280 320 (-1/2) 0 (3/10) (2/5) (1/5) 0)
  IO.println (row 305 300 320 1 (-1) (1/10) (1/4) (1/2) (1/2))
  IO.println (row 315 300 320 0 2 (1/10) (1/2) (1/4) (-1/3))
  IO.println (row 280 270 300 (-1) (-1) (1/5) (2/5) (1/5) 0)
  IO.println (row 300 290 310 0 0 (1/100) (3/10) (3/10) (-99/100))
