use super::*;

fn plan() -> Plan {
    Plan {
        cycles: 3,
        period_us: 100,
        deadline_us: 80,
        max_age_us: 20,
        max_radius_us: 4,
        watchdog_us: 145,
    }
}

fn frame(seq: u32, at_us: u64, sample_us: u64, radius_us: u64) -> Event {
    Event::Frame {
        at_us,
        seq,
        sample_us,
        radius_us,
        interlock: true,
        quality: true,
    }
}

#[test]
fn good_absolute_schedule_and_immutable_end() {
    let mut obs = Observer::new(plan()).unwrap();
    for i in 0..3 {
        let at = 100 * u64::from(i) + 39;
        let status = obs.observe(frame(i, at, at - 16, 4));
        assert_eq!(status.accepted, i + 1);
        assert_eq!(status.min_slack_us, Some(41));
        assert_eq!(status.worst_age_us, 20);
    }
    let end = obs.finish();
    assert_eq!(end.stopped, Some(Stop::Complete));
    assert_eq!(obs.next_expiry_us(), None);
    assert_eq!(obs.observe(Event::Trip { at_us: 1000 }), end);
}

#[test]
fn no_deadline_drift_and_silence_wins() {
    let mut a = Observer::new(plan()).unwrap();
    a.observe(frame(0, 79, 79, 0));
    assert_eq!(a.next_expiry_us(), Some(180));
    assert_eq!(
        a.observe(frame(1, 180, 180, 0)).stopped,
        Some(Stop::Deadline)
    );
    let mut b = Observer::new(plan()).unwrap();
    b.observe(frame(0, 4, 4, 0));
    assert_eq!(b.next_expiry_us(), Some(149));
    assert!(b.observe(Event::Tick { at_us: 148 }).stopped.is_none());
    assert_eq!(
        b.observe(Event::Tick { at_us: 149 }).stopped,
        Some(Stop::Watchdog)
    );
}

#[test]
fn each_first_failure_is_sticky() {
    for (event, reason) in [
        (Event::Tick { at_us: 1 }, Stop::ClockReversed),
        (Event::Trip { at_us: 12 }, Stop::Interlock),
        (Event::Revoke { at_us: 12 }, Stop::Revoked),
        (Event::Disconnect { at_us: 12 }, Stop::Disconnected),
        (frame(1, 79, 79, 0), Stop::Sequence),
        (frame(0, 79, 5, 1), Stop::Stale),
        (frame(0, 15, 0, 1), Stop::OutOfSlot),
        (frame(0, 15, 15, 1), Stop::Future),
        (frame(0, 15, u64::MAX, 1), Stop::Future),
        (frame(0, 15, 9, 5), Stop::Uncertain),
        (frame(0, 80, 80, 0), Stop::Deadline),
        (
            Event::Frame {
                at_us: 15,
                seq: 0,
                sample_us: 14,
                radius_us: 0,
                quality: false,
                interlock: true,
            },
            Stop::Quality,
        ),
        (
            Event::Frame {
                at_us: 15,
                seq: 0,
                sample_us: 14,
                radius_us: 0,
                quality: true,
                interlock: false,
            },
            Stop::Interlock,
        ),
    ] {
        let mut o = Observer::new(plan()).unwrap();
        o.observe(Event::Tick { at_us: 2 });
        let stopped = o.observe(event);
        assert_eq!(stopped.stopped, Some(reason));
        assert_eq!(stopped.accepted, 0);
        assert_eq!(o.observe(frame(0, 70, 69, 1)), stopped);
        assert_eq!(o.finish(), stopped);
    }
}

#[test]
fn boundaries_match_wide_integer_oracle() {
    for at in 90..=185 {
        for center in 90..=185 {
            for r in 0..=6 {
                let mut o = Observer::new(plan()).unwrap();
                o.observe(frame(0, 13, 10, 1));
                let result = o.observe(frame(1, at, center, r));
                let low = i128::from(center) - i128::from(r);
                let valid = r <= 4
                    && low >= 100
                    && center + r <= at
                    && at < 158
                    && i128::from(at) - low <= 20;
                assert_eq!(result.accepted == 2, valid);
            }
        }
    }
}

#[test]
fn invalid_limits_and_incomplete_input() {
    for p in [
        Plan {
            cycles: 0,
            ..plan()
        },
        Plan {
            cycles: 10001,
            ..plan()
        },
        Plan {
            period_us: u64::MAX,
            ..plan()
        },
        Plan {
            max_radius_us: 21,
            ..plan()
        },
        Plan {
            max_age_us: 81,
            ..plan()
        },
        Plan {
            deadline_us: 101,
            ..plan()
        },
        Plan {
            watchdog_us: 99,
            ..plan()
        },
        Plan {
            watchdog_us: 201,
            ..plan()
        },
    ] {
        assert!(Observer::new(p).is_err());
    }
    let mut o = Observer::new(plan()).unwrap();
    assert_eq!(o.finish().stopped, Some(Stop::Incomplete));
    assert_eq!(o.observe(frame(0, 10, 10, 0)).accepted, 0);
}
