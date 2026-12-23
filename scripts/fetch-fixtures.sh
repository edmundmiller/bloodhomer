#!/bin/bash
# fetch-fixtures.sh [dir]: download the two inputs golden/ does not store (GRCh38 chr21 and
# nf-core/nascent's uniqmap, from nf-core/test-datasets at a fixed commit) into <dir>
# (default: .fixtures/ in the repository). Files already there with the right sha256 are kept.
set -euo pipefail
dir=${1:-$(cd "$(dirname "$0")/.." && pwd)/.fixtures}
base=https://raw.githubusercontent.com/nf-core/test-datasets/a9010a0c5ff942987cb06f77d09c2b1dbebddb0c/reference

if command -v sha256sum >/dev/null; then sha() { sha256sum < "$1" | cut -d' ' -f1; }
else sha() { shasum -a 256 < "$1" | cut -d' ' -f1; }; fi

fetch() { # fetch <url> <file> <sha256>
  [ -f "$2" ] && [ "$(sha "$2")" = "$3" ] && return 0
  mkdir -p "$(dirname "$2")"
  curl -sSfL --retry 3 --retry-all-errors --connect-timeout 30 --speed-limit 1000 --speed-time 60 -o "$2" "$1"
  [ "$(sha "$2")" = "$3" ] || { echo "sha256 mismatch for $1" >&2; exit 1; }
}

fetch "$base/GRCh38_chr21.fa" "$dir/genome/GRCh38_chr21.fa" \
  89084e0423c4578c497f0ae8cbbaf36267cda38773de394af947e46b5d045ef6
zip=$dir/uniqmap/uniqmap.GRCh38_chr21.50nt.zip
fetch "$base/uniqmap.GRCh38_chr21.50nt.zip" "$zip" \
  98e63f08184f8515ee071fc2a0b01cc0ee0a4c40f010bc6d98ae898e21c143af
unzip -q -o "$zip" -d "$dir/uniqmap/uniqmap.GRCh38_chr21.50nt"
