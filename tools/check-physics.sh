#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
version=$(sed 's/^leanprover\/lean4:v//' lean-toolchain)
lean --version | grep -F "version $version,"
if grep -nE '\b(sorry|admit|axiom|unsafe|native_decide)\b' verification/*.lean; then
  echo 'Unreviewed proof escape or assumption' >&2
  exit 1
fi
lake build
lake env leanchecker Physics
lake env leanchecker Timing
lake env leanchecker Observer
scratch=$(mktemp)
trap 'rm -f "$scratch"' EXIT
lake env lean --run verification/Vectors.lean > "$scratch"
diff -u crates/core/tests/physics.csv "$scratch"
lake env lean --run verification/ThermalVectors.lean > "$scratch"
diff -u verification/thermal.csv "$scratch"
lake env lean --run verification/CalibrationVectors.lean > "$scratch"
diff -u verification/calibration.csv "$scratch"
lake env lean --run verification/CurveVectors.lean > "$scratch"
diff -u verification/curve.csv "$scratch"
echo 'Lean proofs replayed and reference vectors reproduced'
