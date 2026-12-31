#!/bin/bash
# fetch for the AirCard and for this computer (the tests use that one).   build.sh ZIG OUT-ARM OUT-PC
set -euo pipefail; cd "$(dirname "$0")"
"$1" build-exe fetch.zig -lc -target arm-linux-musleabihf -mcpu=cortex_a5 -O ReleaseSmall -fstrip -femit-bin="$2"
"$1" build-exe fetch.zig -lc -target x86_64-linux-musl -O ReleaseSmall -fstrip -femit-bin="$3"
rm -f "$2".o "$3".o
