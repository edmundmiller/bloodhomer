#!/bin/bash
# ci.sh: everything CI checks, run from a fresh checkout with `blood`, clang 16+, curl and
# unzip on PATH: tests, type check, lint, release build to dist/bloodhomer, version
# agreement, and golden parity (no HOMER, no container).
set -euo pipefail
cd "$(dirname "$0")/.."

blood test
blood check
lint=$(blood lint)
echo "$lint"
grep -qx 'ok: 0 lint findings' <<< "$lint"
mkdir -p dist
blood build bloodhomer.main --release -o dist/bloodhomer

version=$(sed -n 's/^ *version: "\(.*\)"$/\1/p' package.blood)
got=$(dist/bloodhomer --version)
echo "$got"
[ "$got" = "bloodhomer $version (HOMER 4.11.1)" ] || { echo "package.blood says $version" >&2; exit 1; }
grep -qx "{% set version = \"$version\" %}" recipe/meta.yaml ||
  { echo "recipe/meta.yaml is not at $version" >&2; exit 1; }

scripts/fetch-fixtures.sh
BLOODHOMER=$PWD/dist/bloodhomer scripts/parity.sh > dist/parity.log || { grep -v '^PASS' dist/parity.log; exit 1; }
echo "parity: $(grep -c '^PASS' dist/parity.log) PASS, $(tail -1 dist/parity.log)"
