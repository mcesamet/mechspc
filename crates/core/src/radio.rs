//! One-way free-space telemetry at a specified slant range.
use serde::{Deserialize, Serialize};
use std::f64::consts::PI;

const C: f64 = 299_792_458.;
const K: f64 = 1.380649e-23;

use crate::units::*;

fn path_loss(distance: Meters, carrier: Hertz) -> Decibels {
    Decibels(20. * (4. * PI * distance.0 * carrier.0 / C).log10())
}

fn noise_level(temperature: Kelvin, bandwidth: Hertz) -> Dbm {
    Watts(K * temperature.0 * bandwidth.0).level()
}

// The reflection form preserves tiny losses near a match. At extreme
// impedance ratios, use the product form to avoid subtracting almost 1.
fn mismatch_loss(Ohms(load): Ohms, Ohms(line): Ohms) -> Decibels {
    let reflection = (load - line) / (load + line);
    if reflection.abs() < 0.5 {
        Decibels(-10. * (-reflection.powi(2)).ln_1p() / std::f64::consts::LN_10)
    } else {
        Decibels(-Decibels::from_ratio(4. * load * line / (load + line).powi(2)).0)
    }
}

fn vacuum() -> f64 {
    1.
}
fn example_aperture() -> f64 {
    1.
}

#[derive(Debug, Clone, Copy, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Scenario {
    #[serde(default = "vacuum")]
    pub phase_index: f64,
    #[serde(default = "example_aperture")]
    pub aperture_m: f64,
    #[serde(default)]
    pub rolloff: f64,
    pub frequency_mhz: f64,
    pub range_km: f64,
    pub radial_kms: f64,
    pub tx_w: f64,
    pub tx_dbi: f64,
    pub rx_dbi: f64,
    pub losses_db: f64,
    pub channel_khz: Option<f64>,
    pub bandwidth_khz: f64,
    pub bitrate_kbps: f64,
    pub noise_k: f64,
    pub required_db: f64,
    pub voltage_v: f64,
    pub efficiency_pct: f64,
    pub overhead_w: f64,
    pub duration_min: f64,
    pub load_ohm: f64,
    pub line_ohm: f64,
}

#[derive(Debug, Serialize)]
pub struct Budget {
    pub medium_wavelength_m: f64,
    pub period_s: f64,
    pub photon_j: f64,
    pub wavenumber_rad_m: f64,
    pub screen_m: f64,
    pub far_field_m: f64,
    pub occupied_khz: f64,
    pub effective_area_m2: f64,
    pub wavelength_m: f64,
    pub delay_ms: f64,
    pub doppler_hz: f64,
    pub eirp_dbm: f64,
    pub path_loss_db: f64,
    pub received_dbm: f64,
    pub noise_dbm: f64,
    pub snr_db: f64,
    pub eb_n0_db: f64,
    pub margin_db: f64,
    pub capacity_kbps: f64,
    pub bpsk_ber: f64,
    pub vswr: f64,
    pub mismatch_db: f64,
    pub flux_w_m2: f64,
    pub field_v_m: f64,
    pub current_a: f64,
    pub bus_w: f64,
    pub energy_wh: f64,
    pub tx_heat_w: f64,
    pub data_mb: f64,
    pub bandwidth_ok: bool,
}

