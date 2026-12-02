#!/bin/sh
# Build the host simulator. Needs a C++17 compiler (CXX, default g++; `CXX="python -m ziglang c++"` works too)
# and the Adafruit GFX library (Arduino libraries folder, or GFX_DIR).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
GFX=${GFX_DIR:-$HOME/Arduino/libraries/Adafruit_GFX_Library}
OUT=${1:-/tmp/face_host}
${CXX:-g++} -std=c++17 -O2 -DARDUINO=100 -Wall -Wno-unused-function -I"$HERE/stubs" -I"$GFX" -I"$HERE/../../firmware/elonman_body" \
  "$HERE/face_host.cpp" "$GFX/Adafruit_GFX.cpp" -o "$OUT"
echo "built $OUT"
