# Read by /etc/init.d/swiapplaunch.sh before it starts swiapp. Must never fail.
# "own" = our own start-up in place of swiapp (own.sh), at every boot. "sta" = swiapp, with Wi-Fi in client mode (only sets PATH).
# "own-once" and "sta-once" = this boot only; they are removed first, so a hang undoes itself.
# Start-up also calls that script with "stop", which must not use them up.
T=/mnt/userrw/tessera
if [ "$1" = start ]; then
  OWN=; if [ -f $T/own-once ]; then rm -f $T/own-once; sync; [ -f $T/own-once ] || OWN=yes; elif [ -f $T/own ]; then OWN=yes; fi
  if [ -n "$OWN" ] && [ -x $T/bin/keeper ] && [ -r $T/own.sh ]; then sh $T/own.sh; exit 0; fi
  if [ -f $T/sta-once ]; then rm -f $T/sta-once; sync; PATH=$T/bin:$PATH; export PATH
  elif [ -f $T/sta ]; then PATH=$T/bin:$PATH; export PATH; fi
fi
