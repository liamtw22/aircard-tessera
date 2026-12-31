#!/bin/bash
# Signs the notice that AirCards look for.   SIGN_KEY="<content of the private key file>" sign.sh NOTICE PUBLIC.pem      result: NOTICE.sig
# ed25519, in base64. A key that does not belong to PUBLIC.pem stops it.
set -euo pipefail; N=$1 PUB=$2; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; rm -f "$N.sig"
( umask 077; printf '%s\n' "${SIGN_KEY:?the signing key is missing}" | tr -d '\r' > "$T/key" )
openssl pkeyutl -sign -rawin -inkey "$T/key" -in "$N" -out "$T/sig"
openssl pkeyutl -verify -rawin -pubin -inkey "$PUB" -in "$N" -sigfile "$T/sig" > /dev/null || { echo "the key does not belong to $PUB"; exit 1; }
{ base64 -w 0 "$T/sig"; echo; } > "$N.sig"; cat "$N" "$N.sig"
