import Physics
open Physics

def fraction (x : Rat) : String := s!"{x.num}/{x.den}"

-- One measured interval from 20 to 60 °C. u and v locate the path endpoints.
def row (a b k₀ k₁ cp₀ cp₁ density u v : Rat) : String :=
  let left := blend cp₀ cp₁ u
  let right := blend cp₀ cp₁ v
  let k := blend k₀ k₁ v
  let width := 40 * (v-u)
  let values := [a, b, k₀, k₁, cp₀, cp₁, density, u, v, left, right, k, width,
    blend a b v, diffusivity k density right, trapezoid left right width]
  String.intercalate "," (values.map fraction)

def main : IO Unit := do
  IO.println (row 10 20 140 100 750 850 (27/10) 0 1)
  IO.println (row 10 20 140 100 750 850 (27/10) 1 0)
  IO.println (row (-8) 8 4 16 600 900 2 (1/4) (1/2))
  IO.println (row 12 (-6) 9 3 500 800 (9/2) (5/6) (1/3))
  IO.println (row 1 5 8 4 200 400 1 (1/2) (1/2))
