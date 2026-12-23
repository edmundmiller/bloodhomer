#!/bin/bash
set -euo pipefail

export PATH="$SRC_DIR/blood:$PATH"
# Build with the conda compiler and its sysroot, not whatever `clang` is on PATH.
export BLOOD_CC="$CC"
if [[ "${target_platform}" == osx-* ]]; then
    # Blood passes --target=arm64-apple-macosx*, so clang no longer finds the conda
    # linker by its triple and falls back to Apple's ld, which rejects conda's libLTO.
    cat > "$SRC_DIR/blood-cc" <<CCWRAPPER
#!/bin/sh
exec "$BUILD_PREFIX/bin/$CC" --ld-path="$BUILD_PREFIX/bin/$LD" "\$@"
CCWRAPPER
    chmod +x "$SRC_DIR/blood-cc"
    export BLOOD_CC="$SRC_DIR/blood-cc"
fi

cd "$SRC_DIR/src"
mkdir -p "$PREFIX/bin"
blood build bloodhomer.main --release -o "$PREFIX/bin/bloodhomer"
for tool in makeTagDirectory makeUCSCfile findPeaks pos2bed.pl; do
    ln -s bloodhomer "$PREFIX/bin/$tool"
done
