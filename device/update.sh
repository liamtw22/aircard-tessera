#!/bin/sh
# Looks for a new version and installs it. Tessera runs this: every hour "check", and "install" after a click in Home Assistant.
#   update.sh check      writes what is on offer to $W/offer: version, sha256, bytes, file name, then a line about what is new
#   update.sh install    downloads that to the copy that is not running, checks it, and has boot.sh give it one trial
# A version counts only with a signature made by the key in update.conf, and only if it is newer than the running one.
# The last line it prints is meant for people.
T=${TESSERA_DIR:-/mnt/userrw/tessera}; S=${TESSERA_STORE:-/mnt/hdata/tessera}; H=${TESSERA_HERE:-$(dirname "$0")}
W=/tmp/update; D=${0%/*}; . $D/update.conf; mkdir -p $W
stop() { echo "$*"; rm -rf $W/try; [ -n "$RW" ] && { rm -rf $S/new; ro; }; rm -f $W/busy; exit 1; }
rw() { mount -o remount,rw ${S%/*} 2>/dev/null; RW=1; }; ro() { sync; mount -o remount,ro ${S%/*} 2>/dev/null; RW=; }
if [ -f $W/busy ] && kill -0 "$(cat $W/busy)" 2>/dev/null; then echo "Already at work"; exit 1; fi; echo $$ > $W/busy
offer() {
  mkdir -p $W/try; for f in latest latest.sig; do $D/fetch get $URL/$f $W/try/$f 4096 $D/ca.pem 2> $W/error || stop "Cannot reach the updates: $(tail -n 1 $W/error)"; done
  $D/fetch verify $KEY $W/try/latest $W/try/latest.sig 2>/dev/null || stop "The notice is not signed with the right key"
  read V SUM BYTES FILE < $W/try/latest
  case "$V" in ''|*[!0-9]*) stop "The notice is not readable" ;; esac; case "$BYTES" in ''|*[!0-9]*) stop "The notice is not readable" ;; esac
  [ ${#V} = 8 ] && [ ${#SUM} = 64 ] && [ "$FILE" = aircard-$V.tgz ] && [ $BYTES -le 8000000 ] || stop "The notice is not readable"
  mv $W/try/latest $W/offer; rm -rf $W/try; }
RUNS=$(cat $H/version 2>/dev/null); case "$RUNS" in ''|*[!0-9]*) RUNS=0 ;; esac
case "$1" in
check) offer; [ $V -gt $RUNS ] && echo "Version $V is available" || echo "Up to date" ;;
install)
  offer; [ $V -gt $RUNS ] || stop "Nothing newer than $RUNS"
  case "$H" in $S/a) TO=b ;; *) TO=a ;; esac
  rw; rm -rf $S/new $S/$TO; mkdir -p $S/new || stop "The storage cannot be written"
  [ "$(df -k ${S%/*} | awk 'END {print $(NF-2)}')" -gt $((BYTES / 1024 + 6000)) ] || stop "Not enough free storage"
  $D/fetch get $URL/$FILE $S/new/package $BYTES $D/ca.pem 2> $W/error || stop "The download failed: $(tail -n 1 $W/error)"
  [ "$(sha256sum < $S/new/package | cut -d' ' -f1)" = $SUM ] || stop "The download does not match its checksum"
  tar xzf $S/new/package -C $S/new || stop "The package cannot be unpacked"; rm $S/new/package
  sync; echo 3 > /proc/sys/vm/drop_caches 2>/dev/null  # so the check reads what is really stored
  ( cd $S/new && sha256sum -c files > /dev/null 2>&1 ) && [ -x $S/new/tessera ] && [ "$(cat $S/new/version)" = $V ] || stop "The stored copy is not right"
  mv $S/new $S/$TO || stop "The storage cannot be written"; ro
  echo $TO > $T/next.new && mv $T/next.new $T/next; sync; rm -f $W/busy; echo "Version $V is stored, restarting"
  kill "$(cat /tmp/tessera.pid)"; exit 0 ;;
*) grep '^#   ' "$0"; rm -f $W/busy; exit 2 ;;
esac
rm -f $W/busy
