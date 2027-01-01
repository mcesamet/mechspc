//! Deterministic trace evaluation or a bounded two-thread timing trial.
#![forbid(unsafe_code)]
use mechspc_observer::{Event, Observer, Plan, Report, Stop};
use serde::{Deserialize, Serialize};
use std::io::{self, Read};
use std::sync::mpsc::{RecvTimeoutError, sync_channel};
use std::time::{Duration, Instant};

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Trace {
    format: String,
    plan: Plan,
    events: Vec<Event>,
}

fn evaluate(trace: &Trace) -> Result<Report, &'static str> {
    if trace.format != "mechspc.observer-trace/1" || trace.events.len() > 20000 {
        return Err("Unexpected trace or event count");
    }
    let mut observer = Observer::new(trace.plan)?;
    for (i, event) in trace.events.iter().enumerate() {
        if observer.observe(*event).stopped == Some(Stop::Complete) && i + 1 != trace.events.len() {
            return Err("Unexpected events after the planned window");
        }
    }
    Ok(observer.finish())
}

fn trial() -> Result<Trace, &'static str> {
    let plan = Plan {
        cycles: 100,
        period_us: 20000,
        deadline_us: 16000,
        max_age_us: 10000,
        max_radius_us: 0,
        watchdog_us: 32000,
    };
    let mut observer = Observer::new(plan)?;
    let mut events = Vec::new();
    let (tx, rx) = sync_channel(1);
    let start = Instant::now();
    std::thread::scope(|scope| {
        scope.spawn(move || {
            for seq in 0..plan.cycles {
                let goal = Duration::from_micros(u64::from(seq) * plan.period_us + 1000);
                std::thread::sleep(goal.saturating_sub(start.elapsed()));
                if tx.try_send((seq, micros(start))).is_err() {
                    break;
                }
            }
        });
        while let Some(t) = observer.next_expiry_us() {
            let left = Duration::from_micros(t).saturating_sub(start.elapsed());
            let event = match rx.recv_timeout(left) {
                Ok((seq, sample_us)) => Event::Frame {
                    seq,
                    sample_us,
                    radius_us: 0,
                    at_us: micros(start),
                    quality: true,
                    interlock: true,
                },
                Err(RecvTimeoutError::Timeout) => Event::Tick {
                    at_us: micros(start),
                },
                Err(RecvTimeoutError::Disconnected) => Event::Disconnect {
                    at_us: micros(start),
                },
            };
            observer.observe(event);
            events.push(event);
        }
        drop(rx);
    });
    Ok(Trace {
        format: "mechspc.observer-trace/1".into(),
        plan,
        events,
    })
}

fn micros(start: Instant) -> u64 {
    start.elapsed().as_micros().try_into().unwrap_or(u64::MAX)
}

fn run() -> Result<bool, &'static str> {
    let args = std::env::args_os().skip(1).collect::<Vec<_>>();
    let trace = if args.len() == 1 && args[0] == "--shadow" {
        trial()?
    } else if args.is_empty() {
        let mut data = Vec::new();
        io::stdin()
            .take(1048577)
            .read_to_end(&mut data)
            .map_err(|_| "Trace read failed")?;
        if data.len() > 1048576 {
            return Err("Trace exceeds 1 MiB");
        }
        serde_json::from_slice(&data).map_err(|_| "Invalid trace data")?
    } else {
        return Err("Supply trace JSON on standard input or --shadow");
    };
    let summary = evaluate(&trace)?;
    println!(
        "{}",
        serde_json::json!({
            "format":"mechspc.observer-report/1", "physical_validation":false,
            "summary":summary, "trace":trace
        })
    );
    Ok(summary.stopped == Some(Stop::Complete))
}

fn main() -> std::process::ExitCode {
    match run() {
        Ok(true) => std::process::ExitCode::SUCCESS,
        Ok(false) => std::process::ExitCode::from(2),
        Err(error) => {
            eprintln!("{error}");
            std::process::ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const FIXTURE: &str = include_str!("../../../docs/examples/observer.json");

    #[test]
    fn strict_trace_and_completion() {
        let mut trace: Trace = serde_json::from_str(FIXTURE).unwrap();
        let r = evaluate(&trace).unwrap();
        assert_eq!(r.stopped, Some(Stop::Complete));
        assert_eq!((r.worst_age_us, r.min_slack_us), (205, Some(12000)));
        trace.events.push(Event::Trip { at_us: 50000 });
        assert!(evaluate(&trace).is_err());
        trace.events[1] = Event::Revoke { at_us: 20000 };
        assert_eq!(evaluate(&trace).unwrap().stopped, Some(Stop::Revoked));
        assert!(
            serde_json::from_str::<Trace>(
                &FIXTURE.replace("\"seq\": 0", "\"seq\": 0, \"extra\": 3")
            )
            .is_err()
        );
        assert!(
            serde_json::from_str::<Trace>(&FIXTURE.replace("\"frame\"", "\"command\"")).is_err()
        );
    }
}
