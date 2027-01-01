"""Draw pages with the PC build (build.py --pc) and save them as pictures. In WSL, with the venv's Python:

    ~/aircard-tessera/venv/bin/python preview.py PAGES.json OUT_FOLDER [--plain] [--light]

PAGES.json: {"title": .., "pages": [{"title", "icon", "bar": [..], "tiles": [{"entity", "name", "slot", "size", "icon",
"state", "a": {}, "x": {}, "o": {}}]}]}. It speaks Tessera's protocol 2 to the program over its own API, with no Home
Assistant. --plain: no filled tiles. --light: the light look."""
import asyncio
import contextlib
import json
import os
from pathlib import Path
import random
import signal
import struct
import subprocess
import sys
import tempfile

from aioesphomeapi import APIClient
from PIL import Image

BASE = Path(os.environ.get('AIRCARD_BASE', Path.home() / 'aircard-tessera'))
sys.path.insert(0, str(BASE / 'tessera/screen_manager/app'))
import tile_icons  # noqa: E402
W, H = 320, 240
TURN = 0  # how the AirCard hangs; pictures and touches are then those of the turned glass. Set with the environment: TURN=90
ARM = False  # the AirCard's own program under qemu: its struct input_event is 16 bytes, not 24


def icon(name):
    code = tile_icons.GLYPHS.get(name) if name else ''
    if code is None:
        raise SystemExit(f'this screen has no icon {name}')
    return code


def picture(raw, path):
    data = raw.read_bytes()
    image = Image.new('RGB', (W, H))
    pixels = []
    for i in range(0, W * H * 2, 2):
        v = data[i] | data[i + 1] << 8
        r, g, b = v >> 11, v >> 5 & 63, v & 31
        pixels.append((r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2))
    image.putdata(pixels)
    if TURN:
        image = image.transpose({90: Image.ROTATE_90, 180: Image.ROTATE_180, 270: Image.ROTATE_270}[TURN])
    image.save(path)


def touch(path, x, y, down):
    """A finger on the panel as Linux reports it (struct input_event), in the panel's raw readings."""
    x, y = {0: (x, y), 90: (W - 1 - y, x), 180: (W - 1 - x, H - 1 - y), 270: (y, H - 1 - x)}[TURN]
    raw_x, raw_y = 294 + x * 3607 // 319, 471 + y * 3379 // 239
    events = [(3, 0, raw_x), (3, 1, raw_y), (1, 330, 1)] if down else [(1, 330, 0)]
    with open(path, 'ab') as f:
        for kind, code, value in events:
            f.write(struct.pack('=IIHHi' if ARM else 'LLHHi', 0, 0, kind, code, value))


async def set_up_touch(path):
    """The first start asks for five crosses, three taps each, on Tessera's part of the glass: in the middle while there is no rail."""
    for x, y in ((48, 20), (271, 20), (271, 219), (48, 219), (159, 119)):
        for _ in range(3):
            touch(path, x, y, True)
            await asyncio.sleep(0.35)
            touch(path, x, y, False)
            await asyncio.sleep(0.35)


async def main():
    pages_file, out = Path(sys.argv[1]), Path(sys.argv[2])
    layout = json.loads(pages_file.read_text())
    out.mkdir(parents=True, exist_ok=True)
    program = Path(os.environ['PROGRAM']) if 'PROGRAM' in os.environ else next(p for p in sorted((BASE / 'build-pc/.esphome/build/aircard/.pioenvs').glob('*/program'),
                                     key=lambda p: -p.stat().st_mtime))
    with tempfile.TemporaryDirectory() as home:
        home = Path(home)
        frame = home / 'fb'
        frame.write_bytes(bytes(W * H * 2))
        for name in ('touch', 'keys', 'light'):
            (home / name).write_bytes(b'')
        env = dict(os.environ, HOME=str(home), ESPHOME_PREFDIR=str(home / 'prefs'), AIRCARD_FB=str(frame),
                   AIRCARD_TOUCH=str(home / 'touch'), AIRCARD_KEYS=str(home / 'keys'), AIRCARD_BACKLIGHT=str(home / 'light'))
        if '--plain' in sys.argv:
            env['AIRCARD_PLAIN'] = '1'
        log = open(out / 'program.log', 'w')
        run = subprocess.Popen([str(program)], env=env, stdout=log, stderr=subprocess.STDOUT, cwd=home)
        try:
            await drive(layout, out, frame, home)
        finally:
            run.send_signal(signal.SIGTERM)
            try:
                run.wait(5)
            except subprocess.TimeoutExpired:
                run.kill()


