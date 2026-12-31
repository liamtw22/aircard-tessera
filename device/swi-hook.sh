# Read by /etc/init.d/swiapplaunch.sh before it starts swiapp. Must never fail: it only sets PATH.
# "sta" = client mode at every boot. "sta-once" = this boot only; it is removed first, so a hang undoes itself.
# Start-up also calls that script with "stop", which must not use up sta-once.
T=/mnt/userrw/tessera
if [ "$1" = start ]; then
  if [ -f $T/sta-once ]; then rm -f $T/sta-once; sync; PATH=$T/bin:$PATH; export PATH
  elif [ -f $T/sta ]; then PATH=$T/bin:$PATH; export PATH; fi
fi
