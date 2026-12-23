use mechspc_core as corelib;
use pyo3::prelude::*;

#[pymodule]
mod mechspc_native {
    use super::*;
    #[pyfunction]
    fn volume_mm3(outer: f64, inner: f64, length: f64) -> f64 {
        corelib::volume_mm3(outer, inner, length)
    }
    #[pyfunction]
    fn mass_and_motion(
        volume: f64,
        rho: f64,
        length: f64,
        delta: f64,
        cte: Option<f64>,
    ) -> (f64, Option<f64>) {
        corelib::mass_and_motion(volume, rho, length, delta, cte)
    }
    #[pyfunction]
    fn plate(indices: [f64; 3], thickness: f64) -> ([f64; 3], f64, f64, f64) {
        corelib::plate(indices, thickness)
    }
}
