#!/usr/bin/env bash
# Build from the exact upstream tag selected by experimental.py.
set -euo pipefail
root="$PWD"
cd .cache/engine
test "$(git rev-parse HEAD)" = "$REVISION"
test "$(git rev-parse "$TAG^{commit}")" = "$REVISION"
sudo apt-get -qq update
sudo apt-get -qy install --no-install-recommends clang-18 ccache libncurses-dev zlib1g-dev gettext
export CCACHE_DIR="$root/.cache/ccache"
export CCACHE_BASEDIR="$PWD"
export CCACHE_COMPRESS=1
ccache -M 2G
ccache --zero-stats
echo "started=true" >> "$GITHUB_OUTPUT"
for f in "$root"/ci/probes/*.cpp; do
    if [[ -f "$f" ]]; then cp "$f" tests/; fi
done
# Headless tests use the upstream make targets. Leave out SDL, audio and
# localization catalogs. The Chinese JSON is tested directly.
make -j3 COMPILER=clang++-18 CCACHE=1 PCH=1 RELEASE=1 OPTLEVEL=-O1 \
    TILES=0 SOUND=0 LOCALIZE=0 LINTJSON=0 BACKTRACE=0 TESTS=1 RUNTESTS=0 \
    cataclysm tests
ccache --show-stats
strip --strip-debug tests/cata_test
mkdir -p ../kit
echo "$REVISION" > ../kit/COMMIT
echo "$TAG" > ../kit/VERSION
# The headless options manager also reads gfx/*/tileset.txt.
tar --zstd -cf ../kit/runtime.tar.zst cataclysm tests/cata_test tests/data data gfx LICENSE.txt
cd ../kit
sha256sum runtime.tar.zst COMMIT VERSION > SHA256SUMS
du -h runtime.tar.zst
