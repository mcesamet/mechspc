# Hardware-in-the-loop timing observer

The [Rust observer](../crates/observer/src/lib.rs) reviews a recorded timing trace or measures a synthetic producer and consumer. It runs separately from the gateway, browser, model runner and MCP. No command channel, device driver or automatic restart exists. A terminal state stops observation only. It does not stop machinery or implement a safety function.

## Replay the fixture

```sh
cargo test --locked --release -p mechspc-observer
cargo run --locked --release -p mechspc-observer < docs/examples/observer.json
cargo run --locked --release -p mechspc-observer -- --shadow
```

On PowerShell pipe `Get-Content docs/examples/observer.json -Raw` to the second command instead of redirecting standard input. A report contains the accepted count, worst upper bound on age, least slack before either expiry, last observed time, first terminal reason and full input trace. Save just the trace object to replay it. Exit 0 indicates a complete observation, 1 invalid input and 2 an incomplete or faulted run. Save the entire report, including any records after the first failure. Separate later records cannot clear it. Extra events after normal completion are invalid.

The [three-frame example](examples/observer.json) ends after 41,200 µs with three accepted frames, worst age 205 µs and minimum slack 12,000 µs. Changing the second arrival to 33,200 µs reaches watchdog expiry. Changing the second sequence to 2 triggers a sequence fault. A fresh process or a new observer instance is required for a new run.

## Contract

All times are integer microseconds in **one monotonic domain**, relative to run start. Never substitute UTC or a different device clock without independent synchronization evidence. Input is a single JSON trace up to 1 MiB and 20,000 events. An adapter must supply the time at which the entire observation became available, along with an independent clock radius, health status and interlock state. The input carries no control request or engineering setpoint.

- Cycle i starts at i times the period. The absolute deadline is release plus the configured deadline. A previous late arrival cannot shift the next release.
- After one accepted frame the earlier of the next absolute deadline and last accepted arrival plus watchdog interval governs. At equality the frame is late. Watchdog wins a tie. A tick observes silence without extending the window.
- Reject backward observer time, nonconsecutive sequence numbers, bad quality, an open interlock, excessive radius or a sample interval outside the current slot. The entire interval must have elapsed by arrival. The oldest possible sample must meet the age bound.
- A trip, revocation, disconnect, expiration or invalid frame ends the run. An early end of input is incomplete. No last-known output is generated. The caller must deliver ticks even when the source is silent. An offline trace can only establish what its timestamps and events record.

[Lean](../verification/Observer.lean) proves the interval age implication, the earlier-of-two expiry rule and persistence of a closed latch under arbitrary subsequent events. The Rust suite compares 64,512 boundary combinations against a separate wide-integer predicate. These statements concern the abstractions and do not certify a compiler, operating system or rig.

## Timing trial

The optional [shadow trial](../crates/observer/src/main.rs) uses an in-process queue of capacity one and 100 absolute 20 ms cycles. A producer aims for 1 ms after release. The receiver uses a 16 ms deadline, 10 ms age limit and 32 ms watchdog. Both use the same monotonic clock at microsecond resolution. A full queue ends the producer. A disconnected receiver cannot hold the producer in a blocking send.

One Windows AMD64 release-mode trial accepted 100 frames, with worst observed age 193 µs and minimum slack 11,467 µs. This is a scheduling sample with synthetic data. A real rig still needs independently measured timestamps, sensor and network latency, load and fault tests, hardware interlocks, independently verified shutdown behavior and qualified review.
