"""Start a built program without an AirCard, connect as Home Assistant does, and look at what it draws.

    program.py PROGRAM VERSION OUT_FOLDER       RUNNER_ARM=qemu-arm-static for the AirCard's own program

A frame buffer, a touch panel, keys and a light are plain files. The update script is a stand-in that offers a newer
version, so the whole path from the update in Home Assistant to the script is tried as well. So are swiapp's data (dx),
the modem's command line and the power chip's LED register, which the modem overwrites every 5 seconds."""
import asyncio
import json
import os
from pathlib import Path
import pty
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tty

HERE = Path(__file__).resolve().parent
PROGRAM, VERSION, OUT = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve()
NEWER = str(int(VERSION) + 1)
sys.argv[1:] = ['-', str(OUT)]
sys.path.insert(0, str(HERE.parent / 'tools'))
import preview  # noqa: E402
from aioesphomeapi import APIClient, UpdateCommand, UpdateInfo, UpdateState  # noqa: E402
from PIL import Image  # noqa: E402

LAYOUT = {'title': 'Test', 'bar': [], 'pages': [
    {'title': 'One', 'icon': None, 'tiles': [
        {'entity': 'light.lamp', 'name': 'Lamp', 'slot': 0, 'state': 'on', 'a': {'brightness': 200, 'supported_color_modes': ['brightness']}},
        {'entity': 'binary_sensor.door', 'name': 'Door', 'slot': 1, 'state': 'on', 'a': {'device_class': 'door'}},
        {'entity': 'sensor.outside', 'name': 'Outside', 'slot': 2, 'state': '21.5', 'a': {'unit_of_measurement': '°C', 'device_class': 'temperature'}},
        {'entity': 'binary_sensor.leak', 'name': 'Leak', 'slot': 3, 'state': 'on', 'a': {'device_class': 'moisture'}}]},
    {'title': 'Two', 'icon': None, 'tiles': [{'entity': 'switch.fan', 'name': 'Fan', 'slot': 0, 'state': 'off'}]}]}
SCRIPT = '''case $1 in
check) sleep 1; mkdir -p /tmp/update; printf '%s 0 1000 file\\nWhat is new\\n' NEWER > /tmp/update/offer; echo "Version NEWER is available" ;;
install) sleep 2; echo "The download failed: Test"; exit 1 ;;
esac
'''
DX = """case $1 in
battery) printf ' [BatStatus] - Charging\\n [BatFault] - NoErrors\\n [BatAvgCurr] - 120\\n [BatChgSrc] - USB\\n [BatState] - Normal\\n [BatPercent] - 100\\n [BatTemp] - 23\\n [BatTempState] - Normal\\n [BatVoltage] - 4100\\n [BatPercentInt] - 87\\n' ;;
board) printf ' [UsbChgType] - Wall\\n [Adc] - 0\\n' ;;
wwan) printf ' [NwService] - Limited\\n [LteSignalRsrp] - -101\\n [Connect] - \\n' ;;
general.DeviceTemperature) echo 24 ;;
esac
"""
FAKES = {'dx': DX, 'timeout': 'shift 2; exec "$@"\n', 'dmesg': 'echo "[    0.09] pm8018_probe: PMIC Restart Reason: Triggered from KPD (power key press)"\n'}
passed = []


def check(what, good, detail=''):
    print(('ok    ' if good else 'WRONG ') + what + (f': {detail}' if not good else ''), flush=True)
    passed.append(bool(good))


async def updates():
    client = APIClient('127.0.0.1', 6053, None)
    await client.connect(login=True)
    entities, _ = await client.list_entities_services()
    entity = next((e for e in entities if isinstance(e, UpdateInfo)), None)
    check('Home Assistant sees an update entity', entity is not None)
    seen = []
    client.subscribe_states(lambda s: seen.append((time.monotonic(), s)) if isinstance(s, UpdateState) else None)

    async def until(test, seconds):
        for _ in range(seconds * 5):
            if seen and test(seen[-1][1]):
                return True
            await asyncio.sleep(0.2)
        return False
    last = lambda: seen[-1][1] if seen else None
    client.update_command(entity.key, UpdateCommand.CHECK)
    check('it offers the newer version', await until(lambda s: s.latest_version == NEWER, 20), last())
    check('and knows its own', last() and last().current_version == VERSION, last())
    check('with the note', last() and last().release_summary == 'What is new', last())
    for _ in range(30):
        if Path('/tmp/tessera.up').exists():
            break
        await asyncio.sleep(0.2)
    check('it reports that it is up', Path('/tmp/tessera.up').exists())
    client.update_command(entity.key, UpdateCommand.CHECK)
    client.update_command(entity.key, UpdateCommand.INSTALL)  # while a look is under way, which must not lose the click
    check('a click starts the install', await until(lambda s: s.in_progress, 10), last())
    check('and a failed one is explained', await until(lambda s: not s.in_progress and s.release_summary.startswith('Not installed. The download failed: Test.'), 20), last())
    await client.disconnect()