impl Scenario {
    pub fn evaluate(&self) -> Result<Budget, String> {
        macro_rules! check {
            ($field:ident,$lo:expr,$hi:expr) => {
                if !($lo..=$hi).contains(&self.$field) {
                    return Err(format!(
                        "{} must be between {} and {}",
                        stringify!($field),
                        $lo,
                        $hi
                    ));
                }
            };
        }
        check!(phase_index, 1., 100.);
        check!(aperture_m, 0.001, 1000.);
        check!(rolloff, 0., 1.);
        check!(frequency_mhz, 1., 100000.);
        check!(range_km, 0.001, 1e9);
        check!(radial_kms, -100., 100.);
        check!(tx_w, 1e-6, 1e5);
        check!(tx_dbi, -50., 100.);
        check!(rx_dbi, -50., 100.);
        check!(losses_db, 0., 300.);
        check!(bandwidth_khz, 0.001, 1e7);
        check!(bitrate_kbps, 0.001, 1e7);
        check!(noise_k, 0.1, 1e6);
        check!(required_db, -10., 100.);
        check!(voltage_v, 0.01, 1000.);
        check!(efficiency_pct, 0.01, 100.);
        check!(overhead_w, 0., 1e5);
        check!(duration_min, 0., 1440.);
        check!(load_ohm, 0.01, 1e6);
        check!(line_ohm, 0.01, 1e6);

        let f = Hertz(self.frequency_mhz * 1e6);
        let r = Meters(self.range_km * 1e3);
        let bw = Hertz(self.bandwidth_khz * 1e3);
        let rate = BitsPerSecond(self.bitrate_kbps * 1e3);
        let channel = self.channel_khz.unwrap_or(self.bandwidth_khz);
        if !(0.001..=1e7).contains(&channel) {
            return Err("channel_khz must be between 0.001 and 10000000".into());
        }
        let mismatch = mismatch_loss(Ohms(self.load_ohm), Ohms(self.line_ohm));
        let eirp = Watts(self.tx_w)
            .level()
            .gain(Decibels(self.tx_dbi))
            .loss(mismatch);
        let loss = path_loss(r, f);
        let received = eirp
            .gain(Decibels(self.rx_dbi))
            .loss(loss)
            .loss(Decibels(self.losses_db));
        let temperature = Kelvin(self.noise_k);
        let noise = noise_level(temperature, bw);
        let snr = received.relative_to(noise);
        let eb = Decibels(snr.0 + Decibels::from_ratio(bw.0 / rate.0).0);
        let flux = eirp.watts().0 / (4. * PI * r.0 * r.0);
        let duration = Seconds::minutes(self.duration_min);
        let heat =
            self.tx_w * ((100. - self.efficiency_pct) / self.efficiency_pct) + self.overhead_w;
        let bus = Watts(self.tx_w + heat);
        let wavelength_m = C / f.0;
        let occupied_khz = self.bitrate_kbps * (1. + self.rolloff);
        let far_field_m = 2. * self.aperture_m.powi(2) / wavelength_m;
        let channel_snr = received.relative_to(noise_level(temperature, Hertz(channel * 1e3)));
        Ok(Budget {
            wavelength_m,
            medium_wavelength_m: wavelength_m / self.phase_index,
            period_s: 1. / f.0,
            photon_j: 6.62607015e-34 * f.0,
            wavenumber_rad_m: 2. * PI / wavelength_m,
            far_field_m,
            screen_m: far_field_m
                .max(10. * wavelength_m)
                .max(10. * self.aperture_m),
            effective_area_m2: Decibels(self.rx_dbi).ratio() * wavelength_m.powi(2) / (4. * PI),
            occupied_khz,
            delay_ms: 1e3 * r.0 / C,
            doppler_hz: -f.0 * self.radial_kms * 1e3 / C,
            eirp_dbm: eirp.0,
            path_loss_db: loss.0,
            received_dbm: received.0,
            noise_dbm: noise.0,
            snr_db: snr.0,
            eb_n0_db: eb.0,
            margin_db: eb.0 - self.required_db,
            capacity_kbps: channel * channel_snr.ratio().ln_1p() / std::f64::consts::LN_2,
            bpsk_ber: 0.5 * libm::erfc(eb.ratio().sqrt()),
            vswr: self.load_ohm.max(self.line_ohm) / self.load_ohm.min(self.line_ohm),
            mismatch_db: mismatch.0,
            flux_w_m2: flux,
            field_v_m: (flux * 376.730313668).sqrt(),
            current_a: bus.current(Volts(self.voltage_v)).0,
            bus_w: bus.0,
            energy_wh: bus.energy(duration).0,
            tx_heat_w: heat,
            data_mb: rate.payload(duration).0,
            bandwidth_ok: occupied_khz <= channel,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn case() -> Scenario {
        Scenario {
            phase_index: 1.,
            aperture_m: 1.,
            rolloff: 0.,
            frequency_mhz: 1000.,
            range_km: 1.,
            radial_kms: 0.,
            tx_w: 1.,
            tx_dbi: 0.,
            rx_dbi: 0.,
            losses_db: 0.,
            channel_khz: None,
            bandwidth_khz: 1000.,
            bitrate_kbps: 100.,
            noise_k: 290.,
            required_db: 10.,
            voltage_v: 5.,
            efficiency_pct: 50.,
            overhead_w: 1.,
            duration_min: 10.,
            load_ohm: 50.,
            line_ohm: 50.,
        }
    }
    #[test]
    fn reference() {
        let b = case().evaluate().unwrap();
        assert!((b.path_loss_db - 92.44778).abs() < 1e-5);
        assert!((b.noise_dbm + 113.9752).abs() < 0.001);
        assert_eq!(
            (b.vswr, b.eirp_dbm, b.energy_wh, b.current_a),
            (1., 30., 0.5, 0.6)
        );
        assert_eq!(b.data_mb, 7.5);
    }
    #[test]
    fn scalings() {
        let mut s = case();
        let a = s.evaluate().unwrap();
        s.range_km *= 2.;
        s.radial_kms = 3.;
        let b = s.evaluate().unwrap();
        assert!((a.margin_db - b.margin_db - 6.0206).abs() < 1e-5);
        assert!(b.doppler_hz < 0.);
        s.bandwidth_khz *= 2.;
        assert!((s.evaluate().unwrap().eb_n0_db - b.eb_n0_db).abs() < 1e-10);
        s.load_ohm = 100.;
        let c = s.evaluate().unwrap();
        assert!((c.vswr - 2.).abs() < 1e-10 && (c.mismatch_db - 0.511525).abs() < 1e-5);
    }
    #[test]
    fn independent_channel_and_extreme_load() {
        let mut s = case();
        s.channel_khz = Some(125.);
        s.rolloff = 0.25;
        s.load_ohm = 1e6;
        s.line_ohm = 0.01;
        let a = s.evaluate().unwrap();
        assert!(a.bandwidth_ok);
        assert_eq!(a.vswr, 1e8);
        s.bandwidth_khz *= 2.;
        s.rolloff = 0.26;
        let b = s.evaluate().unwrap();
        assert!(!b.bandwidth_ok);
        assert_eq!(a.capacity_kbps, b.capacity_kbps);
        assert!((a.snr_db - b.snr_db - Decibels::from_ratio(2.).0).abs() < 1e-10);
    }
    #[test]
    fn invalid() {
        let mut s = case();
        s.efficiency_pct = 0.;
        assert!(s.evaluate().is_err());
        s = case();
        s.tx_w = f64::NAN;
        assert!(s.evaluate().is_err())
    }
    #[test]
    fn parameter_boundaries() {
        // Exercise every scalar independently, including the optional allocation.
        macro_rules! probe {
            ($field:ident, $lo:expr, $hi:expr, $wrap:expr) => {{
                let (lo, hi): (f64, f64) = ($lo, $hi);
                for value in [
                    lo,
                    hi,
                    lo.next_down(),
                    hi.next_up(),
                    f64::NAN,
                    f64::INFINITY,
                    f64::NEG_INFINITY,
                ] {
                    let mut s = case();
                    s.$field = $wrap(value);
                    assert_eq!(
                        s.evaluate().is_ok(),
                        (lo..=hi).contains(&value),
                        "{} = {value}",
                        stringify!($field)
                    );
                }
            }};
        }
        probe!(phase_index, 1., 100., std::convert::identity);
        probe!(aperture_m, 0.001, 1000., std::convert::identity);
        probe!(rolloff, 0., 1., std::convert::identity);
        probe!(frequency_mhz, 1., 100000., std::convert::identity);
        probe!(range_km, 0.001, 1e9, std::convert::identity);
        probe!(radial_kms, -100., 100., std::convert::identity);
        probe!(tx_w, 1e-6, 1e5, std::convert::identity);
        probe!(tx_dbi, -50., 100., std::convert::identity);
        probe!(rx_dbi, -50., 100., std::convert::identity);
        probe!(losses_db, 0., 300., std::convert::identity);
        probe!(bandwidth_khz, 0.001, 1e7, std::convert::identity);
        probe!(bitrate_kbps, 0.001, 1e7, std::convert::identity);
        probe!(noise_k, 0.1, 1e6, std::convert::identity);
        probe!(required_db, -10., 100., std::convert::identity);
        probe!(voltage_v, 0.01, 1000., std::convert::identity);
        probe!(efficiency_pct, 0.01, 100., std::convert::identity);
        probe!(overhead_w, 0., 1e5, std::convert::identity);
        probe!(duration_min, 0., 1440., std::convert::identity);
        probe!(load_ohm, 0.01, 1e6, std::convert::identity);
        probe!(line_ohm, 0.01, 1e6, std::convert::identity);
        probe!(channel_khz, 0.001, 1e7, Some);
    }

    #[test]
    fn weak_signal_capacity_stays_positive() {
        let mut s = case();
        s.range_km = 1e9;
        s.losses_db = 300.;
        s.tx_w = 1e-6;
        let b = s.evaluate().unwrap();
        // At tiny S/N, log2(1 + S/N) approaches S/N divided by ln(2).
        let received_w = s.tx_w * (b.wavelength_m / (4. * PI * 1e12)).powi(2) * 1e-30;
        let expected = received_w / (K * s.noise_k * 1000. * std::f64::consts::LN_2);
        assert!((b.capacity_kbps / expected - 1.).abs() < 1e-12);
    }
    #[test]
    fn high_precision_reference() {
        for (i, row) in include_str!("../tests/precision.csv").lines().enumerate() {
            let values: Vec<f64> = row.split(',').map(|x| x.parse().unwrap()).collect();
            assert_eq!(values.len(), 13);
            let s = Scenario {
                frequency_mhz: values[0],
                range_km: values[1],
                load_ohm: values[2],
                tx_w: values[3],
                losses_db: values[4],
                noise_k: values[5],
                bandwidth_khz: values[6],
                bitrate_kbps: values[7],
                ..case()
            };
            let b = s.evaluate().unwrap();
            let results = [
                b.mismatch_db,
                b.path_loss_db,
                b.received_dbm,
                b.capacity_kbps,
                b.bpsk_ber,
            ];
            for (j, (x, y)) in results.into_iter().zip(&values[8..]).enumerate() {
                // Absolute dB error near 0, relative for capacity and tiny losses.
                // erfc in the tail is sensitive to small errors in Eb/N0.
                let tol = match j {
                    1 | 2 => 2e-12,
                    4 => 1e-10 * y.abs(),
                    _ => 2e-13 * y.abs(),
                };
                assert!((x - y).abs() <= tol, "case {i}, output {j}: {x:e} vs {y:e}");
            }
        }
    }

    #[test]
    fn tiny_auxiliary_loss_survives_rounding() {
        let s = Scenario {
            tx_w: 1e5,
            efficiency_pct: 100.,
            overhead_w: 1e-15,
            ..case()
        };
        assert_eq!(s.evaluate().unwrap().tx_heat_w, s.overhead_w);
    }
}
