//! Rational inputs and expectations are emitted by verification/Vectors.lean.
use mechspc_core::{mass_and_motion, plate, radio::Scenario};

fn rational(s: &str) -> f64 {
    let (a, b) = s.split_once('/').unwrap();
    a.parse::<f64>().unwrap() / b.parse::<f64>().unwrap()
}

#[test]
fn lean_vectors() {
    let rows = include_str!("physics.csv");
    assert!(rows.lines().count() >= 4);
    for (i, row) in rows.lines().enumerate() {
        let values: Vec<_> = row.split(',').map(rational).collect();
        let [
            frequency_mhz,
            range_km,
            radial_kms,
            phase_index,
            aperture_m,
            rolloff,
            noise_k,
            bandwidth_khz,
            bitrate_kbps,
            tx_w,
            efficiency_pct,
            overhead_w,
            duration_min,
            dt,
            ref expected @ ..,
        ] = values[..]
        else {
            panic!("missing inputs")
        };
        let s = Scenario {
            channel_khz: None,
            frequency_mhz,
            range_km,
            radial_kms,
            phase_index,
            aperture_m,
            rolloff,
            noise_k,
            bandwidth_khz,
            bitrate_kbps,
            tx_w,
            efficiency_pct,
            overhead_w,
            duration_min,
            tx_dbi: 0.,
            rx_dbi: 0.,
            losses_db: 0.,
            required_db: 0.,
            voltage_v: 5.,
            load_ohm: 50.,
            line_ohm: 50.,
        };
        let b = s.evaluate().unwrap();
        let (mass, drift) = mass_and_motion(1250., 2.7, 20., dt, Some(23.));
        let (focus, spread, ..) = plate(
            [phase_index + 1. / 64., phase_index, phase_index - 1. / 64.],
            2.,
        );
        let actual = [
            b.wavelength_m,
            b.medium_wavelength_m,
            b.period_s,
            b.photon_j,
            b.delay_ms,
            b.doppler_hz,
            b.far_field_m,
            b.occupied_khz,
            10f64.powf((b.noise_dbm - 30.) / 10.),
            b.bus_w,
            b.energy_wh,
            mass,
            drift.unwrap(),
            focus[1],
            b.tx_heat_w,
            spread,
        ];
        assert_eq!(actual.len(), expected.len());
        for (j, (x, y)) in actual.iter().zip(expected.iter()).enumerate() {
            assert!(
                (x - y).abs() <= 2e-13 * y.abs(),
                "case {i}, output {j}: Rust {x} vs Lean {y}"
            );
        }
    }
}