async def drive(layout, out, frame, home):
    client = APIClient('127.0.0.1', 6053, None)
    for attempt in range(40):
        try:
            await client.connect(login=True)
            break
        except Exception:
            if attempt == 39:
                raise
            await asyncio.sleep(0.25)
    entities, services = await client.list_entities_services()
    services = {s.name: s for s in services}
    dark = next((e for e in entities if 'dark' in e.name.lower()), None)
    if dark is not None and hasattr(client, 'switch_command') and type(dark).__name__ == 'SwitchInfo':
        client.switch_command(dark.key, '--light' not in sys.argv)
    if not (home / 'touch').stat().st_size:
        await set_up_touch(home / 'touch')
    global TURN
    if int(os.environ.get('TURN', 0)) != TURN:
        TURN = int(os.environ['TURN'])
        client.select_command(next(e for e in entities if e.name == 'Rotation').key, f'{TURN}°')
        await asyncio.sleep(2.5)  # it starts again
        with contextlib.suppress(Exception):
            await client.disconnect(force=True)
        return await drive(layout, out, frame, home)
    session, sequence = '', 0

    async def send(message):
        answer = await client.execute_service(services['screen_message'], {'message': json.dumps(message, ensure_ascii=False)},
                                              return_response=True)
        data = json.loads(answer.response_data)
        return data

    async def packet(message):
        nonlocal sequence
        sequence += 1
        data = await send({**message, 'v': 2, 'session': session, 'seq': sequence, 'rev': 'c0de00000000000a'})
        if data.get('status') not in ('Synced', 'Loading tiles'):
            raise SystemExit(f'{message["op"]} {message.get("entity", message.get("p", ""))}: {data.get("status")}')
        return data

    hello = await send({'v': 2, 'op': 'hello', 'request': f'{random.getrandbits(64):016x}', 'features': ['pictures', 'words_shade']})
    session = hello['session']
    tiles = [(p, t) for p, page in enumerate(layout['pages']) for t in page['tiles']]
    begun = await packet({'op': 'begin', 'inbox': 'text_sensor.preview', 'title': layout['title'], 'pages': len(layout['pages']),
                  'tiles': len(tiles), 'home': 0, 'keepalive': 3600, 'clock_24h': False})
    if begun['status'] != 'Synced':  # it has this layout already, after a half turn for one
        cells = 8
        for i, (p, t) in enumerate(tiles):
            await packet({'op': 'tile', 'i': i, 'entity': t['entity'], 'slot': p * cells + t['slot'], 'name': t['name'],
                          'state': str(t['state']), 'a': t.get('a', {}), 'x': t.get('x', {}),
                          'o': {**({'size': t['size']} if t.get('size') else {}), 'icon': icon(t.get('icon')), **t.get('o', {})}})
        for p, page in enumerate(layout['pages']):
            bar = [{**item, **({'i': icon(item['i'])} if item.get('i') else {})} for item in page.get('bar', layout.get('bar', []))]
            await packet({'op': 'page', 'p': p, 'items': bar, 'id': f'{p + 1:016x}', 'title': page['title'],
                          'home_control': page.get('home', layout.get('home_control', True)), 'excluded': page.get('excluded', False),
                          'icon': icon(page.get('icon'))})
        await packet({'op': 'commit'})
    for i, (p, t) in enumerate(tiles):
        await packet({'op': 'state', 'i': i, 'entity': t['entity'], 'name': t['name'], 'state': str(t['state']),
                      'a': t.get('a', {}), 'x': t.get('x', {}), 'icon': icon(t.get('icon'))})
    for p, page in enumerate(layout['pages']):
        await client.execute_service(services['show_page'], {'page': str(p + 1)})
        await asyncio.sleep(1.2)
        picture(frame, out / f'{p + 1}-{page["title"].lower().replace(" ", "-")}.png')
    await client.disconnect()


if __name__ == '__main__':
    asyncio.run(main())
