#!/bin/sh
# Join the Wi-Fi network in wifi.conf as a client and get an address. Prints the outcome in one line.
# "net.sh keep" (at boot) tries again every 30 s until it has joined; wpa_supplicant and udhcpc then keep it up.
# Wi-Fi power saving sometimes starts in a state that loses most packets, with a strong signal. Off and on again cures
# it, so "keep" does that after joining and whenever the router misses more than 1 of 4 pings. It stays on otherwise, for the battery.
T=/mnt/userrw/tessera; I=eth0
fresh() { iwconfig $I power off; sleep 1; iwconfig $I power on; }
router() { route -n | awk -v i=$I '$1 == "0.0.0.0" && $8 == i {print $2; exit}'; }
answers() { [ "$(ping -c 4 -W 2 "$(router)" 2>/dev/null | grep -c "bytes from")" -ge 3 ]; }  # the bad state lets some through
if [ "$1" = keep ]; then
  until sh $0; do sleep 30; done
  fresh; quiet=0
  while sleep 60; do
    if answers; then
      [ $quiet = 0 ] || echo "$(cut -d' ' -f1 /proc/uptime) router answers well again"; quiet=0
    else
      [ $quiet = 1 ] || echo "$(cut -d' ' -f1 /proc/uptime) router answers badly, resetting power saving"; quiet=1; fresh
    fi
  done
fi
[ -r $T/wifi.conf ] || { echo "No Wi-Fi network saved yet"; exit 1; }
[ "$(cat /sys/module/ar6000/parameters/devmode 2>/dev/null)" = sta ] || { echo "Wi-Fi is not in client mode; restart the AirCard with the sta flag set"; exit 1; }
[ -f /tmp/wpa.pid ] && kill $(cat /tmp/wpa.pid) 2>/dev/null
[ -f /tmp/dhcp.pid ] && kill $(cat /tmp/dhcp.pid) 2>/dev/null
# The mobile link sits on 192.168.1.x with a default route, which would swallow the home network's traffic.
ifconfig rmnet0 0.0.0.0 2>/dev/null
ifconfig $I up; mkdir -p /var/run/wpa_supplicant
# Our own wpa_supplicant first, then AT&T's from 2011, each for 20 seconds.
IN=; for TRY in "$T/wifi wext" "/usr/sbin ar6003" "/usr/sbin wext"; do
  P=${TRY% *}; D=${TRY#* }; [ -x $P/wpa_supplicant ] || continue
  $P/wpa_supplicant -B -D$D -i$I -c$T/wifi.conf -P/tmp/wpa.pid > /tmp/wpa.log 2>&1 || continue
  N=0; while [ $N -lt 20 ]; do
    $P/wpa_cli -i$I status 2>/dev/null | grep -q "wpa_state=COMPLETED" && { IN=yes; break 2; }; sleep 1; N=$((N+1)); done
  WHY=$($P/wpa_cli -i$I status 2>/dev/null | grep wpa_state); kill $(cat /tmp/wpa.pid) 2>/dev/null; sleep 1
done
[ -n "$IN" ] || { echo "Did not join: $WHY. Check the name and password."; exit 1; }
udhcpc -i $I -s $T/dhcp.script -p /tmp/dhcp.pid -b -t 8 -T 2 > /tmp/dhcp.log 2>&1
A=$(ifconfig $I | sed -n 's/.*inet addr:\([0-9.]*\).*/\1/p')
[ -n "$A" ] && echo "Joined with $P/wpa_supplicant ($D), address $A" || { echo "Joined, but the network gave no address"; exit 1; }