class Modem:
    """Answers commands on a terminal, and blinks the LED as the real one does."""
    def __init__(self, home):
        self.led, self.radio, self.asked = home / 'led', '1', []
        self.led.mkdir()
        (self.led / 'addr').write_text('0x000\n')
        (self.led / 'data').write_text('0xbc\n')
        self.near, far = pty.openpty()
        tty.setraw(far)
        self.port = os.ttyname(far)
        self.run = True
        # A process of its own: beside everything else in this one it measured its own delays.
        self.log = home / 'blinks'
        self.log.write_text('')
        self.blink = subprocess.Popen([sys.executable, str(HERE / 'blink.py'), str(self.led / 'data'), str(self.log)])
        threading.Thread(target=self.answer, daemon=True).start()

    def answer(self):
        line = b''
        while self.run:
            line += os.read(self.near, 64)
            while b'\r' in line:
                command, line = line.split(b'\r', 1)
                command = command.decode()
                self.asked.append(command)
                if command.startswith('AT+CFUN='):
                    self.radio = command[8:]
                says = {'AT+CFUN?': f'+CFUN: {self.radio}\r\n\r\nOK', 'AT+CPIN?': '+CME ERROR: SIM not inserted'}.get(command, 'OK')
                os.write(self.near, f'{command}\r\r\n{says}\r\n'.encode())

    def stood(self):
        return [(int(i), float(t)) for i, t in (line.split() for line in self.log.read_text().splitlines())]

    def value(self):
        try:
            return int((self.led / 'data').read_text() or '-1', 16)
        except ValueError:  # between the emptying and the writing of a file, which a register does not have
            return -1


