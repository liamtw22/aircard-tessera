"""Start a built program without an AirCard, connect as Home Assistant does, and look at what it draws.

    program.py PROGRAM VERSION OUT_FOLDER       RUNNER_ARM=qemu-arm-static for the AirCard's own program

A frame buffer, a touch panel, keys and a light are plain files. The update script is a stand-in that offers a newer
version, so the whole path from the update in Home Assistant to the script is tried as well."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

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


async def main():
    with tempfile.TemporaryDirectory() as home:
        home = Path(home)
        frame = home / 'fb'
        frame.write_bytes(bytes(preview.W * preview.H * 2))
        for name in ('touch', 'keys', 'light'):
            (home / name).write_bytes(b'')
        (home / 'update.sh').write_text(SCRIPT.replace('NEWER', NEWER))
        for old in ('/tmp/tessera.up', '/tmp/update/offer'):
            Path(old).unlink(missing_ok=True)
        env = dict(os.environ, HOME=str(home), ESPHOME_PREFDIR=str(home / 'prefs'), AIRCARD_FB=str(frame),
                   AIRCARD_TOUCH=str(home / 'touch'), AIRCARD_KEYS=str(home / 'keys'), AIRCARD_BACKLIGHT=str(home / 'light'),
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
                check('it still runs', run.poll() is None, run.poll())
            finally:
                run.terminate()
                try:
                    run.wait(5)
                except subprocess.TimeoutExpired:
                    run.kill()
    raise SystemExit(0 if all(passed) else 1)


asyncio.run(main())
