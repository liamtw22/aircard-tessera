"""What the modem does to the LED every five seconds, as measured on the AirCard, and how many ms each write stood.

    blink.py REGISTER_FILE LOG

SIGUSR1 moves its rhythm by 230 ms, as hours of two clocks that do not run quite alike would.

A process of its own: beside the rest of program.py it measured its own delays."""
import os
import signal
import sys
import time

led, out = os.open(sys.argv[1], os.O_RDWR), open(sys.argv[2], 'a', buffering=1)
start, n, moved = time.monotonic(), 0, []
signal.signal(signal.SIGUSR1, lambda *_: moved.append(0.23))
while True:
    for i, (value, at) in enumerate(((b'0xbd', 0), (b'0xbc', 0.5), (b'0xbc', 1))):
        time.sleep(max(0, start + 5 * n + at - time.monotonic()))
        os.pwrite(led, value + b'\n', 0)
        begin = time.monotonic()
        # Nothing in it: the program has emptied the file and is about to write.
        while os.pread(led, 8, 0)[:4].lower() in (value, b'') and time.monotonic() < begin + 0.45:
            time.sleep(0.0003)
        out.write(f'{i} {(time.monotonic() - begin) * 1000:.1f}\n')
    n += 1
    while moved:
        start += moved.pop()
