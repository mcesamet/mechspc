import Std

/- Absolute timestamps stay integral. Products are unbounded integers in Lean,
   with one billion subunits of one microsecond per microsecond. -/
namespace Timing

structure Interval where
  lo : Int
  hi : Int
  deriving Repr, DecidableEq

def center (base correction : Int) := base + correction / 1000000000

-- Fold the directed rounding remainder into the upper error budget.
def radius (error correction residual : Int) :=
  error + (residual + correction % 1000000000 + 999999999) / 1000000000

def corrected (base error correction residual : Int) : Interval :=
  let t := center base correction
  let r := radius error correction residual
  ⟨t - r, t + r⟩

def merge (a b : Interval) : Interval := ⟨min a.lo b.lo, max a.hi b.hi⟩
def width (a : Interval) := a.hi - a.lo

theorem noCorrection (base error : Int) :
    corrected base error 0 0 = ⟨base - error, base + error⟩ := by
  simp [corrected, center, radius]

theorem nonnegativeRadius (error correction residual : Int)
    (he : 0 ≤ error) (hr : 0 ≤ residual) :
    0 ≤ radius error correction residual := by
  unfold radius
  omega

-- Every true instant inside the supplied scaled error limits is enclosed
-- after rounding, including when the signed rate correction is negative.
theorem encloses (base error correction residual actual : Int)
    (lower : (base - error) * 1000000000 + correction - residual ≤ actual)
    (upper : actual ≤ (base + error) * 1000000000 + correction + residual) :
    let b := corrected base error correction residual
    b.lo * 1000000000 ≤ actual ∧ actual ≤ b.hi * 1000000000 := by
  simp only [corrected, center, radius]
  omega

theorem containsBoth (a b : Interval) :
    (merge a b).lo ≤ a.lo ∧ (merge a b).lo ≤ b.lo ∧
    a.hi ≤ (merge a b).hi ∧ b.hi ≤ (merge a b).hi := by
  simp only [merge]
  omega

theorem mergeMonotone (a b : Interval) :
    width a ≤ width (merge a b) ∧ width b ≤ width (merge a b) := by
  have h := containsBoth a b
  unfold width
  omega

def envelope (a : Interval) (xs : List Interval) := xs.foldl merge a

theorem containsEvery (a b : Interval) (xs : List Interval) (hb : b ∈ a :: xs) :
    (envelope a xs).lo ≤ b.lo ∧ b.hi ≤ (envelope a xs).hi := by
  induction xs generalizing a b with
  | nil => simp at hb; subst b; simp [envelope]
  | cons x xs ih =>
    change (envelope (merge a x) xs).lo ≤ _ ∧ _ ≤ (envelope (merge a x) xs).hi
    rcases List.mem_cons.mp hb with h | h
    · subst b
      have p := ih (merge a x) (merge a x) (by simp)
      have q := containsBoth a x
      omega
    · rcases List.mem_cons.mp h with h | h
      · subst b
        have p := ih (merge a x) (merge a x) (by simp)
        have q := containsBoth a x
        omega
      · exact ih (merge a x) b (by simp [h])

theorem toleranceBound (x y tolerance : Int) (box : Interval)
    (hx : box.lo ≤ x ∧ x ≤ box.hi) (hy : box.lo ≤ y ∧ y ≤ box.hi)
    (ok : width box ≤ tolerance) : -tolerance ≤ x - y ∧ x - y ≤ tolerance := by
  unfold width at ok
  omega

end Timing
