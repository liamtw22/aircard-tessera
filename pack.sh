#!/bin/bash
# Makes the package the AirCard installs and the notice it looks for.   pack.sh VERSION NOTE PROGRAM FETCH CA.pem OUT URL PUBLIC.pem
# scripts/sign.sh signs the notice afterwards.
set -euo pipefail; umask 022; cd "$(dirname "$0")"; V=$1 NOTE=$2 P=$3 F=$4 CA=$5 OUT=$6 URL=$7 PUB=$8
[[ $V =~ ^[0-9]{8}$ ]] || { echo "a version is YYMMDDNN"; exit 1; }
mkdir -p "$OUT"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir "$T/p"
install -m 755 "$P" "$T/p/tessera"; install -m 755 "$F" "$T/p/fetch"; install -m 755 device/update.sh "$T/p/update.sh"; install -m 644 "$CA" "$T/p/ca.pem"; echo "$V" > "$T/p/version"
printf 'URL=%s\nKEY=%s\n' "$URL" "$(openssl pkey -pubin -in "$PUB" -outform DER | tail -c 32 | base64 -w 0)" > "$T/p/update.conf"
( cd "$T/p"; sha256sum tessera fetch update.sh ca.pem version update.conf > files )
tar --sort=name --owner=0 --group=0 --numeric-owner --format=ustar --mtime=@0 -C "$T/p" -cf - . | gzip -9n > "$OUT/aircard-$V.tgz"
{ echo "$V $(sha256sum < "$OUT/aircard-$V.tgz" | cut -d' ' -f1) $(stat -c %s "$OUT/aircard-$V.tgz") aircard-$V.tgz"; echo "$NOTE" | tr -cd ' -~' | cut -c1-240; } > "$OUT/latest"
cat "$OUT/latest"
