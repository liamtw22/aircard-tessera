"""Copies flash sections exactly as they are on the chip (2112 bytes a page, with the error correction bytes), so that they can be
written back with nandraw. Read-only on the AirCard.   python backup_raw.py FOLDER [section names; default: all but the big file ones]"""
import gzip, hashlib, os, pathlib, socket, subprocess, sys, time
SERIAL, PORT = '0123456789ABCDEF', 5602
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); only = sys.argv[2:]
env = dict(os.environ, MSYS_NO_PATHCONV='1')
def adb(*a, **k): return subprocess.run(['adb', '-s', SERIAL, *a], capture_output=True, text=True, env=env, timeout=120, **k).stdout.replace('\r', '')
adb('push', str(pathlib.Path(__file__).with_name('nandraw')), '/tmp/nandraw'); adb('shell', 'chmod 755 /tmp/nandraw'); adb('forward', f'tcp:{PORT}', f'tcp:{PORT}')
for row in adb('shell', 'cat /proc/mtd').splitlines():
    if not row.startswith('mtd'): continue
    dev, size, _, name = row.split(); dev = dev.rstrip(':'); name = name.strip('"'); blocks = int(size, 16) >> 17; want = blocks * 2112 * 64
    if name not in only if only else name in ('swifota', 'userdata', 'hdata', 'USERRW', 'SWOC', 'CACHE'): continue
    p = subprocess.Popen(['adb', '-s', SERIAL, 'shell', f'/tmp/nandraw read /dev/{dev} 0 {blocks} 2>/tmp/err | nc -l -p {PORT}'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    data = b''
    for _ in range(25):
        try:
            with socket.create_connection(('127.0.0.1', PORT)) as s:
                s.settimeout(30); parts = []
                while b := s.recv(1 << 18): parts.append(b)
            data = b''.join(parts)
        except OSError: pass
        if data: break
        time.sleep(.3)
    try: p.wait(5)
    except subprocess.TimeoutExpired: p.kill()
    with gzip.open(out / f'{dev}-{name}.raw.gz', 'wb', compresslevel=1) as f: f.write(data)
    print(f'{dev:6} {name:14} {blocks:4} blocks {hashlib.md5(data).hexdigest()} {"complete" if len(data) == want else "SHORT %d of %d" % (len(data), want)} {adb("shell", "cat /tmp/err").strip()[:200]}', flush=True)
