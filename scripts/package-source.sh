#!/bin/bash
# package-source.sh: build dist/bloodhomer-<version>-conda-src.tar.gz, the source archive of
# the bioconda recipe: the committed HEAD plus, per conda platform, the LLVM IR Blood emits
# for it. bioconda's Linux images are too old to run Blood (glibc 2.17, Blood needs 2.27),
# so the recipe compiles that IR with conda's clang instead.
set -euo pipefail
cd "$(dirname "$0")/.."
name=bloodhomer-$(sed -n 's/^ *version: "\(.*\)"$/\1/p' package.blood)
rm -rf "dist/$name"
mkdir -p "dist/$name"
git archive HEAD | tar -x -C "dist/$name"
for pair in linux-64:x86_64-unknown-linux-gnu linux-aarch64:aarch64-unknown-linux-gnu \
  osx-arm64:aarch64-apple-darwin; do
  MACOSX_DEPLOYMENT_TARGET=11.0 blood build bloodhomer.main --release \
    --target "${pair#*:}" --emit ir -o "$PWD/dist/$name/ir/${pair%:*}"
done
COPYFILE_DISABLE=1 tar -czf "dist/$name-conda-src.tar.gz" -C dist "$name"
rm -rf "dist/$name"
echo "dist/$name-conda-src.tar.gz"
