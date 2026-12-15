#!/bin/sh
# Build the host preview. Needs a C++17 compiler: CXX (default g++), or
# CXX="python3 -m ziglang c++" (pip install ziglang). No Arduino libraries needed.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:-/tmp/face15_sim}
${CXX:-g++} -std=c++17 -O2 -Wall -Wno-unused-function -I"$HERE/stubs" -I"$HERE/../../firmware/elonman_body" "$HERE/sim.cpp" -o "$OUT"
echo "built $OUT"
