#!/bin/sh
# Use the local Lean distribution read-only with the same Rust image as Compose.
set -eu
cd "$(dirname "$0")/.."
version=$(sed 's/^leanprover\/lean4:v//' lean-toolchain)
prefix=${LEAN_PREFIX:-"$HOME/.local/opt/lean-$version-linux"}
test -x "$prefix/bin/lean" || { echo "Set LEAN_PREFIX or run tools/install-lean.sh" >&2; exit 1; }
docker run --rm \
  -v "$prefix:/opt/lean:ro" \
  -v "$PWD:/src:ro" \
  -v /etc/ssl/certs/ca-certificates.crt:/run/ca:ro \
  -e CARGO_HTTP_CAINFO=/run/ca \
  -w /tmp/physics rust:1.94-slim-bookworm sh -ec '
    export PATH=/opt/lean/bin:$PATH
    cp -R /src/lean-toolchain /src/lake* /src/verification /src/tools /src/crates /src/Cargo.* .
    tools/check-physics.sh
    cargo test --release --locked -p mechspc-core
  '
