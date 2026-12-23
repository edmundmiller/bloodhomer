#!/bin/bash
# package-release.sh <platform>: tar dist/bloodhomer (built by ci.sh) with the argv[0]
# symlinks and licenses into dist/bloodhomer-<version>-<platform>.tar.gz.
set -euo pipefail
[ $# -eq 1 ] || { sed -n '2,3p' "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
name=bloodhomer-$(sed -n 's/^ *version: "\(.*\)"$/\1/p' package.blood)-$1
rm -rf "dist/$name"
mkdir -p "dist/$name"
cp dist/bloodhomer LICENSE README.md "dist/$name/"
cp -R licenses "dist/$name/"
for t in makeTagDirectory makeUCSCfile findPeaks pos2bed.pl; do ln -s bloodhomer "dist/$name/$t"; done
COPYFILE_DISABLE=1 tar -czf "dist/$name.tar.gz" -C dist "$name"
rm -rf "dist/$name"
echo "dist/$name.tar.gz"
