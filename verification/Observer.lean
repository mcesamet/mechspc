import Std

/- Read-only supervisor invariants over exact arithmetic. The model has no actuator. -/
namespace Observer

-- Every point in an accepted timestamp interval lies inside the same slot
-- and has age at most the configured limit.
theorem intervalAge (release center radius arrival age actual : Int)
    (slot : release ≤ center - radius)
    (past : center + radius ≤ arrival)
    (oldest : arrival - (center - radius) ≤ age)
    (low : center - radius ≤ actual) (high : actual ≤ center + radius) :
    release ≤ actual ∧ 0 ≤ arrival - actual ∧ arrival - actual ≤ age := by
  omega

theorem expiry (arrival deadline watchdog : Nat) :
    arrival < min deadline watchdog ↔ arrival < deadline ∧ arrival < watchdog := by
  omega

-- Observations can close an open run. A stop can never reopen it.
def latch (stopped fault : Bool) := stopped || fault

theorem terminalPrefix (events : List Bool) :
    events.foldl latch true = true := by
  induction events with
  | nil => rfl
  | cons h t ih =>
    simp [latch] at *
    exact ih

end Observer
