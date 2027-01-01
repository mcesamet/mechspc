import Std

/- Exact SI reference equations. Inputs with engineering prefixes are converted
   at the boundary in Vectors. Lean division is total, so cancellation and
   inverse laws below carry their physical domain assumptions explicitly. -/
namespace Physics

def light : Rat := 299792458
def planck : Rat := 662607015 / 10^42
def boltzmann : Rat := 1380649 / 10^29
def wave (f : Rat) := light / f
def sample (f n : Rat) := wave f / n
def period (f : Rat) := 1 / f
def photon (f : Rat) := planck * f
def delay (r : Rat) := r / light
def shift (f v : Rat) := -(f * v) / light
def boundary (f d : Rat) := 2 * d^2 / wave f
def occupied (rate roll : Rat) := rate * (1 + roll)
def noise (t b : Rat) := boltzmann * t * b
def bus (p eta aux : Rat) := p / eta + aux
def chargeEnergy (p minutes : Rat) := p * minutes / 60
def mass (volume density : Rat) := volume * density / 1000
def drift (len dt alpha : Rat) := len * dt * alpha / 1000
def focus (t n : Rat) := 1000 * t * (1 - 1/n)

theorem waveSpeed (f : Rat) (hf : 0 < f) : wave f * f = light := by
  unfold wave
  grind

theorem sampleSpeed (f n : Rat) (hf : 0 < f) (hn : 0 < n) :
    sample f n * n * f = light := by
  unfold sample wave
  grind

theorem photonPeriod (f : Rat) (hf : 0 < f) :
    photon f * period f = planck := by
  unfold photon period
  grind

theorem rangeRecovery (r : Rat) : delay r * light = r := by
  unfold delay light
  grind

theorem recession (f v : Rat) (hf : 0 < f) :
    shift f v * wave f = -v := by
  unfold shift wave light
  grind

theorem apertureScaling (f d : Rat) : boundary f (2*d) = 4 * boundary f d := by
  unfold boundary wave light
  grind

theorem idealBandwidth (rate : Rat) : occupied rate 0 = rate := by
  unfold occupied
  grind

theorem noiseScaling (t b : Rat) : noise t (2*b) = 2 * noise t b := by
  unfold noise
  grind

theorem paBalance (p eta aux : Rat) (he : 0 < eta) :
    (bus p eta aux - aux) * eta = p := by
  unfold bus
  grind

theorem splitContact (p a b : Rat) :
    chargeEnergy p (a+b) = chargeEnergy p a + chargeEnergy p b := by
  unfold chargeEnergy
  grind

theorem massUnits (v density : Rat) : mass v density * 1000 = v * density := by
  unfold mass
  grind

theorem cooling (len dt alpha : Rat) :
    drift len (-dt) alpha = -drift len dt alpha := by
  unfold drift
  grind

theorem focusLaw (t n : Rat) (hn : 0 < n) :
    focus t n * n = 1000 * t * (n - 1) := by
  unfold focus
  grind

-- Add a signed correction to a reported temperature. b is the standard
-- uncertainty of that correction after conversion from expanded units.
def correctedTemperature (x delta : Rat) := x + delta
def calibrationVariance (a b corr : Rat) := a*a + b*b + 2*corr*a*b

theorem undoCorrection (x delta : Rat) :
    correctedTemperature x delta - delta = x := by
  unfold correctedTemperature
  grind

theorem varianceStableForm (a b corr : Rat) :
    calibrationVariance a b corr = (a-b)^2 + 2*a*b*(1+corr) := by
  unfold calibrationVariance
  grind

end Physics

namespace Physics

-- Scale absorbs EIRP and the fixed geometric coefficient.
def flux (scale r : Rat) := scale / r^2

theorem inverseSquare (scale r : Rat) (_hr : r > 0) :
    4 * flux scale (2*r) = flux scale r := by
  unfold flux
  grind

theorem resistiveTransfer (load line : Rat) (hl : 0 < load) (hz : 0 < line) :
    1 - ((load-line)/(load+line))^2 = 4*load*line/(load+line)^2 := by
  grind

theorem annulus (outer inner len : Rat) :
    (outer-inner)*(outer+inner)*len/4 = (outer^2-inner^2)*len/4 := by
  grind

theorem energyPerBit (p t b rate : Rat) (_ht : 0 < t) (hb : 0 < b) (hr : 0 < rate) :
    p / noise t b * (b/rate) = p / (boltzmann*t*rate) := by
  unfold noise boltzmann
  grind

end Physics

namespace Physics

-- The other components jointly occupy an interval [lo, hi].
-- Conservation clips the component's valid range to [100-hi, 100-lo].
theorem compositionProjection (part rest a b lo hi : Rat)
    (total : part + rest = 100) :
    (a ≤ part ∧ part ≤ b ∧ lo ≤ rest ∧ rest ≤ hi) ↔
    (max a (100-hi) ≤ part ∧ part ≤ min b (100-lo)) := by
  grind

