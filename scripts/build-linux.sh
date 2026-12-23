#!/bin/bash
# build-linux.sh arm64|amd64: check and package the committed HEAD for Linux inside Apple
# `container`. Results land in dist/. Needs network.
#   arm64  scripts/ci.sh, package-release.sh and package-source.sh, all native.
#   amd64  Blood cannot run under Rosetta ("bss_size overflow"), so an arm64 container emits
#          the x86-64 IR and an amd64 one compiles it with clang and replays golden/.
set -euo pipefail
arch=${1:-}
case $arch in arm64 | amd64) ;; *) sed -n '2,6p' "$0" >&2; exit 2 ;; esac
pkg=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$pkg/dist"
rm -rf "$pkg/dist/head.git"
git clone -q --bare "$pkg" "$pkg/dist/head.git"

run() { # run <arch> <script>
  container run --rm --arch "$1" --cpus 6 --memory 8g -v "$pkg/dist:/dist" ubuntu:24.04 bash -euc "
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null
apt-get install -y -qq clang lld curl unzip ca-certificates binutils git >/dev/null
git config --global --add safe.directory '*'
git clone -q /dist/head.git /tmp/src
cd /tmp/src
clang --version | head -1
$2"
}
glibc="echo -n 'highest glibc symbol: '; objdump -T dist/bloodhomer | grep -oE 'GLIBC_[0-9.]+' | sort -uV | tail -1"
blood="scripts/install-blood.sh /opt/blood; export PATH=/opt/blood:\$PATH"

if [ "$arch" = arm64 ]; then
  run arm64 "$blood
scripts/ci.sh
scripts/package-release.sh linux-arm64
scripts/package-source.sh
$glibc
cp dist/*.tar.gz /dist/; cp dist/parity.log /dist/parity-linux-arm64.log"
else
  run arm64 "$blood
rm -rf /dist/ir-linux-64
blood build bloodhomer.main --release --target x86_64-unknown-linux-gnu --emit ir -o /dist/ir-linux-64"
  run amd64 "mkdir -p dist
CC=clang sh /dist/ir-linux-64/bootstrap.sh
cp /dist/ir-linux-64/blood0 dist/bloodhomer
dist/bloodhomer --version
scripts/fetch-fixtures.sh
BLOODHOMER=\$PWD/dist/bloodhomer scripts/parity.sh > dist/parity.log || { grep -v '^PASS' dist/parity.log; exit 1; }
echo \"parity: \$(grep -c '^PASS' dist/parity.log) PASS, \$(tail -1 dist/parity.log)\"
scripts/package-release.sh linux-x86_64
$glibc
cp dist/*.tar.gz /dist/; cp dist/parity.log /dist/parity-linux-x86_64.log"
fi
rm -rf "$pkg/dist/head.git"
