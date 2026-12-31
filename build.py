"""Build Tessera for the AirCard 770S. Run in WSL with the venv's Python:

    ~/aircard-tessera/venv/bin/python build.py [--check] [--pc] [--stock-look] [--version YYMMDDNN] [--url PROJECT]

It uses Tessera's own host build (tools/render/host.py) and swaps SDL for components/aircard. --check stops after the
config, --pc compiles for this computer instead of the AirCard, --stock-look keeps Tessera's own colours. AIRCARD_BASE
moves the folder with venv, tessera and the builds."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
BASE = Path(os.environ.get('AIRCARD_BASE', Path.home() / 'aircard-tessera'))
TREE = BASE / 'tessera'
WORK = BASE / ('build-pc' if '--pc' in sys.argv else 'build-arm')


def option(name, otherwise):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else otherwise


VERSION = option('--version', time.strftime('%y%m%d00', time.gmtime()))  # 00: built by hand, so a published one of that day is newer
URL = option('--url', 'https://github.com/liamtw22/aircard-tessera')
shutil.copy(HERE / 'board' / 'aircard770s.yaml', TREE / 'packages' / 'boards' / 'aircard770s.yaml')
sys.path.insert(0, str(TREE / 'tools' / 'render'))
import host  # noqa: E402
import material  # noqa: E402

HARDWARE = '''display:
  - platform: aircard
    id: my_display
    auto_clear_enabled: false
    update_interval: never

touchscreen:
  - platform: aircard
    id: ts_touch
    display: my_display
    update_interval: 20ms

output:
  - platform: aircard
    id: gpio_backlight_pwm
    min_power: 0%

binary_sensor:
  - platform: aircard
    id: board_button
    name: "Button"
    on_press:
      - script.execute: standby_key
  - platform: template
    name: "Charging"
    device_class: battery_charging
    entity_category: diagnostic
    lambda: |-
      const int charging = esphome::aircard::battery_charging();
      if (charging < 0) return {};
      return charging == 1;

update:
  - platform: aircard
    name: "Update"
    version: "@VERSION@"
    release_url: "@URL@/releases"

interval:
  - interval: 5s
    then:
      - lambda: |-
          esphome::aircard::fill_link(wifi_status::host_link);
          esphome::aircard::fill_battery(battery_status::host_reading);

sensor:
  - platform: template
    name: "Battery"
    device_class: battery
    state_class: measurement
    unit_of_measurement: "%"
    accuracy_decimals: 0
    entity_category: diagnostic
    update_interval: 15s
    lambda: 'return esphome::aircard::battery_level();'
    filters:
      - delta: 0.5
  - platform: template
    name: "Battery voltage"
    device_class: voltage
    state_class: measurement
    unit_of_measurement: "V"
    accuracy_decimals: 2
    entity_category: diagnostic
    update_interval: 60s
    lambda: 'return esphome::aircard::battery_voltage();'
  - platform: template
    name: "Battery current"
    device_class: current
    state_class: measurement
    unit_of_measurement: "mA"
    accuracy_decimals: 0
    entity_category: diagnostic
    update_interval: 60s
    lambda: 'return esphome::aircard::battery_current();'
'''


def swap(text, old, new):
    if old not in text:
        raise SystemExit(f'Tessera changed shape: {old!r} is gone')
    return text.replace(old, new)


def host_common(text):  # unlike SDL, this touch panel has raw readings and a correction, so those calls stay
    return text.replace('esp_get_free_heap_size()', '0u').replace('esphome::flash_layout::word()', 'std::string("wide")')


stock_core = host.host_core


def host_core(tree):
    text = stock_core(tree)
    text = swap(text, "  - platform: host\n    timezone: Europe/Amsterdam\n", "  - platform: homeassistant\n")
    if '--stock-look' not in sys.argv:  # no outline around an alert either
        card = '                id: alert_card\n                align: CENTER\n                styles: paint_raised\n                bg_opa: COVER\n                radius: 18\n                border_width: '
        text = swap(text, card + '1\n', card + '0\n')
    text = swap(text, 'id(my_display).set_headless(true);', 'esphome::aircard::fill_link(wifi_status::host_link);')
    return swap(text, "'return {\"127.0.0.1\"};'", "'return esphome::aircard::ip_address();'")


host.host_common, host.host_core = host_common, host_core
# SDL reports pixels, so the host build drops a panel's raw range. Without it every tap here lands on 0,0.
host.TOUCH_HARDWARE = tuple(k for k in host.TOUCH_HARDWARE if k != 'calibration')
host.host_hw = lambda board_text, chain: HARDWARE.replace('@VERSION@', VERSION).replace('@URL@', URL)


class AirCard(host.Build):
    def components(self):
        super().components()
        (self.work / 'components' / 'aircard').symlink_to(HERE / 'components' / 'aircard')

    def package(self):
        text = super().package()
        text = swap(text, 'components: [smart_display]', 'components: [smart_display, aircard]')
        # No key here: Home Assistant makes one at the first connection and the AirCard keeps it in its settings.
        return text[:text.index('\nglobals:')] + '\n\napi:\n  encryption: {}\n'

    def config(self):
        path = super().config()  # named after the render otherwise, and Home Assistant keeps the first name it sees
        path.write_text(re.sub(r'DEVICE_NAME: .*', f'DEVICE_NAME: "{NAME}"', path.read_text(), count=1)
                        .replace(f'DEVICE_FRIENDLY_NAME: "{self.variant.key} screen"', f'DEVICE_FRIENDLY_NAME: "{FRIENDLY}"'))
        return path


def real_mac(path):
    """ESPHome's host build reports one fixed hardware address for every device. Read the Wi-Fi chip's own instead."""
    text = path.read_text()
    if 'eth0/address' in text:
        return
    line = '  memcpy(mac, HOST_MAC_ADDRESS, sizeof(HOST_MAC_ADDRESS));\n'
    text = swap(text, line, line + '''  if (FILE *f = fopen("/sys/class/net/eth0/address", "r")) {
    unsigned int b[6];
    if (fscanf(f, "%x:%x:%x:%x:%x:%x", &b[0], &b[1], &b[2], &b[3], &b[4], &b[5]) == 6) {
      for (int i = 0; i < 6; i++)
        mac[i] = (uint8_t) b[i];
    }
    fclose(f);
  }
''')
    path.write_text(text.replace('#ifdef USE_HOST\n', '#ifdef USE_HOST\n#include <cstdio>\n', 1))


NAME, FRIENDLY = 'aircard', 'AirCard'
real_mac(next((BASE / 'venv/lib').glob('python3*/site-packages/esphome/components/host/helpers.cpp')))
item = host.Variant('aircard770s', 'cyd', 'aircard770s.yaml', '', 6053)
build = AirCard(item, tree=TREE, work=WORK, esphome=(str(BASE / 'venv/bin/esphome'),))
WORK.mkdir(exist_ok=True)
build.components()
if '--stock-look' not in sys.argv:
    material.look(WORK / 'components' / 'smart_display')
config = build.config()
env = dict(os.environ, PATH=f"{BASE / 'venv/bin'}:{os.environ['PATH']}")
if '--pc' not in sys.argv:
    zig = next((BASE / 'venv/lib').glob('python3*/site-packages/ziglang/zig'))
    # Without -O, zig builds unoptimised with undefined-behaviour checks: 44 MB instead of a few.
    target = ('-target arm-linux-musleabihf -mcpu=cortex_a5 -mthumb -Os -g0 -fno-sanitize=undefined '
              '-ffunction-sections -fdata-sections -Wl,--gc-sections -Wl,-s')
    env.update(CC=f'{zig} cc {target}', CXX=f'{zig} c++ {target}', AR=str(HERE / 'zig-ar'), ZIG=str(zig))
done = subprocess.run([str(BASE / 'venv/bin/esphome'), 'config' if '--check' in sys.argv else 'compile', str(config)],
                      cwd=WORK, env=env, capture_output=True, text=True)
log = WORK / ('config.log' if '--check' in sys.argv else 'compile.log')
log.write_text(done.stdout + done.stderr)
print(f'exit {done.returncode}, log {log}')
if done.returncode:
    lines = (done.stdout + done.stderr).splitlines()
    bad = [i for i, line in enumerate(lines) if re.search(r'error:|Couldn.t find|is invalid|undefined|ERROR|FAILED|not found', line)]
    print('\n'.join('\n'.join(lines[max(i - 2, 0):i + 4]) for i in bad[:12]) or '\n'.join(lines[-40:]))
sys.exit(done.returncode)
