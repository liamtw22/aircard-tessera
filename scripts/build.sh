#!/bin/bash
# Builds the program and its small downloader for the AirCard, and packs them.   build.sh VERSION NOTE URL PROJECT      result: out/aircard-VERSION.tgz, out/latest
set -euo pipefail; cd "$(dirname "$0")/.."; B=${AIRCARD_BASE:-$PWD/work}; export AIRCARD_BASE=$B; V=$1 NOTE=$2 URL=$3 PROJECT=$4
Z=$(ls "$B"/venv/lib/python3*/site-packages/ziglang/zig); mkdir -p out; chmod +x zig-ar
bash fetch/build.sh "$Z" "$B/fetch-arm" "$B/fetch-pc"
"$B/venv/bin/python" build.py --version "$V" --url "$PROJECT"
P=$(ls -t "$B"/build-arm/.esphome/build/aircard/.pioenvs/*/program | head -n 1); cp "$P" out/tessera
CA=$("$B/venv/bin/python" -c 'import certifi; print(certifi.where())'); cp "$CA" "$B/ca.pem"
bash pack.sh "$V" "$NOTE" out/tessera "$B/fetch-arm" "$B/ca.pem" out "$URL" keys/update.pem
{ echo "version $V"; cat out/versions.new; } > out/versions.txt