-- k in W/(m K), density in g/cm³, specific heat in J/(kg K).
def diffusivity (k density cp : Rat) := k / (1000 * density * cp)

theorem diffusivityUnits (k density cp : Rat) (hd : density > 0) (hc : cp > 0) :
    diffusivity k density cp * (1000 * density * cp) = k := by
  unfold diffusivity
  exact Rat.div_mul_cancel (Rat.ne_of_gt (Rat.mul_pos (Rat.mul_pos (by decide) hd) hc))

end Physics

namespace Physics

-- Linear interpolation of an instantaneous property on one measured interval.
def blend (a b t : Rat) := a + (b-a)*t
def trapezoid (a b width : Rat) := (a+b)*width/2

theorem splitLinearInterval (a b width t : Rat) :
    trapezoid a (blend a b t) (width*t) +
    trapezoid (blend a b t) b (width*(1-t)) = trapezoid a b width := by
  unfold trapezoid blend
  grind

theorem reverseInterval (a b width : Rat) :
    trapezoid b a (-width) = -trapezoid a b width := by
  unfold trapezoid
  grind

theorem sharedKnotWeight (a b c left right : Rat) :
    trapezoid a b left + trapezoid b c right =
    (left*a + (left+right)*b + right*c)/2 := by
  unfold trapezoid
  grind

end Physics

namespace Physics

def wasteHeat (p eta aux : Rat) := bus p eta aux - p
def dispersion (t blue red : Rat) := focus t blue - focus t red

-- RF, amplifier dissipation and auxiliary energy over a single contact.
theorem contactBalance (p eta aux minutes : Rat) (he : 0 < eta) :
    chargeEnergy (p + wasteHeat p eta aux) minutes =
    chargeEnergy p minutes + chargeEnergy (p * (1-eta) / eta) minutes +
    chargeEnergy aux minutes := by
  unfold chargeEnergy wasteHeat bus
  grind

theorem passiveBounds (load line : Rat) (hl : 0 < load) (hz : 0 < line) :
    0 ≤ 4*load*line/(load+line)^2 ∧ 4*load*line/(load+line)^2 ≤ 1 := by
  have h : 0 < load + line := by grind
  have q : 0 ≤ ((load-line)/(load+line))^2 := by
    rcases Rat.nonneg_total ((load-line)/(load+line)) with hp | hn
    · exact Rat.pow_nonneg hp
    · have hs := Rat.pow_nonneg (n := 2) hn
      grind
  have hm := Rat.mul_nonneg (Rat.le_of_lt hl) (Rat.le_of_lt hz)
  have hi := Rat.inv_pos.mpr h
  have hp := Rat.mul_nonneg hm (Rat.pow_nonneg (n := 2) (Rat.le_of_lt hi))
  have eq : 4*load*line/(load+line)^2 = 4*(load*line*((load+line)⁻¹)^2) := by grind
  have ht := resistiveTransfer load line hl hz
  grind

theorem longerDrift (a b dt alpha : Rat) (hab : a ≤ b)
    (ht : 0 ≤ dt) (hc : 0 ≤ alpha) :
    drift a dt alpha ≤ drift b dt alpha := by
  have hm := Rat.mul_le_mul_of_nonneg_right
    (Rat.mul_le_mul_of_nonneg_right hab ht) hc
  unfold drift
  grind

theorem minutesToSeconds (power minutes : Rat) :
    chargeEnergy power minutes * 3600 = power * (60 * minutes) := by
  unfold chargeEnergy
  grind

theorem focusDifference (t blue red : Rat) (hb : 0 < blue) (hr : 0 < red) :
    dispersion t blue red = 1000*t*(blue-red)/(blue*red) := by
  unfold dispersion focus
  grind

def current (power voltage : Rat) := power / voltage
def payload (kbps minutes : Rat) := kbps * 60 * minutes / 8000

theorem currentPower (power voltage : Rat) (hv : 0 < voltage) :
    current power voltage * voltage = power := by
  unfold current
  grind

theorem payloadBits (kbps minutes : Rat) :
    payload kbps minutes * 8000000 = kbps * 1000 * (60 * minutes) := by
  unfold payload
  grind

theorem splitPayload (kbps a b : Rat) :
    payload kbps (a+b) = payload kbps a + payload kbps b := by
  unfold payload
  grind

end Physics

namespace Physics

-- Fractions are computed from fixed knot abscissas by the caller.
def curveTemperature (x a b w : Rat) := x + (1-w)*a + w*b

theorem blendCorrected (x a b w : Rat) :
    curveTemperature x a b w = (1-w)*(x+a) + w*(x+b) := by
  unfold curveTemperature
  grind

def curveVariance (u slope a b w r : Rat) :=
  (slope*u)^2 + ((1-w)*a)^2 + (w*b)^2 + 2*r*(1-w)*w*a*b

theorem blendStable (u slope a b w r : Rat) :
    curveVariance u slope a b w r =
      (slope*u)^2 + ((1-w)*a - w*b)^2 + 2*(1+r)*(1-w)*w*a*b := by
  unfold curveVariance
  grind

end Physics
