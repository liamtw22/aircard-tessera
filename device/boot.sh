#!/bin/sh
# Started by /etc/init.d/startmhs.sh in place of AT&T's web page and screen while the file "on" exists.
# Runs Tessera and restarts it if it stops. There are up to three copies, and the next one takes over by itself:
#   $S/a and $S/b   installed by update.sh over Wi-Fi; "slot" names the one in use, "next" one that gets a single trial
#   $T/tessera      put there over USB; the last resort
# A copy is given up when it stops 4 times without ever running a full minute, or when 3 starts of the AirCard in a row
# never got through the first minute (a hang; counted in "starts"). A trial has to reach Home Assistant and look for
# updates by itself within 10 minutes, so that a version that could not be updated any more never stays.
# If every copy fails, Wi-Fi and ADB keep running for a repair over USB, and the next start tries again.
T=${TESSERA_DIR:-/mnt/userrw/tessera}; S=${TESSERA_STORE:-/mnt/hdata/tessera}; M=${TESSERA_MINUTE:-60}
export HOME=$T ESPHOME_PREFDIR=$T/prefs TESSERA_DIR=$T TESSERA_STORE=$S
say() { echo "$(cut -d' ' -f1 /proc/uptime) $*" >> /tmp/boot.log; }
keep() { echo "$2" > $T/$1.new && mv $T/$1.new $T/$1; sync; }  # a cut in the power leaves the old or the new file
off() { rm -f $T/starts; say "no screen program: $*"; exit 0; }
[ -d ${S%/*} ] && { grep -q " ${S%/*} " /proc/mounts || mount -o ro /dev/mtdblock19 ${S%/*} 2>/dev/null; }
SLOT=$(cat $T/slot 2>/dev/null); case "$SLOT" in a) OTHER=b ;; b) OTHER=a ;; *) SLOT=; OTHER= ;; esac
COPIES=; for c in $SLOT $OTHER; do [ -x $S/$c/tessera ] && COPIES="$COPIES $S/$c"; done
[ -x $T/tessera ] && COPIES="$COPIES $T"; [ -x $T/tessera.old ] && COPIES="$COPIES $T/tessera.old"
use() { set -- $COPIES; DIR=$1; }
drop() { set -- $COPIES; shift; COPIES=$*; [ -n "$COPIES" ] || off "$WHY"; use; say "the next copy, $DIR: $WHY"; }
[ -f $T/trying ] && { keep failed "$(cat $T/trying)"; rm -f $T/trying; say "the trial was cut off, back to the copy that worked"; }
N=$(cat $T/starts 2>/dev/null); case "$N" in ''|*[!0-9]*) N=0 ;; esac
WHY="nothing is installed"; [ -n "$COPIES" ] || off "$WHY"; use
WHY="the last $N starts never got through a minute"; n=$N; while [ $n -ge 3 ]; do drop; n=$((n - 3)); done
keep starts $((N + 1))
# swiapp starts the hotspot's address server about 33 s after power-on, even with the hotspot off: stop it then. swiapp can
# also start again much later, so this never stops looking; only the first two minutes are watched closely.
( n=0; while [ -d $T ]; do if [ $n -lt 24 ]; then sleep 5; n=$((n + 1)); else sleep 30; fi
  killall dnsmasq 2>/dev/null && say "stopped the hotspot's address server"
  # The mobile link comes up after Wi-Fi with a default route of its own. Tessera needs Wi-Fi only.
  route del default dev rmnet0 2>/dev/null && say "removed the mobile link's default route"; done ) > /dev/null 2>&1 &
# Wi-Fi, once swiapp has loaded its driver. Does not hold up the screen.
( sleep 12; [ -r $T/wifi.conf ] && sh $T/net.sh keep ) > /tmp/net.log 2>&1 &
# Watches one run: a trial is kept once it is up, and ended if it is not; any other run only has to last a minute.
watch() {
  if [ -z "$TRIAL" ]; then sleep $M; kill -0 $1 2>/dev/null && { rm -f $T/starts; sync; }; return; fi
  n=0; while [ $n -lt 10 ]; do sleep $M; n=$((n + 1)); kill -0 $1 2>/dev/null || return
    [ -f /tmp/tessera.up ] && { keep slot $TRIAL; rm -f $T/trying $T/failed $T/starts; sync; say "copy $TRIAL works and stays"; return; }; done
  say "copy $TRIAL did not reach Home Assistant or the updates in time"; kill $1; }
FAILS=0
while :; do
  TRIAL=$(cat $T/next 2>/dev/null); rm -f $T/next /tmp/tessera.up
  case "$TRIAL" in a|b) [ -x $S/$TRIAL/tessera ] || TRIAL= ;; *) TRIAL= ;; esac
  RUN=$DIR; [ -n "$TRIAL" ] && { RUN=$S/$TRIAL; keep trying "$(cat $RUN/version 2>/dev/null)"; say "trial of copy $TRIAL"; }
  PROGRAM=$RUN/tessera; [ -d $RUN ] || PROGRAM=$RUN
  [ -f /tmp/tessera.log ] && mv /tmp/tessera.log /tmp/tessera.old
  FROM=$(cut -d. -f1 /proc/uptime)
  TESSERA_SLOT=$TRIAL TESSERA_HERE=$RUN $PROGRAM > /tmp/tessera.log 2>&1 &
  PID=$!; echo $PID > /tmp/tessera.pid; say "Tessera started from $RUN, process $PID"
  watch $PID & WATCH=$!
  wait $PID; CODE=$?; RAN=$(( $(cut -d. -f1 /proc/uptime) - FROM )); kill $WATCH 2>/dev/null
  say "Tessera stopped with code $CODE after $RAN s"
  [ -f $T/on ] || off "switched off"
  if [ -n "$TRIAL" ]; then
    if [ "$(cat $T/slot 2>/dev/null)" = $TRIAL ] && [ ! -f $T/trying ]; then COPIES="$S/$TRIAL $COPIES"; use; FAILS=0
    else keep failed "$(cat $T/trying 2>/dev/null)"; rm -f $T/trying; say "copy $TRIAL did not work out, back to $DIR"; FAILS=0; fi
  elif [ $RAN -ge $M ] || [ -f $T/next ]; then FAILS=0; else FAILS=$((FAILS + 1)); fi
  WHY="Tessera failed $FAILS times in a row"; [ $FAILS -ge 4 ] && { drop; FAILS=0; }
  sleep 2
done
