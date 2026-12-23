#!/bin/bash
# install-blood.sh <dir>: unpack the pinned, sha256-verified Blood 0.0.19 release for this
# host into <dir>. Put <dir> on PATH to use it.
set -euo pipefail
[ $# -eq 1 ] || { sed -n '2,3p' "$0" >&2; exit 2; }
version=0.0.19
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64)
    platform=linux-x86_64 sum=1ed9c1a22f26a5de04901a0cd2ac4e5dc86fc74dc1151231d30cc01f88a1b9c8 ;;
  Linux-aarch64 | Linux-arm64)
    platform=linux-arm64 sum=248d179c4d42c238a05ab8508b5de2c9ee32782290532274e8056393e46d1e90 ;;
  Darwin-arm64)
    platform=macos-arm64 sum=7cbb55dae59d7224e2d1fb1c6a204a4d360105c258f7a8a0e463637ced922128 ;;
  *) echo "no pinned Blood release for $(uname -s)-$(uname -m)" >&2; exit 1 ;;
esac
mkdir -p "$1"
tarball=$1/blood-$version-$platform.tar.gz
curl -sSfL --retry 3 --retry-all-errors --connect-timeout 30 --speed-limit 1000 --speed-time 60 -o "$tarball" \
  "https://github.com/anomalyco/blood/releases/download/v$version/blood-$version-$platform.tar.gz"
if command -v sha256sum >/dev/null; then got=$(sha256sum "$tarball" | cut -d' ' -f1)
else got=$(shasum -a 256 "$tarball" | cut -d' ' -f1); fi
[ "$got" = "$sum" ] || { echo "sha256 mismatch for $tarball: $got" >&2; exit 1; }
tar -xzf "$tarball" -C "$1"
rm "$tarball"
"$1/blood" --version
