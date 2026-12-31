#!/bin/bash
# Gets the newest release of Tessera, the ESPHome version it asks for and the compiler into work/, and writes what that is to out/versions.new.
set -euo pipefail; cd "$(dirname "$0")/.."; mkdir -p out work; B=${AIRCARD_BASE:-$PWD/work}
G=https://github.com/MaxGramser/homeassistant_espscreen.git; ZIG=0.17.1
TAG=$(git ls-remote --tags --refs $G 'screens-v*' | sed 's#.*refs/tags/##' | sort -V | tail -n 1); [[ $TAG =~ ^screens-v[0-9.]+$ ]] || { echo "no release of Tessera found"; exit 1; }
rm -rf "$B/tessera"; git -c advice.detachedHead=false clone -q --depth 1 --filter=blob:none --no-checkout --branch "$TAG" $G "$B/tessera"
git -C "$B/tessera" sparse-checkout set --no-cone /components/ /packages/ /fonts/ /tools/ /checkout/ /catalogue/ /boards.yaml /LICENSE /NOTICE '/screen_manager/app/*.json' '/screen_manager/app/*.py' /screen_manager/config.yaml /screen_manager/translations/
git -C "$B/tessera" -c advice.detachedHead=false checkout -q "$TAG"
C=$B/tessera/packages/core.yaml; FW=$(sed -n 's/^ *SCREEN_FIRMWARE_VERSION: "\([0-9.]*\)".*/\1/p' "$C" | head -n 1); ESP=$(sed -n 's/^ *min_version: *\([0-9.]*\).*/\1/p' "$C" | head -n 1)
[ -n "$FW" ] && [ -n "$ESP" ] || { echo "Tessera changed shape: its version or that of ESPHome is not in packages/core.yaml"; exit 1; }
[ -x "$B/venv/bin/python" ] || python3 -m venv "$B/venv"
"$B/venv/bin/pip" install -q --disable-pip-version-check --upgrade "esphome==$ESP" "ziglang==$ZIG" certifi pillow
{ echo "tessera $FW"; echo "esphome $ESP"; echo "zig $ZIG"; echo "certificates $("$B/venv/bin/python" -c 'import certifi; print(certifi.__version__)')"; echo "release $TAG"
  echo "own $(git ls-files -s board components device/update.sh fetch keys build.py material.py rail.py pack.sh zig-ar scripts/prepare.sh scripts/build.sh | sha256sum | cut -c1-16)"; } | tee out/versions.new
