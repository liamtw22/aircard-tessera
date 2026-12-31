#!/bin/sh
# Trial run: put Tessera on the screen in place of AT&T's, and put AT&T's back if it stops. Nothing survives a restart.
# Usage: try.sh [seconds]   (0 or nothing = until stopped)
D=${TESSERA_DIR:-/mnt/userrw/tessera}
export HOME=$D ESPHOME_PREFDIR=$D/prefs
LOOP=$(ps | grep '/usr/sbin/restartGui' | grep -v grep | awk '{print $1}')
[ -n "$LOOP" ] && kill $LOOP            # first, or it starts Gui again
killall Gui 2>/dev/null
sleep 1
$D/tessera > /tmp/tessera.log 2>&1 &
PID=$!
echo $PID > /tmp/tessera.pid
if [ "${1:-0}" -gt 0 ]; then sleep $1; kill $PID; fi
wait $PID
echo "stopped with code $?" >> /tmp/tessera.log
export SIERRA_WEBROOT=/mnt/hdata BGIMAGE=/mnt/hdata/lcd/images/guibg.png LCD_RSRC=/lcd/index.html
/usr/sbin/restartGui > /dev/null 2>&1 &
