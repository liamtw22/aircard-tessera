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
import signal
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


async def without_rail(frame, what, lying=True):
    """Before the pages are there Tessera's part is in the middle, and what is beside it has its colours."""
    async def drawn():
        for _ in range(80):
            await asyncio.sleep(0.1)
            image = Image.frombytes('RGB', (320, 240), b''.join(bytes((a[1] & 248, (a[1] & 7) << 5, (a[0] & 31) << 3)) for a in zip(*[iter(frame.read_bytes())] * 2)))
            if len(image.getcolors(1 << 17)) > 4:
                return image
        return image
    image = await drawn()
    page = image.getpixel((100, 2))
    beside = {image.getpixel((x, y)) for x in (*range(28), *range(292, 320)) for y in range(240)}
    check(f'{what}: nothing black is left beside the picture', page != (0, 0, 0) and beside == {page}, beside)
    if not lying:
        return
    words = [x for x in range(320) if any(image.getpixel((x, y)) != page for y in range(60, 105))]
    check(f'{what}: the words are in the middle', words and abs(words[0] + words[-1] - 319) <= 4, words and (words[0], words[-1]))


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
    check('the LED is off until someone wants it', states[led].state is False and await until(lambda: modem.value() == 0xA0, 1), hex(modem.value()))
    check('it can blink, and nothing else', list(names['LED'].effects) == ['None', 'Blink'] or list(names['LED'].effects) == ['Blink'], names['LED'].effects)

    async def stays(what, skip, writes):
        # Each of the modem's writes by itself. A busy computer delays single ones; unanswered they stand for 500 ms.
        # On the AirCard 26 writes in a row stood for 0.4 to 2.6 ms. A computer that runs this test beside others is late now and
        # then; one that does not know the modem's rhythm is about 65 ms late every time.
        start = len(modem.stood()) + skip
        await until(lambda: len(modem.stood()) >= start + 12, 32)
        late = [sorted(t for i, t in modem.stood()[start:] if i == n) for n in writes]
        check(what, all(t and t[(len(t) - 1) // 2] <= 40 and t[-1] <= 200 for t in late), late)
    await stays('and stays off while the modem blinks', 3, (0, 1, 2))
    client.light_command(led, state=True)
    check('the LED lights', await until(lambda: modem.value() == 0xB9, 1), hex(modem.value()))
    modem.blink.send_signal(signal.SIGUSR1)
    await stays('and stays lit, also when the rhythm has moved', 6, (0, 1, 2))
    client.light_command(led, state=False)
    check('it goes off', await until(lambda: modem.value() == 0xA0, 1), hex(modem.value()))
    client.light_command(led, state=True, effect='Blink')
    seen = []
    for _ in range(90):
        seen.append(modem.value())
        await asyncio.sleep(0.05)
    turns = sum(a != b for a, b in zip(seen, seen[1:]))
    check('it blinks', 3 <= turns <= 8 and set(seen) - {-1, 0xBC, 0xBD} == {0xA0, 0xB9}, (turns, {hex(v) for v in seen}))
    client.light_command(led, state=False)
    check('and stops', await until(lambda: modem.value() == 0xA0, 1), hex(modem.value()))
    await asyncio.sleep(2.2)
    check('for good', modem.value() == 0xA0, hex(modem.value()))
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
    # In a pocket: switched off with the button, a touch counts for nothing until the button lights the screen again.
    def finger(y, down):
        preview.touch(home / 'touch', 28, y, down)

    async def tap(y):
        finger(y, True)
        await asyncio.sleep(0.2)
        finger(y, False)
        await asyncio.sleep(0.6)

    def rail():
        frame = (home / 'fb').read_bytes()
        return [frame[row * 640:row * 640 + 112] for row in range(240)]
    await tap(60)  # two pages share the rail: this is the first one's half
    first = rail()
    await press(0.15)
    await until(lambda: light() == 0, 3)
    for y in (180, 100, 217):
        await tap(y)
    check('a touch does not light a screen that was switched off', light() == 0, light())

    def rounds():  # how often the program has gone to sleep so far
        for status in Path('/proc').glob('[0-9]*/status'):
            try:
                if str(PROGRAM) in (status.parent / 'cmdline').read_text().split('\0'):
                    return int(status.read_text().split('\nvoluntary_ctxt_switches:')[1].split()[0])
            except OSError:
                pass
        return 0
    before = rounds()
    await asyncio.sleep(2)
    check('and the program rests meanwhile', 0 < rounds() - before < 80, rounds() - before)

    # Deep sleep: the file stands for the kernel's, which would stop everything as it is written.
    async def sleeps(seconds):
        (home / 'state').write_text('freeze mem')
        return await until(lambda: (home / 'state').read_text().startswith('mem'), seconds)
    check('with the cable in there is no deep sleep', not await sleeps(4))
    (home / 'usb').unlink()
    check('without it there is', await sleeps(5))
    check('for a minute at most', (home / 'sleep' / 'longest').read_text() == '60', (home / 'sleep' / 'longest').read_text())
    (home / 'sleep' / 'result').write_text('switched off and on, 900 ms, pins 00080000 00000000, waiting 0')
    await sleeps(7)
    check('and again soon after a message', await sleeps(2))
    check('the button and the network may wake it', (home / 'sleep' / 'pins').read_text() == '524416', (home / 'sleep' / 'pins').read_text())
    (home / 'sleep' / 'result').write_text('switched off and on, 900 ms, pins 00000080 00000000, waiting 0')
    await sleeps(3)
    check('the button keeps it awake for a while', not await sleeps(2))
    (home / 'link').write_text('dormant')
    await asyncio.sleep(1)
    check('so does a lost network', not await sleeps(5))
    (home / 'link').write_text('up')
    (home / 'sleep' / 'result').write_text('switched off and on, 900 ms, pins 00080000 00000000, waiting 0')
    client.switch_command(names['Deep sleep'].key, False)
    await asyncio.sleep(3.5)
    check('and it can be switched off', not await sleeps(4))
    client.switch_command(names['Deep sleep'].key, True)
    check('and on', await sleeps(5))
    finger(180, True)
    await asyncio.sleep(0.3)
    if light() == 0:
        await press(0.15)
    check('the button lights it', await until(lambda: light() == lit, 2), light())
    check('and a lit screen does not sleep', not await sleeps(4))
    (home / 'usb').write_text('')
    finger(180, False)
    await asyncio.sleep(0.6)
    check('a finger that was there before counts for nothing', rail() == first)
    await tap(180)
    check('and the next touch works', rail() != first)

    # Dimmed by time, a short tap lights it at once.
    client.number_command(names['Standby after'].key, 60)
    check('it dims by itself', await until(lambda: 0 < light() < lit, 75), light())
    (home / 'usb').unlink()
    check('on the battery it goes dark altogether', await until(lambda: light() == 0, 4), light())
    await asyncio.sleep(3.5)
    check('and sleeps', await sleeps(5))
    _, services = await client.list_entities_services()
    alert = next(s for s in services if s.name == 'show_alert')
    news = {'title': 'Test', 'subtitle': 'news', 'icon': '', 'color': '', 'button_text': '', 'timeout': 3, 'flash': False}
    await client.execute_service(alert, {a.name: news[a.name] for a in alert.args})
    check('an alert lights it', await until(lambda: light() == lit, 2), light())
    check('and a while after it nobody needs the light', not await until(lambda: light() == 0, 25) and await until(lambda: light() == 0, 15), light())
    (home / 'usb').write_text('')
    check('with the cable back it is dimmed again', await until(lambda: 0 < light() < lit, 4), light())
    await asyncio.sleep(1)
    finger(100, True)
    await asyncio.sleep(0.08)
    finger(100, False)
    check('a short tap lights it', await until(lambda: light() == lit, 1), light())
    client.number_command(names['Standby after'].key, 600)
    await asyncio.sleep(0.6)

    # The theme: Auto goes by the sun in Home Assistant, a choice stands until the next one.
    asked = []
    client.subscribe_home_assistant_states(lambda entity, attribute: asked.append(entity), lambda entity, attribute: asked.append(entity))
    check('it asks Home Assistant for the sun', await until(lambda: 'sun.sun' in asked, 3), asked)
    sun = lambda state: client.send_home_assistant_state('sun.sun', '', state)
    dark = lambda: state('Dark mode')
    client.select_command(names['Theme'].key, 'Auto')
    sun('above_horizon')
    check('by day it is light', await until(lambda: dark() is False, 5), dark())
    sun('below_horizon')
    check('after sunset it is dark', await until(lambda: dark() is True and state('Theme') == 'Auto', 5), (dark(), state('Theme')))
    client.select_command(names['Theme'].key, 'Light')
    check('Light is light at night too', await until(lambda: dark() is False and state('Theme') == 'Light', 5), (dark(), state('Theme')))
    client.switch_command(names['Dark mode'].key, True)
    check('the Dark mode switch is a choice as well', await until(lambda: state('Theme') == 'Dark' and dark() is True, 6), (dark(), state('Theme')))
    sun('above_horizon')
    await asyncio.sleep(3)
    check('and the sun does not undo it', dark() is True, dark())

    # The settings page: the first button of the rail held opens it, tapped it goes back.
    def glass():
        frame = (home / 'fb').read_bytes()
        return [frame[row * 640 + 112:row * 640 + 640] for row in range(240)]
    await tap(60)
    await asyncio.sleep(0.5)
    page = glass()
    finger(60, True)
    await asyncio.sleep(1)
    finger(60, False)
    await asyncio.sleep(1)
    opened = glass()
    check('the first button held opens the settings', opened != page)
    await asyncio.sleep(1)
    check('and letting go does not close them', glass() == opened)
    await tap(60)
    await asyncio.sleep(0.5)
    check('a tap on it closes them', glass() == page)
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
    # A button that is still down when the power goes starts the AirCard again at once.
    await press(0.15)
    check('and one more lights it', await until(lambda: light() == lit, 2), light())
    await asyncio.sleep(0.5)
    key(True)
    await asyncio.sleep(4.5)
    check('held it warns first', light() == lit and not (home / 'off').exists(), light())
    check('held long enough the screen goes dark', await until(lambda: light() == 0, 4), light())
    await asyncio.sleep(1.5)
    check('and nothing is switched off while the button is down', not (home / 'off').exists())
    check('nor does the light come back', light() == 0, light())
    key(False)
    check('let go it switches the AirCard off', await until(lambda: (home / 'off').exists(), 3))
    await client.disconnect()


async def names(env, start):
    """Two AirCards in one house: one with AT&T's system, one with its own. The settings are stored under the name, so the
    other checks keep the usual one."""
    for name, title in ((None, None), ('aircard-2', 'AirCard 2')):
        asked = Path(env['HOME']) / 'repair'
        env['AIRCARD_STATE'] = str(Path(env['HOME']) / ('state' if name else 'none'))
        if name:
            env.update(AIRCARD_NAME=name, AIRCARD_TITLE=title, AIRCARD_REPAIR=f'touch {asked}')
        run = start()
        try:
            await asyncio.sleep(3)
            client = APIClient('127.0.0.1', 6053, None)
            await client.connect(login=True)
            info = await client.device_info()
            entities, _ = await client.list_entities_services()
            repair = next((e for e in entities if e.name == 'Repair mode'), None)
            if name:  # as on the AirCard's own Linux
                check('its own system has a repair mode, off in Home Assistant at first', repair is not None and repair.disabled_by_default, repair)
                check('and deep sleep', any(e.name == 'Deep sleep' for e in entities))
                check('which waits to be asked', not asked.exists())
                if repair:
                    client.button_command(repair.key)
                    await asyncio.sleep(1)
                check('and then goes there', asked.exists())
            else:
                check("AT&T's system has no repair mode", len(entities) > 30 and repair is None, (len(entities), repair))
                check('and no deep sleep', not any(e.name == 'Deep sleep' for e in entities))
            await client.disconnect()
            check(f'its name is {title or "the usual one"}', (info.name, info.friendly_name) == (name or 'aircard', title or 'AirCard'), (info.name, info.friendly_name))
        finally:
            run.terminate()
            run.wait(5)


async def turning(home, frame, start):
    """Standing up: the Rotation setting turns the glass a quarter, the rail is a bar at the foot then, and a start keeps it.
    The program starts itself again for that. Where it cannot (under qemu) it stops, and boot.sh, here `boot`, starts it."""
    runs = [start()]

    async def boot():
        while True:
            await asyncio.sleep(0.1)
            if runs[-1].poll() is not None:
                runs.append(start())
    keeper = asyncio.ensure_future(boot())

    def shot(box):
        preview.picture(frame, home / 'shot.png')
        return Image.open(home / 'shot.png').convert('RGB').crop(box).tobytes()
    tiles, bar = (0, 0, 240, 264), (0, 264, 240, 320)

    async def half_turns(degrees):
        """From one way to the opposite one and back: whatever was drawn in between must be gone, both ways."""
        client = APIClient('127.0.0.1', 6053, None)
        await client.connect(login=True)
        entities, _ = await client.list_entities_services()
        key = next(e.key for e in entities if e.name == 'Rotation')
        await asyncio.sleep(1)
        seen = []
        for n in range(9):
            preview.TURN = (degrees + n % 2 * 180) % 360
            client.select_command(key, f'{preview.TURN}°')
            await asyncio.sleep(0.9 + n * 0.02)
            last, now = None, shot(None)
            while last != now:  # slow under qemu: until it stands still
                await asyncio.sleep(0.3)
                last, now = now, shot(None)
            seen.append(now)
        await client.disconnect()
        check(f'half turns from {degrees} leave nothing behind', len(set(seen)) == 1, [seen.index(s) for s in seen])

    async def tap(x, y, seconds=0.2):
        preview.touch(home / 'touch', x, y, True)
        await asyncio.sleep(seconds)
        preview.touch(home / 'touch', x, y, False)
        await asyncio.sleep(1)
    try:
        for degrees in (90, 270):
            os.environ['TURN'] = str(degrees)
            (OUT / f'turned-{degrees}').mkdir(exist_ok=True)
            await preview.drive(LAYOUT, OUT / f'turned-{degrees}', frame, home)
            pages = [Image.open(p) for p in sorted((OUT / f'turned-{degrees}').glob('*.png'))]
            check('nothing shows beside the first tile', len({pages[0].getpixel(p) for p in ((0, 0), (6, 6), (7, 6), (6, 7), (8, 6))}) == 1,
                  [pages[0].getpixel((x, 6)) for x in range(5, 12)])
            check(f'turned by {degrees} it stands up', [p.size for p in pages] == [(240, 320)] * 2 and pages[0].tobytes() != pages[1].tobytes(), [p.size for p in pages])
            client = APIClient('127.0.0.1', 6053, None)  # without Home Assistant a tile opens nothing
            await client.connect(login=True)
            await asyncio.sleep(1)
            await tap(60, 292)
            page, first = shot(tiles), shot(bar)
            await tap(180, 292)
            check('the bar turns the pages', shot(tiles) != page and shot(bar) != first)
            await tap(60, 292)
            check('and back', shot(tiles) == page and shot(bar) == first)
            await tap(60, 36)
            check('a finger lands on the tile it touches', shot(tiles) != page and shot(bar) != first)
            await tap(60, 292)
            check('the arrow in the bar leads back', shot(tiles) == page and shot(bar) == first)
            await tap(60, 292, 1)
            check('the first button held opens the settings', shot(tiles) != page)
            await tap(60, 292)
            check('and a tap closes them', shot(tiles) == page)
            await client.disconnect()
        await half_turns(270)
        runs[-1].terminate()
        await asyncio.sleep(3)
        await without_rail(frame, 'a new start standing up', lying=False)
        client = APIClient('127.0.0.1', 6053, None)
        await client.connect(login=True)
        entities, _ = await client.list_entities_services()
        states = {}
        client.subscribe_states(lambda s: states.__setitem__(s.key, s))
        await asyncio.sleep(1)
        key = next(e.key for e in entities if e.name == 'Rotation')
        check('a new start keeps it', states.get(key) is not None and states[key].state == '270°', states.get(key))
        await client.disconnect()
        os.environ['TURN'] = '0'
        (OUT / 'turned-0').mkdir(exist_ok=True)
        await preview.drive(LAYOUT, OUT / 'turned-0', frame, home)
        pages = [Image.open(p) for p in sorted((OUT / 'turned-0').glob('*.png'))]
        check('and it lies down again', [p.size for p in pages] == [(320, 240)] * 2 and pages[0].tobytes() != pages[1].tobytes(), [p.size for p in pages])
        await half_turns(0)
    finally:
        keeper.cancel()
        os.environ.pop('TURN', None)
        runs[-1].terminate()
        try:
            runs[-1].wait(5)
        except subprocess.TimeoutExpired:
            runs[-1].kill()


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
        (home / 'sleep').mkdir()
        for name, text in {'state': 'freeze mem', 'usb': '', 'link': 'up', 'sleep/longest': '600', 'sleep/pins': '0', 'sleep/result': ''}.items():
            (home / name).write_text(text)
        modem = Modem(home)
        for old in ('/tmp/tessera.up', '/tmp/update/offer'):
            Path(old).unlink(missing_ok=True)
        env = dict(os.environ, HOME=str(home), ESPHOME_PREFDIR=str(home / 'prefs'), AIRCARD_FB=str(frame),
                   AIRCARD_TOUCH=str(home / 'touch'), AIRCARD_KEYS=str(home / 'keys'), AIRCARD_BACKLIGHT=str(home / 'light'), AIRCARD_PANEL=str(home / 'panel'),
                   AIRCARD_LED=str(modem.led), AIRCARD_MODEM=modem.port, AIRCARD_POWEROFF=f'touch {home}/off', PATH=f'{home}/bin:{os.environ["PATH"]}',
                   TESSERA_HERE=str(home), TESSERA_DIR=str(home), TESSERA_STORE=str(home / 'store'),
                   AIRCARD_SLEEP=str(home / 'sleep'), AIRCARD_STATE=str(home / 'state'), AIRCARD_USB=str(home / 'usb'), AIRCARD_LINK=str(home / 'link'),
                   AIRCARD_SLEPT=str(home / 'slept'), AIRCARD_AWAKE='0')
        runner = [os.environ['RUNNER_ARM']] if os.environ.get('RUNNER_ARM') else []
        preview.ARM = bool(runner)
        with open(OUT / 'program.log', 'w') as log:
            start = lambda: subprocess.Popen(runner + [str(PROGRAM)], env=env, stdout=log, stderr=subprocess.STDOUT, cwd=home)
            run = start()
            try:
                await without_rail(frame, 'at the first start')
                await preview.drive(LAYOUT, OUT, frame, home)
                check('it takes a layout from Home Assistant', True)
                pages = [Image.open(p).convert('RGB') for p in sorted(OUT.glob('*.png'))]
                colors = [len(p.getcolors(maxcolors=1 << 17)) for p in pages]
                check('two pages are drawn', len(pages) == 2 and min(colors) > 20, colors)
                check('and they differ', len(pages) == 2 and pages[0].tobytes() != pages[1].tobytes())
                await updates()
                # A second name for the settings file shows whether the program writes over the old file, which a hang would leave empty
                settings = home / 'prefs' / 'aircard.prefs'
                os.link(settings, home / 'before')
                before = settings.read_bytes()
                await hardware(home, modem)
                check('it still runs', run.poll() is None, run.poll())
                run.terminate()
                run.wait(5)
                check('the settings were saved', settings.read_bytes() != before and len(before) > 20, len(before))
                check('into a new file, never over the old one', (home / 'before').read_bytes() == before and os.listdir(home / 'prefs') == [settings.name], os.listdir(home / 'prefs'))
                await turning(home, frame, start)
                await names(env, start)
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
