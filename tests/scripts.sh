#!/bin/bash
# boot.sh and update.sh against made-up programs and a web server on this computer. killall, route, sync and mount are replaced, so nothing here
# is touched. usage: scripts.sh FETCH (for this computer) CA.pem     Every case runs at the same time; about 20 seconds.
set -u; R=$(cd "$(dirname "$0")/.." && pwd); FETCH=$(realpath "$1"); CA=$(realpath "$2"); W=$(mktemp -d); trap 'kill $WEB 2>/dev/null; rm -rf $W' EXIT
SH=dash; mkdir $W/bin $W/web; BAD=$W/bad; : > $BAD
for c in killall route sync mount; do printf '#!/bin/sh\nexit 1\n' > $W/bin/$c; done; chmod +x $W/bin/*; export PATH=$W/bin:$PATH
openssl genpkey -algorithm ed25519 -out $W/key 2>/dev/null; openssl pkey -in $W/key -pubout -out $W/pub; openssl genpkey -algorithm ed25519 -out $W/key2 2>/dev/null; openssl pkey -in $W/key2 -pubout -out $W/pub2
PORT=$((20000 + RANDOM % 20000)); ( cd $W/web; exec python3 -c 'import http.server as h, sys
h.SimpleHTTPRequestHandler.error_message_format = "x" * 200000  # GitHub has long error pages too
h.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), h.SimpleHTTPRequestHandler).serve_forever()' $PORT >/dev/null 2>&1 ) & WEB=$!
echo small > $W/small
GOOD='touch TMP/tessera.up; exec sleep 30'
prog() { printf '#!/bin/sh\necho "ran %s" >> %s/ran\n%s\n' "$2" "$3" "${1//TMP/$3\/tmp}"; }
pub() { mkdir -p $W/web/$1; prog "$3" "$2" $W/PLACE > $W/$1.prog; bash $R/pack.sh $2 "What is new in $2" $W/$1.prog $W/small $W/small $W/web/$1 http://127.0.0.1:$PORT/$1 $W/${5:-pub} > /dev/null
  SIGN_KEY=$(cat $W/${4:-key}) bash $R/scripts/sign.sh $W/web/$1/latest $W/${5:-pub} > /dev/null; }
pub good 26123102 "$GOOD"; pub crash 26123102 "exit 1"; pub mute 26123102 "exec sleep 30"; pub old 26123001 "$GOOD"; pub forged 26123102 "$GOOD" key2 pub2
cp -r $W/web/good $W/web/cut; truncate -s -100 $W/web/cut/*.tgz; cp -r $W/web/good $W/web/changed; printf x | dd of=$(ls $W/web/changed/*.tgz) bs=1 seek=500 conv=notrunc 2>/dev/null; mkdir $W/web/empty
cp -r $W/web/good $W/web/long; head -c 9000 /dev/zero >> $W/web/long/latest
new() { D=$W/$1; mkdir -p $D/tmp $D/t $D/s; touch $D/t/on; cp $FETCH $D/t/fetch; cp $CA $D/t/ca.pem; echo 26123101 > $D/t/version
  printf 'URL=http://127.0.0.1:%s/%s\nKEY=%s\n' $PORT ${2:-good} "$(openssl pkey -pubin -in $W/pub -outform DER | tail -c 32 | base64 -w 0)" > $D/t/update.conf
  for f in boot.sh update.sh; do sed "s#/tmp/#$D/tmp/#g; s#sleep 2\$#sleep 0.1#" $R/device/$f > $D/t/$f; done; prog "$GOOD" base $D > $D/t/tessera; chmod +x $D/t/tessera; }
slot() { mkdir -p $D/s/$1; prog "$3" $1 $D > $D/s/$1/tessera; chmod +x $D/s/$1/tessera; echo $2 > $D/s/$1/version; cp $D/t/update.sh $D/t/update.conf $D/t/fetch $D/t/ca.pem $D/s/$1/; }
boot() { TESSERA_DIR=$D/t TESSERA_STORE=$D/s TESSERA_MINUTE=1 timeout -k 1 ${1:-8} $SH $D/t/boot.sh; }
upd() { ( [ -f $D/tmp/tessera.pid ] || { sleep 60 > /dev/null 2>&1 & echo $! > $D/tmp/tessera.pid; }; TESSERA_DIR=$D/t TESSERA_STORE=$D/s TESSERA_HERE=${HERE:-$D/t} $SH ${HERE:-$D/t}/update.sh $1 2>&1 | tail -n 1 ); }
is() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "WRONG $1: '$2' instead of '$3'"; echo 1 >> $BAD; cat $D/tmp/boot.log 2>/dev/null | sed 's/^/      /'; fi; }
ran() { uniq < $D/ran 2>/dev/null | sed 's/ran //' | tr '\n' ' ' | sed 's/ $//'; }; s() { cat $D/t/$1 2>/dev/null; }
sleep 1
( new b1; boot 4; is "starts the copy put there over USB" "$(ran) $(s starts)" "base " ) &
( new b2; slot a 26123102 "$GOOD"; echo a > $D/t/slot; boot 4; is "starts the installed copy" "$(ran)" "a" ) &
( new b3; slot a 26123102 "exit 1"; slot b 26123101 "$GOOD"; echo a > $D/t/slot; boot 5; is "a crashing copy hands over to the other" "$(ran)" "a b" ) &
( new b4; slot a 26123102 "exit 1"; slot b 26123101 "exit 1"; echo a > $D/t/slot; boot 6; is "both crash: the USB copy" "$(ran)" "a b base" ) &
( new b5; slot a 26123102 "$GOOD"; slot b 26123101 "$GOOD"; echo a > $D/t/slot; echo 3 > $D/t/starts; boot 4; is "three hung starts: the other copy" "$(ran)" "b" ) &
( new b6; prog "exit 1" base $D > $D/t/tessera; boot 6; c=$?; is "everything fails: ends by itself" "$c $(ran)" "0 base" ) &
( new b7; echo a > $D/t/slot; boot 4; is "an empty section: the USB copy" "$(ran)" "base" ) &
( new t1; slot b 26123102 "$GOOD"; echo b > $D/t/next; boot 5; is "a good trial stays" "$(ran) $(s slot)$(s trying)$(s failed)" "b b" ) &
( new t2; slot a 26123101 "$GOOD"; slot b 26123102 "exit 1"; echo a > $D/t/slot; echo b > $D/t/next; boot 5; is "a crashing trial goes back at once" "$(ran) $(s slot) $(s failed)$(s trying)" "b a a 26123102" ) &
( new t3; slot a 26123101 "$GOOD"; slot b 26123102 "exec sleep 30"; echo a > $D/t/slot; echo b > $D/t/next; boot 15; is "a trial that never reaches Home Assistant goes back" "$(ran) $(s slot) $(s failed)" "b a a 26123102" ) &
( new t4; slot a 26123101 "$GOOD"; slot b 26123102 "$GOOD"; echo a > $D/t/slot; echo 26123102 > $D/t/trying; boot 4; is "power cut during a trial: the copy that worked" "$(ran) $(s slot) $(s failed)" "a a 26123102" ) &
( new u1; is "finds a new version" "$(upd check)" "Version 26123102 is available"; is "with its note" "$(sed -n 2p $D/tmp/update/offer)" "What is new in 26123102" ) &
( new u2 old; is "an older one is no update" "$(upd check)" "Up to date"; is "and is never installed" "$(upd install)" "Nothing newer than 26123101" ) &
( new u3 forged; is "refuses another key" "$(upd install)" "The notice is not signed with the right key"; is "and stores nothing" "$(ls $D/s)" "" ) &
( new u4 cut; is "refuses a short download" "$(upd install)" "The download does not match its checksum"; is "and leaves nothing behind" "$(ls $D/s)$(s next)" "" ) &
( new u5 changed; is "refuses a changed download" "$(upd install)" "The download does not match its checksum" ) &
( new u6 empty; is "says when nothing is there" "$(upd check)" "Cannot reach the updates: the server answered 404" ) &
( new u8 long; is "refuses a notice that is too long" "$(upd check)$(ls $D/tmp/update/offer 2>/dev/null)" "Cannot reach the updates: TooLarge" ) &
( new u7; slot a 26123101 "$GOOD"; echo a > $D/t/slot; HERE=$D/s/a; is "installs to the copy that is not running" "$(upd install)" "Version 26123102 is stored, restarting"; is "and asks for a trial" "$(s next) $(cat $D/s/b/version) $(cat $D/s/a/version)" "b 26123102 26123101" ) &
( new PLACE; boot 14 & sleep 3; HERE=; upd install > /dev/null; sleep 5; is "the whole way: installed, tried, kept" "$(s slot) $(cat $D/s/a/version)$(s trying)" "a 26123102"; wait ) &
wait %2 %3 %4 %5 %6 %7 %8 %9 %10 %11 %12 %13 %14 %15 %16 %17 %18 %19 %20 %21 2>/dev/null
[ -s $BAD ] && { echo "$(wc -l < $BAD) wrong"; exit 1; }; echo "all right"
