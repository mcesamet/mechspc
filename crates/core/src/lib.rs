//! Unit-labelled, deterministic engineering kernels. No I/O or global state.
#![forbid(unsafe_code)]
pub mod radio;

pub fn volume_mm3(outer_mm: f64, inner_mm: f64, length_mm: f64) -> f64 {
    std::f64::consts::PI * (outer_mm - inner_mm) * (outer_mm + inner_mm) * length_mm / 4.
}

pub fn mass_and_motion(
    volume_mm3: f64,
    density_g_cm3: f64,
    length_mm: f64,
    delta_k: f64,
    cte: Option<f64>,
) -> (f64, Option<f64>) {
    (
        volume_mm3 / 1000. * density_g_cm3,
        cte.map(|v| length_mm * delta_k * v / 1000.),
    )
}

pub fn plate(indices: [f64; 3], thickness_mm: f64) -> ([f64; 3], f64, f64, f64) {
    let [blue, d, red] = indices;
    let shifts = indices.map(|n| 1000. * thickness_mm * (1. - 1. / n));
    (
        shifts,
        shifts[0] - shifts[2],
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
