#!/bin/bash
# build-linux.sh [amd64|arm64]: run scripts/ci.sh and package-release.sh for Linux inside
# Apple `container`, on a copy of the committed HEAD. Results land in dist/. Needs network.
set -euo pipefail
arch=${1:-amd64}
case $arch in amd64) platform=linux-x86_64 ;; arm64) platform=linux-arm64 ;;
  *) sed -n '2,3p' "$0" >&2; exit 2 ;; esac
pkg=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$pkg/dist"
git -C "$pkg" archive --format=tar --prefix=src/ -o "$pkg/dist/head.tar" HEAD
container run --rm --arch "$arch" --cpus 6 --memory 8g -v "$pkg/dist:/dist" ubuntu:24.04 bash -euc "
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null
apt-get install -y -qq clang lld curl unzip ca-certificates binutils >/dev/null
tar -xf /dist/head.tar -C /tmp
cd /tmp/src
scripts/install-blood.sh /opt/blood
export PATH=/opt/blood:\$PATH
clang --version | head -1
scripts/ci.sh
scripts/package-release.sh $platform
echo -n 'highest glibc symbol: '
objdump -T dist/bloodhomer | grep -oE 'GLIBC_[0-9.]+' | sort -uV | tail -1
cp dist/*.tar.gz dist/parity.log /dist/
"
