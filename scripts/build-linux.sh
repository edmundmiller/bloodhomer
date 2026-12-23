#!/bin/bash
# build-linux.sh <out>: build bloodhomer for Linux x86-64 (needs AVX2: x86-64-v3) and
# replay golden/ with it. `blood build --target x86_64-unknown-linux-gnu` cannot link from
# macOS (ld64 rejects the GNU flags), so this emits LLVM IR for that target and compiles
# and links it with clang in a linux/amd64 container. Needs Docker and network.
set -euo pipefail
[ $# -eq 1 ] || { sed -n '2,5p' "$0" >&2; exit 2; }
pkg=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$(dirname "$1")"
out=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
ir=$(mktemp -d "${TMPDIR:-/tmp}/bloodhomer-ir.XXXXXX")
trap 'rm -rf "$ir"' EXIT
(cd "$pkg" && blood build bloodhomer.main --target x86_64-unknown-linux-gnu --emit ir -o "$ir/ll")
docker run --rm --platform linux/amd64 -v "$pkg:/pkg:ro" -v "$ir/ll:/ir:ro" \
  -v "$(dirname "$out"):/out" -v "${DATA:-$HOME/data/nascent-blood}:/data:ro" ubuntu:24.04 bash -euc "
apt-get update -qq >/dev/null
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq clang >/dev/null
cp -R /ir /tmp/ir
CC=clang sh /tmp/ir/bootstrap.sh
cp /tmp/ir/blood0 /out/$(basename "$out")
DATA=/data BLOODHOMER=/out/$(basename "$out") /pkg/scripts/parity.sh
"
