#!/bin/sh
# Linux x86-64. Print the bin directory on success.
set -eu
cd "$(dirname "$0")/.."
version=$(sed 's/^leanprover\/lean4:v//' lean-toolchain)
test "$version" = 4.37.1
test "$(uname -sm)" = "Linux x86_64"
dest=${1:-"$HOME/.local/opt"}
archive=$(mktemp)
trap 'rm -f "$archive"' EXIT
curl --fail --silent --show-error --location --retry 3 --retry-all-errors \
  "https://github.com/leanprover/lean4/releases/download/v$version/lean-$version-linux.tar.zst" -o "$archive"
echo "dd354d8f12414de3ca9c53290c70c38f4272bd6d6c9b659da24fd3438873bea1  $archive" | sha256sum --check --status
mkdir -p "$dest"
tar --zstd -xf "$archive" -C "$dest"
echo "$dest/lean-$version-linux/bin"
