#!/bin/sh
# Builds the SKSE plugins (mingw-w64) and assembles the FOMOD in build/fomod.
# Run: tools/build.sh [version]
set -e
cd "$(dirname "$0")/.."
VERSION=${1:-0.0.0}
IFS=. read -r MAJOR MINOR PATCH <<EOF
$VERSION
EOF
OUT=build/fomod
FLAGS="-O2 -Wall -Wextra -Wno-cast-function-type -shared -static-libgcc -s -Wl,--no-insert-timestamp
       -DVERSION=\"$VERSION\" -DPLUGIN_VERSION=$(((MAJOR << 24) | (MINOR << 16) | (PATCH << 4)))"

rm -rf "$OUT"
mkdir -p "$OUT"
cp -r fomod "$OUT/fomod"
cp -r data "$OUT/core"
cp -r "optional/Dragons Use Thu'um fire patch" "$OUT/fire"
cp -r "optional/Vision dragons patch" "$OUT/vision"
mkdir -p "$OUT/core/SKSE/Plugins" "$OUT/fwm/SKSE/Plugins"
x86_64-w64-mingw32-gcc -o "$OUT/core/SKSE/Plugins/AlduinsBaneFix.dll" src/panel/panel.c $FLAGS
x86_64-w64-mingw32-gcc -o "$OUT/fwm/SKSE/Plugins/ABF_FightWithMeGuard.dll" src/fight-with-me-guard/guard.c -lshell32 $FLAGS
echo "Built $OUT, version $VERSION"
