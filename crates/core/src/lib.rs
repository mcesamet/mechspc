//! Unit-labelled, deterministic engineering kernels. No I/O or global state.
#![forbid(unsafe_code)]
pub mod radio;
pub mod units;
use units::*;

pub fn volume_mm3(outer_mm: f64, inner_mm: f64, length_mm: f64) -> f64 {
    Millimeters(outer_mm)
        .annulus(Millimeters(inner_mm), Millimeters(length_mm))
        .0
}

pub fn mass_and_motion(
    volume_mm3: f64,
    density_g_cm3: f64,
    length_mm: f64,
    delta_k: f64,
    cte: Option<f64>,
) -> (f64, Option<f64>) {
    (
        GramsPerCubicCentimeter(density_g_cm3)
            .mass(CubicMillimeters(volume_mm3))
            .0,
        cte.map(|v| {
            Millimeters(length_mm)
                .expansion(DeltaKelvin(delta_k), MicrostrainPerKelvin(v))
                .0
        }),
    )
}

pub fn plate(indices: [f64; 3], thickness_mm: f64) -> ([f64; 3], f64, f64, f64) {
    let [blue, d, red] = indices;
    let thickness = Millimeters(thickness_mm);
    let shifts = indices.map(|n| thickness.focus(RefractiveIndex(n)).0);
    (
        shifts,
        thickness
            .spread(RefractiveIndex(blue), RefractiveIndex(red))
            .0,
        100. * ((d - 1.) / (d + 1.)).powi(2),
        (d - 1.) / (blue - red),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reference_spacer() {
        let v = volume_mm3(30., 24., 20.);
        let (m, d) = mass_and_motion(v, 2.7, 20., -40., Some(23.));
        assert!((m - 13.741326).abs() < 1e-6);
        assert_eq!(d, Some(-18.4));
        assert_eq!(mass_and_motion(v, 2.7, 20., 40., None).1, None);
    }
    #[test]
    fn reference_window() {
        let (_, spread, r, v) = plate([1.52238, 1.5168, 1.51432], 2.);
        assert!(
            (spread - 6.99237).abs() < 1e-5
                && (r - 4.21646).abs() < 1e-5
                && (v - 64.1191).abs() < 1e-4
        );
    }
}
