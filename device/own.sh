# Takes the place of AT&T's swiapp at start-up: charging, power saving, the Wi-Fi driver and the cable. Called by swi-hook.sh.
# Undo: remove the file "own" beside this one and restart; swiapp is then started as before.
T=${TESSERA_DIR:-/mnt/userrw/tessera}
say() { echo "$(cut -d' ' -f1 /proc/uptime) $*" >> /tmp/own.log; }
set_to() { [ -e $2 ] || { say "missing: $2"; return; }; echo "$1" > $2 2>/dev/null || say "refused: $1 in $2"; }
say "start"
# 1. Charging comes first and is never without a keeper for longer than 2 seconds.
( while [ -x $T/bin/keeper ]; do $T/bin/keeper; echo "$(cut -d' ' -f1 /proc/uptime) keeper stopped with code $?"; sleep 2; done ) > /tmp/keeper.log 2>&1 < /dev/null &
# 2. Lets the processor sleep between tasks, as swiapp did.
for m in power_collapse standalone_power_collapse; do for w in idle suspend; do set_to 1 /sys/module/pm_8x60/modes/cpu0/$m/${w}_enabled; done; done
# 3. The cable: straight to ADB, the state AT&T's software reaches after the virtual CD is ejected.
( U=/sys/class/android_usb/android0; n=0; while ! pidof adbd > /dev/null && [ $n -lt 20 ]; do sleep 1; n=$((n + 1)); done
  set_to 0 $U/enable; set_to 9053 $U/idProduct; set_to diag $U/f_diag/clients; set_to smd $U/f_serial/transports; set_to smd,bam2bam $U/f_rmnet/transports; set_to diag,serial,rmnet,adb $U/functions; set_to 1 $U/enable
  say "cable: $(cat $U/idProduct) $(cat $U/functions)" ) < /dev/null > /dev/null 2>&1 &
# 4. The Wi-Fi driver, as a client. Its chip is only found while the slot is being watched.
( S=/sys/devices/platform/msm_sdcc.2/polling; set_to 1 $S; n=0
  /sbin/modprobe ar6000 refClock=26000000 targetconf=router devmode=sta; R=$?
  while [ ! -d /sys/class/net/eth0 ] && [ $n -lt 30 ]; do sleep 1; n=$((n + 1)); done
  say "Wi-Fi driver: code $R, network port $([ -d /sys/class/net/eth0 ] && echo there || echo missing) after $n s"; sleep 3; set_to 0 $S ) < /dev/null > /dev/null 2>&1 &
# 5. AT&T's helpers for the mobile link have nothing to do without a SIM. A file "sim" keeps them.
[ -f $T/sim ] || ( sleep 5; for p in netmgrd atfwd_daemon qmuxd diagrebootapp; do killall $p 2>/dev/null && say "stopped $p"; done ) < /dev/null > /dev/null 2>&1 &
