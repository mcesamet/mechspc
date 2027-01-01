//! A one-shot read-only deadline observer. No device commands, transport or wall clock.
#![forbid(unsafe_code)]
use serde::{Deserialize, Serialize};

#[cfg(test)]
mod tests;

#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Plan {
    pub cycles: u32,
    pub period_us: u64,
    pub deadline_us: u64,
    pub max_age_us: u64,
    pub max_radius_us: u64,
    pub watchdog_us: u64,
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields, tag = "kind", rename_all = "snake_case")]
pub enum Event {
    Frame {
        at_us: u64,
        seq: u32,
        sample_us: u64,
        radius_us: u64,
        quality: bool,
        interlock: bool,
    },
    Tick {
        at_us: u64,
    },
    Disconnect {
        at_us: u64,
    },
    Revoke {
        at_us: u64,
    },
    Trip {
        at_us: u64,
    },
}

impl Event {
    pub fn at(self) -> u64 {
        match self {
            Self::Frame { at_us, .. }
            | Self::Tick { at_us }
            | Self::Disconnect { at_us }
            | Self::Revoke { at_us }
            | Self::Trip { at_us } => at_us,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Stop {
    Complete,
    ClockReversed,
    Deadline,
    Watchdog,
    Sequence,
    Quality,
    Interlock,
    Uncertain,
    OutOfSlot,
    Future,
    Stale,
    Disconnected,
    Revoked,
    Incomplete,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct Report {
    pub accepted: u32,
    pub observed_until_us: u64,
    pub worst_age_us: u64,
    pub min_slack_us: Option<u64>,
    pub stopped: Option<Stop>,
}

pub struct Observer {
    plan: Plan,
    last_frame: Option<u64>,
    report: Report,
}

impl Observer {
    pub fn new(plan: Plan) -> Result<Self, &'static str> {
        if !(1..=10000).contains(&plan.cycles)
            || !(1..=1000000).contains(&plan.period_us)
            || !(1..=plan.period_us).contains(&plan.deadline_us)
            || plan.max_age_us > plan.deadline_us
            || plan.max_radius_us > plan.max_age_us
            || !(plan.period_us..=2 * plan.period_us).contains(&plan.watchdog_us)
        {
            return Err("Invalid observation plan");
        }
        Ok(Self {
            plan,
            last_frame: None,
            report: Report {
                accepted: 0,
                observed_until_us: 0,
                worst_age_us: 0,
                min_slack_us: None,
                stopped: None,
            },
        })
    }

    fn release(&self) -> u64 {
        u64::from(self.report.accepted) * self.plan.period_us
    }

    fn expiry(&self) -> (u64, Stop) {
        let deadline = self.release() + self.plan.deadline_us;
        if let Some(last) = self.last_frame {
            // Accepted frames always precede a bounded absolute deadline.
            let silent = last + self.plan.watchdog_us;
            if silent <= deadline {
                return (silent, Stop::Watchdog);
            }
        }
        (deadline, Stop::Deadline)
    }

    pub fn next_expiry_us(&self) -> Option<u64> {
        self.report.stopped.is_none().then(|| self.expiry().0)
    }

    fn transition(&mut self, event: Event) -> Option<Stop> {
        let now = event.at();
        if now < self.report.observed_until_us {
            return Some(Stop::ClockReversed);
        }
        self.report.observed_until_us = now;
        let (expiry, reason) = self.expiry();
        if now >= expiry {
            return Some(reason);
        }
        match event {
            Event::Trip { .. } => Some(Stop::Interlock),
            Event::Disconnect { .. } => Some(Stop::Disconnected),
            Event::Revoke { .. } => Some(Stop::Revoked),
            Event::Tick { .. } => None,
            Event::Frame {
                seq,
                sample_us,
                radius_us,
                quality,
                interlock,
                ..
            } => {
                if !interlock {
                    return Some(Stop::Interlock);
                }
                if !quality {
                    return Some(Stop::Quality);
                }
                if seq != self.report.accepted {
                    return Some(Stop::Sequence);
                }
                if radius_us > self.plan.max_radius_us {
                    return Some(Stop::Uncertain);
                }
                let Some(lo) = sample_us.checked_sub(radius_us) else {
                    return Some(Stop::OutOfSlot);
                };
                if lo < self.release() {
                    return Some(Stop::OutOfSlot);
                }
                if sample_us.checked_add(radius_us).is_none_or(|hi| hi > now) {
                    return Some(Stop::Future);
                }
                let age = now - lo;
                if age > self.plan.max_age_us {
                    return Some(Stop::Stale);
                }
                let slack = expiry - now;
                self.report.worst_age_us = self.report.worst_age_us.max(age);
                self.report.min_slack_us =
                    Some(self.report.min_slack_us.map_or(slack, |s| s.min(slack)));
                self.last_frame = Some(now);
                self.report.accepted += 1;
                (self.report.accepted == self.plan.cycles).then_some(Stop::Complete)
            }
        }
    }

    /// The first stop is irreversible. Only an entirely new observer starts a new run.
    pub fn observe(&mut self, event: Event) -> Report {
        if self.report.stopped.is_none() {
            self.report.stopped = self.transition(event);
        }
        self.report
    }

    pub fn finish(&mut self) -> Report {
        self.report.stopped.get_or_insert(Stop::Incomplete);
        self.report
    }
}
