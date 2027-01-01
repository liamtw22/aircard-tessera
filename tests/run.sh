#!/bin/bash
# All tests of a build, side by side.   run.sh VERSION      The AirCard's own program runs under qemu; its pages land in out/screens.
set -uo pipefail; cd "$(dirname "$0")/.."; B=${AIRCARD_BASE:-$PWD/work}; mkdir -p out/screens
bash tests/scripts.sh "$B/fetch-pc" "$B/ca.pem" > out/scripts.log 2>&1 & S=$!
( gcc -O1 -DKEEPER_TEST -o out/keeper-test tests/keeper.c keeper/keeper.c && out/keeper-test ) > out/keeper.log 2>&1 & C=$!
AIRCARD_BASE=$B RUNNER_ARM=qemu-arm-static "$B/venv/bin/python" tests/program.py out/tessera "$1" out/screens > out/program.log 2>&1 & P=$!
( set -e; T=$(mktemp -d); tar xzf "out/aircard-$1.tgz" -C "$T"; cd "$T"; sha256sum -c files; [ "$(cat version)" = "$1" ]; . ./update.conf; [ ${#KEY} = 44 ]
  [ "$(stat -c %s tessera)" -lt 5500000 ] || { echo "the program is too large for two copies"; exit 1; }
  qemu-arm-static ./fetch get https://github.com/robots.txt "$T/r" 100000 ca.pem && [ -s "$T/r" ] && echo "the downloader reaches GitHub" ) > out/package.log 2>&1 & K=$!
bad=0; for t in "$S scripts" "$C keeper" "$P program" "$K package"; do set -- $t; wait "$1" || bad=1; echo "== $2"; cat "out/$2.log"; done; exit $bad
