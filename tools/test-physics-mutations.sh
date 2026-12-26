#!/bin/sh
# Only edit disposable copies. Require the intended numerical failure, never a build error.
set -eu
cd "$(dirname "$0")/.."
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cp -R crates Cargo.toml Cargo.lock "$scratch/"
original=$PWD/crates/core/src/radio.rs
cd "$scratch"
check_vectors() {
    cargo test --locked --release -p mechspc-core --test physics -- lean_vectors --exact
}
check_vectors > baseline.log
grep -q '1 passed' baseline.log
mutate() {
    sed "$2" "$original" > crates/core/src/radio.rs
    if check_vectors > result.log 2>&1 || ! grep -Eq "case [0-9]+, output $3: Rust .* vs Lean" result.log; then
        cat result.log
        echo "Expected a reference mismatch for $1" >&2
        exit 1
    fi
    echo "Detected $1"
}
mutate 'omitted MHz conversion' 's/self.frequency_mhz \* 1e6/self.frequency_mhz/' 0
mutate 'reversed Doppler sign' 's/doppler_hz: -f.0/doppler_hz: f.0/' 5
mutate 'omitted minutes to hours conversion' 's/Seconds::minutes(self.duration_min)/Seconds(self.duration_min * 3600.)/' 10