async def hardware(home, modem):
    client = APIClient('127.0.0.1', 6053, None)
    await client.connect(login=True)
    entities, _ = await client.list_entities_services()
    names, states = {e.name: e for e in entities}, {}
    client.subscribe_states(lambda s: states.__setitem__(s.key, s))

    async def until(test, seconds):
        for _ in range(int(seconds * 20)):
            try:
                if test():
                    return True
            except KeyError:
                pass
            await asyncio.sleep(0.05)
        return False

    def state(name):
        s = states[names[name].key]
        return None if getattr(s, 'missing_state', False) else s.state
    for name, wanted in {'Battery': 87, 'Battery voltage': 4.1, 'Battery current': 120, 'Battery temperature': 23, 'Device temperature': 24,
                         'Charging': True, 'Plugged in': True, 'Battery problem': False, 'Power source': 'Charger',
                         'Restart reason': 'Power button', 'SIM card': 'No card', 'Mobile service': 'Limited', 'Mobile signal': -101,
                         'Mobile radio': True}.items():
        good = await until(lambda: abs(state(name) - wanted) < 0.01 if isinstance(wanted, float) else state(name) == wanted, 65)
        check(f'{name} is {wanted}', good, states.get(names[name].key) if name in names else 'no such entity')
    client.switch_command(names['Mobile radio'].key, False)
    check('the mobile radio goes off', await until(lambda: state('Mobile radio') is False and 'AT+CFUN=4' in modem.asked, 8), modem.asked[-4:])

    led = names['LED'].key
    client.light_command(led, state=True, brightness=0.5)
    check('the LED lights at half strength', await until(lambda: modem.value() == 0xAD, 1), hex(modem.value()))
    start = len(modem.stood())
    await until(lambda: len(modem.stood()) >= start + 21, 38)
    late = [sorted(t for i, t in modem.stood()[start + 3:] if i == n) for n in range(3)]
    # Each of the modem's three writes by itself. A busy computer delays single ones; unanswered they stand for 500 ms.
    # On the AirCard 26 writes in a row stood for 0.4 to 2.6 ms. A computer that runs this test beside others is late now and
    # then; one that does not know the modem's rhythm is about 65 ms late every time.
    check('and stays so while the modem blinks', all(t and t[(len(t) - 1) // 2] <= 40 and t[-1] <= 200 for t in late), late)
    client.light_command(led, state=False)
    check('it goes off', await until(lambda: modem.value() == 0xA0, 1), hex(modem.value()))
    named = {(modem.led / 'addr').read_text().strip() for _ in range(200)} - {''}  # empty while the program writes it
    check('no other register was named', named == {'0x051'}, named)

    light = lambda: int((home / 'light').read_text() or '-1')

    def key(down):
        with open(home / 'keys', 'ab') as f:
            f.write(struct.pack('=IIHHi' if preview.ARM else 'LLHHi', 0, 0, 1, 116, int(down)))

    async def press(seconds):
        key(True)
        await asyncio.sleep(seconds)
        key(False)
    lit = light()
    for n in range(3):
        await press(0.15)
        check(f'press {2 * n + 1} switches the screen off', await until(lambda: light() == 0, 3), light())
        await asyncio.sleep(0.5)
        check('and it stays off', light() == 0, light())
        await press(0.15)
        check(f'press {2 * n + 2} switches it on', await until(lambda: light() == lit, 2), light())
        await asyncio.sleep(0.5)
        check('and it stays on', light() == lit, light())
    # AT&T's program has a screen timeout of its own. It starts when the cable goes in or out, and ends with the light out
    # and the touch panel asleep.
    (home / 'light').write_text('0\n')
    (home / 'panel').write_text('1\n')
    check("after AT&T's own screen timeout the light is back", await until(lambda: light() == lit, 1), light())
    check('and the touch panel is awake', await until(lambda: (home / 'panel').read_text().strip() == '0', 1), (home / 'panel').read_text())
    await press(0.15)
    await until(lambda: light() == 0, 3)
    await asyncio.sleep(1)  # until it has gone dark by itself
    (home / 'light').write_text('255\n')
    check('and it does not light a screen that is off', await until(lambda: light() == 0, 1), light())
    await press(0.15)
    await until(lambda: light() == lit, 2)
    await press(2.5)
    await asyncio.sleep(0.6)
    check('held for a moment it only asks', not (home / 'off').exists() and light() == lit, light())
    await press(0.15)
    check('a click after that still works', await until(lambda: light() == 0, 3), light())
    key(True)
    check('held it switches the AirCard off', await until(lambda: (home / 'off').exists(), 8))
    key(False)
    await client.disconnect()


async def main():
    # In memory: on a disk its pauses count as the program's, and a tap lost to one leaves the calibration standing.
    with tempfile.TemporaryDirectory(dir='/dev/shm' if os.path.isdir('/dev/shm') else None) as home:
        home = Path(home)
        frame = home / 'fb'
        frame.write_bytes(bytes(preview.W * preview.H * 2))
        for name in ('touch', 'keys', 'light'):
            (home / name).write_bytes(b'')
        (home / 'update.sh').write_text(SCRIPT.replace('NEWER', NEWER))
        (home / 'bin').mkdir()
        for name, script in FAKES.items():
            (home / 'bin' / name).write_text('#!/bin/sh\n' + script)
            (home / 'bin' / name).chmod(0o755)
        modem = Modem(home)
        for old in ('/tmp/tessera.up', '/tmp/update/offer'):
            Path(old).unlink(missing_ok=True)
        env = dict(os.environ, HOME=str(home), ESPHOME_PREFDIR=str(home / 'prefs'), AIRCARD_FB=str(frame),
                   AIRCARD_TOUCH=str(home / 'touch'), AIRCARD_KEYS=str(home / 'keys'), AIRCARD_BACKLIGHT=str(home / 'light'), AIRCARD_PANEL=str(home / 'panel'),
                   AIRCARD_LED=str(modem.led), AIRCARD_MODEM=modem.port, AIRCARD_POWEROFF=f'touch {home}/off', PATH=f'{home}/bin:{os.environ["PATH"]}',
                   TESSERA_HERE=str(home), TESSERA_DIR=str(home), TESSERA_STORE=str(home / 'store'))
        runner = [os.environ['RUNNER_ARM']] if os.environ.get('RUNNER_ARM') else []
        preview.ARM = bool(runner)
        with open(OUT / 'program.log', 'w') as log:
            run = subprocess.Popen(runner + [str(PROGRAM)], env=env, stdout=log, stderr=subprocess.STDOUT, cwd=home)
            try:
                await preview.drive(LAYOUT, OUT, frame, home)
                check('it takes a layout from Home Assistant', True)
                pages = [Image.open(p).convert('RGB') for p in sorted(OUT.glob('*.png'))]
                colors = [len(p.getcolors(maxcolors=1 << 17)) for p in pages]
                check('two pages are drawn', len(pages) == 2 and min(colors) > 20, colors)
                check('and they differ', len(pages) == 2 and pages[0].tobytes() != pages[1].tobytes())
                await updates()
                await hardware(home, modem)
                check('it still runs', run.poll() is None, run.poll())
            finally:
                modem.run = False
                modem.blink.kill()
                run.terminate()
                try:
                    run.wait(5)
                except subprocess.TimeoutExpired:
                    run.kill()
    raise SystemExit(0 if all(passed) else 1)


asyncio.run(main())
