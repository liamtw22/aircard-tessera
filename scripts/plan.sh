#!/bin/bash
# Compares out/versions.new with versions.txt (what the newest published version contains) and decides whether a build is needed.
# result: out/plan with build=yes|no, version=YYMMDDNN and note=what is new (one line that Home Assistant shows). "force" builds in any case.
# A new list of certificates or a release of Tessera that leaves the screen's program alone waits for the next build.
set -euo pipefail; cd "$(dirname "$0")/.."; touch versions.txt; mkdir -p out
old=$(sed -n 's/^version //p' versions.txt); [ -n "$old" ] || old=0; v=$(date -u +%y%m%d)01; [ "$v" -gt "$old" ] || v=$((old + 1))
val() { sed -n "s/^$2 //p" "$1"; }; note=; add() { note="$note${note:+. }$1"; }
one() { local o n; o=$(val versions.txt "$1"); n=$(val out/versions.new "$1"); [ "$o" = "$n" ] || add "$2 $n${o:+ (was $o)}"; }
one tessera Tessera; one esphome ESPHome; one zig "Compiler Zig"
[ "$(val versions.txt own)" = "$(val out/versions.new own)" ] || { s=$(git log -1 --format=%s -- board components device/update.sh fetch keys build.py material.py rail.py pack.sh 2>/dev/null || true); add "AirCard part: ${s:-changed}"; }
b=yes; [ -n "$note" ] || { b=no; note="Rebuilt without changes"; }; [ "${1:-}" = force ] && b=yes
note=$(echo "$note" | tr -cd ' -~' | cut -c1-240); printf 'build=%s\nversion=%s\nnote=%s\n' "$b" "$v" "$note" | tee out/plan
