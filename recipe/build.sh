#!/bin/bash
set -euo pipefail

export PATH="$SRC_DIR/blood:$PATH"
# Build with the conda compiler and its sysroot, not whatever `clang` is on PATH.
export BLOOD_CC="$CC"

cd "$SRC_DIR/src"
mkdir -p "$PREFIX/bin"
blood build bloodhomer.main --release -o "$PREFIX/bin/bloodhomer"
for tool in makeTagDirectory makeUCSCfile findPeaks pos2bed.pl; do
    ln -s bloodhomer "$PREFIX/bin/$tool"
done
