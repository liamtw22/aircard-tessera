#!/bin/bash
# The first install over USB. Afterwards new versions arrive over Wi-Fi.   install.sh PACKAGE.tgz [ADB-SERIAL]
# Takes a package made by pack.sh. It is stored and checked in /mnt/hdata/tessera/a and becomes the copy in use; only then the copy of last resort in
# /mnt/userrw/tessera and the start scripts are replaced, so there is a working program at every moment. Restart the AirCard afterwards.
set -euo pipefail; export MSYS_NO_PATHCONV=1; P=$1; S=${2:-0123456789ABCDEF}; D=$(cd "$(dirname "$0")/../device" && pwd); T=/mnt/userrw/tessera H=/mnt/hdata/tessera
W=$(mktemp -d); trap 'c=$?; rm -rf "$W"; [ $c = 0 ] || echo "The install stopped. Run it again; the AirCard keeps a working copy."' EXIT; mkdir "$W/f" "$W/s"
tar xz -C "$W/f" < "$P"; ( cd "$W/f"; sha256sum -c files > /dev/null ); cp "$D"/{boot.sh,net.sh,dhcp.script,swi-hook.sh} "$W/s/"
win() { if command -v cygpath > /dev/null; then cygpath -m "$1"; else echo "$1"; fi; }; sh() { timeout 90 adb -s "$S" shell "$1" | tr -d '\r'; }
put() { local o; o=$(timeout 120 adb -s "$S" push "$(win "$1")" "$2" 2>&1) || { echo "${1##*/}: $o"; exit 1; }
  [ "$(sh "sha256sum < $2" | cut -d' ' -f1)" = "$(sha256sum < "$1" | cut -d' ' -f1)" ] || { echo "${1##*/} did not arrive intact"; exit 1; }; }
[ "$(sh "[ -f $T/on ] && echo yes")" = yes ] || { echo "Tessera is not set up on this AirCard yet (README.md)"; exit 1; }
sh "rm -f $T/*.new; mount -o remount,rw /mnt/hdata; rm -rf $H/new $H/b; mkdir -p $H/new; sync"
for f in "$W"/f/*; do put "$f" "$H/new/${f##*/}"; done
[ "$(sh "cd $H/new && chmod 755 tessera fetch update.sh && sha256sum -c files > /dev/null 2>&1 && rm -rf $H/a && mv $H/new $H/a && echo a > $T/slot && rm -f $T/next $T/trying $T/failed && sync && echo yes")" = yes ] || { echo "the new copy could not be put in place"; exit 1; }
for f in "$W"/s/*; do put "$f" "$T/${f##*/}.new"; done
[ "$(sh "cd $T; for f in boot.sh net.sh dhcp.script swi-hook.sh; do chmod 755 \$f.new; mv \$f.new \$f; done; rm -f tessera tessera.old fetch update.sh ca.pem version update.conf starts; sync
cp -p $H/a/tessera $H/a/fetch $H/a/update.sh $H/a/ca.pem $H/a/version $H/a/update.conf $T/ && sha256sum -c $H/a/files > /dev/null 2>&1 && sync && echo yes")" = yes ] || { echo "the copy of last resort is not right"; exit 1; }
sh "mount -o remount,ro /mnt/hdata 2>/dev/null; sync; ls -la $T $H/a; df -k $T /mnt/hdata | tail -n 2"; echo "Version $(cat "$W/f/version") is installed. Restart the AirCard to use it."
