//! Quantities at the numerical boundary. Constructors label already validated values.
//! Incompatible dimensions must fail at compile time.
//!
//! ```compile_fail
//! use mechspc_core::units::*;
//! Watts(2.).energy(Hertz(60.));
//! ```
//! ```compile_fail
//! use mechspc_core::units::*;
//! Millimeters(20.).expansion(Kelvin(293.), MicrostrainPerKelvin(23.));
//! ```
//! ```compile_fail
//! use mechspc_core::units::*;
//! Dbm(30.).gain(Dbm(2.));
//! ```
//! ```compile_fail
//! use mechspc_core::units::*;
//! Pascals::from_force(Newtons(1.), Meters(1.));
//! ```

//! ```compile_fail
//! use mechspc_core::units::*;
//! Watts(6.).current(Ohms(8.));
//! ```
//! ```compile_fail
//! use mechspc_core::units::*;
//! BitsPerSecond(1000.).payload(Hertz(2.));
//! ```

macro_rules! quantities {
    ($($name:ident),+) => {$(
        #[derive(Debug, Clone, Copy, PartialEq)]
        #[repr(transparent)]
        pub struct $name(pub f64);
    )+};
}

quantities!(
    Volts,
    Amperes,
    Ohms,
    BitsPerSecond,
    Megabytes,
    RefractiveIndex,
    Meters,
    Millimeters,
    Micrometers,
    CubicMillimeters,
    SquareMeters,
    Grams,
    GramsPerCubicCentimeter,
    MicrostrainPerKelvin,
    Kelvin,
    DeltaKelvin,
    Hertz,
    Seconds,
    Watts,
    WattHours,
    Decibels,
    Dbm,
    Newtons,
    Pascals,
    Conductivity,
    SpecificHeat,
    Diffusivity
);

impl Millimeters {
    pub fn annulus(self, bore: Self, length: Self) -> CubicMillimeters {
        CubicMillimeters(
            std::f64::consts::PI * (self.0 - bore.0) * (self.0 + bore.0) * length.0 / 4.,
        )
    }
    pub fn focus(self, index: RefractiveIndex) -> Micrometers {
        Micrometers(1000. * self.0 * (index.0 - 1.) / index.0)
    }
    pub fn spread(self, blue: RefractiveIndex, red: RefractiveIndex) -> Micrometers {
        Micrometers(1000. * self.0 * (blue.0 - red.0) / (blue.0 * red.0))
    }
    pub fn expansion(self, change: DeltaKelvin, cte: MicrostrainPerKelvin) -> Micrometers {
        Micrometers(self.0 * change.0 * cte.0 / 1000.)
    }
}
impl GramsPerCubicCentimeter {
    pub fn mass(self, volume: CubicMillimeters) -> Grams {
        Grams(volume.0 / 1000. * self.0)
    }
    /// Conductivity in W/(m K), specific heat in J/(kg K), result in m²/s.
    pub fn diffusivity(self, k: Conductivity, cp: SpecificHeat) -> Diffusivity {
        Diffusivity(k.0 / (1000. * self.0 * cp.0))
    }
}
impl Pascals {
    /// Caller supplies a strictly positive loaded area.
    pub fn from_force(force: Newtons, area: SquareMeters) -> Self {
        Self(force.0 / area.0)
    }
}
impl Seconds {
    pub fn minutes(value: f64) -> Self {
        Self(value * 60.)
    }
}
impl BitsPerSecond {
    pub fn payload(self, duration: Seconds) -> Megabytes {
        Megabytes(self.0 * duration.0 / 8e6)
    }
}
impl Watts {
    pub fn current(self, voltage: Volts) -> Amperes {
        Amperes(self.0 / voltage.0)
    }
    pub fn energy(self, duration: Seconds) -> WattHours {
        WattHours(self.0 * duration.0 / 3600.)
    }
    pub fn level(self) -> Dbm {
        Dbm(10. * (self.0 * 1000.).log10())
    }
}
impl Dbm {
    pub fn gain(self, gain: Decibels) -> Self {
        Self(self.0 + gain.0)
    }
    pub fn loss(self, loss: Decibels) -> Self {
        Self(self.0 - loss.0)
    }
    pub fn relative_to(self, other: Self) -> Decibels {
        Decibels(self.0 - other.0)
    }
    pub fn watts(self) -> Watts {
        Watts(Decibels(self.0 - 30.).ratio())
    }
}
impl Decibels {
    pub fn ratio(self) -> f64 {
        10f64.powf(self.0 / 10.)
    }
    pub fn from_ratio(value: f64) -> Self {
        Self(10. * value.log10())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn conversions() {
        assert_eq!(
            Pascals::from_force(Newtons(50.), SquareMeters(0.25)),
            Pascals(200.)
        );
        assert_eq!(Watts(6.).energy(Seconds::minutes(8.)), WattHours(0.8));
        assert_eq!(Dbm(30.).watts(), Watts(1.));
        assert_eq!(Dbm(30.).relative_to(Dbm(5.)), Decibels(25.));
        assert_eq!(
            GramsPerCubicCentimeter(2.).diffusivity(Conductivity(10.), SpecificHeat(500.)),
            Diffusivity(1e-5)
        );
    }
}
