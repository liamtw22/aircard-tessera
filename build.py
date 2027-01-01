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
import rail  # noqa: E402

HARDWARE = '''esphome:
  on_boot:
    - then:
        - lambda: |-
            if (!esphome::aircard::can_repair()) id(board_repair).set_internal(true);
            if (!esphome::aircard::can_sleep()) id(board_sleep).set_internal(true);

aircard:
  id: side_rail
  screen: my_display
  icons: rail_icons

font:
  - file: "${FONT_DIR}/materialdesignicons-webfont.ttf"
    id: rail_icons
    size: 28
    bpp: 4
    glyphs: @ICONS@
  - file: "${FONT_DIR}/Roboto-500.ttf"
    id: sky_time
    size: 44
    bpp: 4
    glyphs: [":", "-", ".", "°", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
  - file: "${FONT_DIR}/Roboto-500.ttf"
    id: sky_degrees
    size: 30
    bpp: 4
    glyphs: ["-", "°", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]

display:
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
  - platform: aircard
    type: led
    id: led_sink

light:
  - platform: binary
    id: board_led
    name: "LED"
    icon: mdi:led-on
    output: led_sink
    restore_mode: RESTORE_DEFAULT_OFF
    effects:
      - strobe:
          name: Blink
          colors:
            - state: true
              duration: 500ms
            - state: false
              duration: 1500ms

globals:
  - id: switching_off
    type: bool
    initial_value: "false"
  - id: theme_kept  # Auto, Light, Dark
    type: int
    restore_value: yes
    initial_value: "0"

select:
  - platform: template
    id: board_theme
    name: "Theme"
    icon: mdi:theme-light-dark
    entity_category: config
    options: ["Auto", "Light", "Dark"]
    update_interval: 2s
    lambda: 'return std::string(settings_screen::THEMES[settings_screen::theme_choice]);'
    set_action:
      - lambda: |-
          for (int i = 0; i < 3; i++) {
            if (x == settings_screen::THEMES[i]) settings_screen::choose_theme(i);
          }
          id(board_theme).update();

script:
  # The button held: a warning after a second and a half, dark after five and a half, off when it is let go.
  - id: button_held
    mode: restart
    then:
      - delay: 1500ms
      - globals.set: {id: switching_off, value: "true"}
      - script.execute:
          id: alert_show
          title: "Switch off?"
          subtitle: "Keep holding. Let go to stay on."
          icon: "power"
          color: "red"
          button_text: ""
          button_color: ""
          button2_text: ""
          button2_color: ""
          timeout: 20
          flash: false
      - delay: 2500ms
      - script.execute:
          id: alert_show
          title: "Switching off"
          subtitle: "Let go when the screen goes dark."
          icon: "power"
          color: "red"
          button_text: ""
          button_color: ""
          button2_text: ""
          button2_color: ""
          timeout: 0
          flash: false
      - delay: 1500ms
      - lambda: 'id(board_button).off_when_let_go();'

binary_sensor:
  - platform: aircard
    id: board_button
    name: "Button"
    on_press:
      - script.execute: button_held
    on_release:
      - if:
          condition:
            script.is_running: button_held
          then:
            - script.stop: button_held
            - if:
                condition:
                  lambda: 'return id(switching_off);'
                then:
                  - globals.set: {id: switching_off, value: "false"}
                  - script.execute: {id: alert_dismiss, reason: "remote"}
                else:
                  - script.execute: standby_key
  - platform: template
    name: "Plugged in"
    device_class: plug
    entity_category: diagnostic
    lambda: |-
      const std::string from = esphome::aircard::power_source();
      if (from.empty()) return {};
      return from != "Battery";
  - platform: template
    name: "Battery problem"
    device_class: problem
    entity_category: diagnostic
    lambda: |-
      const int problem = esphome::aircard::battery_problem();
      if (problem < 0) return {};
      return problem == 1;
  - platform: template
    name: "Charging"
    device_class: battery_charging
    entity_category: diagnostic
    lambda: |-
      const int charging = esphome::aircard::battery_charging();
      if (charging < 0) return {};
      return charging == 1;

switch:
  # The modem's radio (AT+CFUN), which looks for a network all day without a SIM card too. Wi-Fi is not part of it.
  - platform: template
    name: "Mobile radio"
    icon: mdi:radio-tower
    entity_category: config
    restore_mode: RESTORE_DEFAULT_ON
    lambda: |-
      const int radio = esphome::aircard::mobile_radio();
      if (radio < 0) return {};
      return radio == 1;
    turn_on_action:
      - lambda: 'esphome::aircard::mobile_radio(true);'
    turn_off_action:
      - lambda: 'esphome::aircard::mobile_radio(false);'

  # Only on the AirCard's own Linux, see can_sleep().
  - platform: template
    id: board_sleep
    name: "Deep sleep"
    icon: mdi:power-sleep
    entity_category: config
    restore_mode: RESTORE_DEFAULT_ON
    optimistic: true

button:
  # Only on the AirCard's own Linux, see can_repair(). Off in Home Assistant until somebody wants it: the screen stands
  # still then until a computer or the battery ends it.
  - platform: template
    id: board_repair
    name: "Repair mode"
    icon: mdi:wrench
    entity_category: config
    disabled_by_default: true
    on_press:
      - lambda: 'esphome::aircard::repair_mode();'

update:
  - platform: aircard
    id: board_update
    name: "Update"
    version: "@VERSION@"
    release_url: "@URL@/releases"

interval:
  - id: rail_look
    interval: 40ms
    then:
      - lambda: |-
          const bool dark = screen_standby::the().at_rest();
          static bool was_dark = false;
          if (dark != was_dark) {  // with the screen off there is little to look after, and the battery lasts longer
            was_dark = dark;
            if (!dark) id(ts_touch).update_touches();  // what a pocket touched until now counts for nothing
            const auto pace = [](PollingComponent *what, uint32_t ms) {
              what->stop_poller();
              what->set_update_interval(ms);
              what->start_poller();
            };
            pace(id(ts_touch), dark ? 500 : 20);
            pace(id(rail_look), dark ? 200 : 40);
          }
          esphome::aircard::screen_is_off(dark);
          runtime_tiles::sky_time_font = id(sky_time)->get_lv_font();
          runtime_tiles::sky_degrees_font = id(sky_degrees)->get_lv_font();
          runtime_tiles::lamp_icon_font = id(rail_icons)->get_lv_font();
          static bool bare = false;
          if (!bare) {  // the rail says which page this is and turns to the others
            bare = true;
            for (auto *o : {id(lbl_room), id(lbl_time), id(page_prev), id(page_next), id(page_number)}) {
              lv_obj_set_style_opa(o, LV_OPA_TRANSP, 0);
              lv_obj_remove_flag(o, LV_OBJ_FLAG_CLICKABLE);
            }
          }
          if (!runtime_tiles::enabled || !runtime_tiles::model.configured) return;
          auto &rest = screen_standby::the();
          const bool popup = settings_screen::visible() || screen_hooks::is_away() || runtime_tiles::colour_shown() ||
                             group_page::visible() || effects_page::visible() ||
                             (runtime_tiles::detail_root && !lv_obj_has_flag(runtime_tiles::detail_root, LV_OBJ_FLAG_HIDDEN));
          esphome::aircard::RailState state;
          std::vector<int> pages;
          static std::vector<uint32_t> tones;
          static uint32_t looked = 0;
          if (tones.empty() || millis() - looked > 500) {
            looked = millis();
            tones = runtime_tiles::rail_tones();
          }
          const int count = runtime_tiles::page_count();
          for (int i = 0; i < count; i++) {
            if (!runtime_tiles::model.page_data.in_dock(i)) continue;
            const auto &records = runtime_tiles::model.page_data.records;
            state.icons.push_back(i < (int) records.size() && records[i].icon ? tile_icon::utf8(records[i].icon) : "");
            state.tones.push_back(i < (int) tones.size() ? tones[i] : 0);
            if (i == id(tile_page)) state.page = pages.size();
            pages.push_back(i);
          }
          state.card = popup;
          state.dark = theme::screen_dark;
          state.degrees = static_cast<int>(id(screen_lvgl).get_rotation());
          const int held = id(side_rail).held();
          if (held >= 0) rest.touch(millis());
          int key = id(side_rail).tapped();
          // The first button held: the settings page. Lifting the finger is no tap then.
          static uint32_t since = 0;
          static bool opened = false;
          if (key >= 0 && opened) key = -1;
          if (held != 0) {
            since = 0;
            opened = false;
          } else if (since == 0) {
            since = millis() | 1;
          } else if (!opened && millis() - since > 600 && !rest.in_standby() && !settings_screen::visible() &&
                     (!settings_screen::may_open || settings_screen::may_open())) {
            opened = true;
            settings_screen::open();
          }
          if (key >= 0 && key < (int) pages.size()) {
            if (rest.in_standby()) {
              rest.wake(millis());
            } else {
              if (popup && key == state.page && detail_bar::press_back()) return;  // one page back
              if (settings_screen::visible()) settings_screen::close();
              if (runtime_tiles::dismiss) runtime_tiles::dismiss();
              if (pages[key] != id(tile_page)) {
                runtime_tiles::navigation_history.clear();
                id(tile_page) = pages[key];
                id(show_tile_page).execute();
              }
            }
          }
          id(side_rail).show(state);
  - interval: 100ms
    then:
      - lambda: |-
          static bool rest = false;
          esphome::aircard::wants_sleep(id(board_sleep).state);
          if (rest != esphome::aircard::dark_rest()) {  // the cable came or went: the light of a screen in standby follows
            rest = !rest;
            screen_standby::the().glass.apply();
          }
          esphome::aircard::sleep_if_quiet(id(board_sleep).state && !id(board_button).state && !id(board_update).busy() &&
                                           id(board_led).get_current_effect_index() == 0);
          if (esphome::aircard::readings_due()) {
            for (PollingComponent *what : std::initializer_list<PollingComponent *>{id(bat_level), id(bat_volts), id(bat_amps), id(bat_warmth), id(own_warmth), id(wifi_level)}) what->update();
            static int rounds = 0;
            if (++rounds % 72 == 0) id(board_update).check();  // every six hours
          }
  - interval: 2s
    then:
      - lambda: |-
          // Auto goes by the sun as Home Assistant has it, and by the clock before that is known.
          const int minute = runtime_tiles::minute_of_day();
          const std::string sun = id(sun_now).state;
          settings_screen::after_sunset = sun == "below_horizon" ? 1 : sun == "above_horizon" ? 0 : minute < 0 || millis() < 30000 ? -1 : minute < 420 || minute >= 1140;
          if (!runtime_tiles::enabled) return;
          static bool loaded = false;
          if (!loaded) {
            loaded = true;
            settings_screen::theme_choice = std::clamp(id(theme_kept), 0, 2);
            settings_screen::keep_theme = [](int32_t choice) { id(theme_kept) = choice; };
          }
          settings_screen::follow_theme();
  - interval: 5s
    then:
      - lambda: |-
          esphome::aircard::fill_link(wifi_status::host_link);
          esphome::aircard::fill_battery(battery_status::host_reading);

sensor:
  - platform: template
    id: bat_level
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
    id: bat_volts
    name: "Battery voltage"
    device_class: voltage
    state_class: measurement
    unit_of_measurement: "V"
    accuracy_decimals: 2
    entity_category: diagnostic
    update_interval: 60s
    lambda: 'return esphome::aircard::number("BatVoltage") / 1000.0f;'
  - platform: template
    id: bat_amps
    name: "Battery current"
    device_class: current
    state_class: measurement
    unit_of_measurement: "mA"
    accuracy_decimals: 0
    entity_category: diagnostic
    update_interval: 60s
    lambda: 'return esphome::aircard::number("BatAvgCurr");'
@TEMPERATURES@  - platform: template
    id: wifi_level
    name: "Wi-Fi signal"
    device_class: signal_strength
    state_class: measurement
    unit_of_measurement: "dBm"
    accuracy_decimals: 0
    entity_category: diagnostic
    update_interval: 60s
    lambda: |-
      const int rssi = esphome::aircard::wifi_rssi();
      return rssi < 0 ? static_cast<float>(rssi) : NAN;
  - platform: template
    name: "Mobile signal"
    device_class: signal_strength
    state_class: measurement
    unit_of_measurement: "dBm"
    accuracy_decimals: 0
    entity_category: diagnostic
    disabled_by_default: true
    update_interval: 60s
    lambda: 'return esphome::aircard::mobile_radio() == 1 ? esphome::aircard::number("LteSignalRsrp") : NAN;'
  - platform: template
    name: "Free memory"
    device_class: data_size
    state_class: measurement
    unit_of_measurement: "MB"
    accuracy_decimals: 0
    entity_category: diagnostic
    disabled_by_default: true
    update_interval: 60s
    lambda: 'return esphome::aircard::free_memory();'

text_sensor:
  - platform: homeassistant
    id: sun_now
    entity_id: sun.sun
    internal: true
@TEXTS@'''
TEMPERATURE = '''  - platform: template
    id: %s
    name: "%s"
    device_class: temperature
    state_class: measurement
    unit_of_measurement: "°C"
    accuracy_decimals: 0
    entity_category: diagnostic
    update_interval: 60s
    lambda: 'return esphome::aircard::number("%s");'
'''
TEXT = '''  - platform: template
    name: "%s"
    icon: mdi:%s
    entity_category: diagnostic
    disabled_by_default: %s
    update_interval: 15s
    lambda: |-
      const std::string text = esphome::aircard::%s;
      if (text.empty()) return {};
      return text;
'''
HARDWARE = HARDWARE.replace('@TEMPERATURES@', ''.join(TEMPERATURE % pair for pair in (
    ('bat_warmth', 'Battery temperature', 'BatTemp'), ('own_warmth', 'Device temperature', 'DeviceTemperature')))).replace('@TEXTS@', ''.join(TEXT % row for row in (
        ('Power source', 'power-plug', 'false', 'power_source()'), ('Restart reason', 'restart-alert', 'false', 'restart_reason()'),
        ('SIM card', 'sim', 'true', 'sim_card()'), ('Mobile service', 'signal-cellular-outline', 'true', 'reading("NwService")'))))


CORE = (TREE / 'packages' / 'core.yaml').read_text()  # every icon a page can have, and the rail's own
HARDWARE = HARDWARE.replace('@ICONS@', '[' + ', '.join(sorted(set(re.findall(r'"\\U000F[0-9A-F]{4}"', CORE)) | {f'"\\U000F{c}"' for c in ('0765', '05A8', '00DF', '0594', '0425', '03D8', '040A', '03E4', '04AD', '04AE', '057E', '0581', '0498', '099E', '068A', '099D', '1828', '06BB', '0483', '075D', '075E')})) + ']')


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
        # nor around a tile, where it stood around the sky as a ring: its point goes to the padding
        edge = '      radius: ${TILE_RADIUS}\n      border_width: 1\n      border_opa: COVER\n'
        sides = [f'      pad_{side}: ${{TILE_PAD}}\n' for side in ('left', 'right', 'top', 'bottom')]
        text = swap(text, edge + ''.join(sides), '      radius: ${TILE_RADIUS}\n      border_width: 0\n'
                    + ''.join(side.replace('TILE_PAD', ' (TILE_PAD | int) + 1 ') for side in sides))
    text = swap(text, 'id(my_display).set_headless(true);', 'esphome::aircard::fill_link(wifi_status::host_link);')
    # Turning a quarter (rail.stand): kept as the Rotation setting, and in force before anything measures the glass.
    text = swap(text, 'static_cast<esphome::display::DisplayRotation>(runtime_tiles::base_turn);',
                'static_cast<esphome::display::DisplayRotation>(runtime_tiles::kept_turn());')
    # The display turns in the same step as LVGL: what is drawn in between would land beside its place and stay there.
    text = swap(text, 'if (id(screen_lvgl).get_rotation() != hung) id(screen_lvgl).set_rotation(hung);',
                'id(my_display).turn(static_cast<int>(hung));\n            if (id(screen_lvgl).get_rotation() != hung) id(screen_lvgl).set_rotation(hung);')
    text = swap(text, '              id(screen_lvgl).set_rotation(wanted);\n',
                '              id(my_display).turn(static_cast<int>(wanted));\n              id(screen_lvgl).set_rotation(wanted);\n')
    text = swap(text, 'settings_screen::quarter_turns = ${PANEL_W} == ${PANEL_H};', 'settings_screen::quarter_turns = true;')
    text = swap(text, 'options: ${ ["0°", "90°", "180°", "270°"] if PANEL_W == PANEL_H else ["0°", "180°"] }', 'options: ["0°", "90°", "180°", "270°"]')
    text = swap(text, '            if (id(screen_lvgl).get_rotation() != wanted) {\n', '''            if ((static_cast<int>(id(screen_lvgl).get_rotation()) + static_cast<int>(wanted)) % 180) {
              runtime_tiles::stand_other_way();
            } else if (id(screen_lvgl).get_rotation() != wanted) {
''')
    return swap(text, "'return {\"127.0.0.1\"};'", "'return esphome::aircard::ip_address();'")


def dark_by_hand(parts):
    """The button, Home Assistant's Sleep and the home key held switch the light off altogether. Only the standby that
    comes by itself keeps the dimmed light of the settings, and on the battery not even that one: a dimmed AirCard never
    gets to its deep sleep. What comes by itself (an alert) lights the screen only for as long as it takes to see it."""
    old = 'inline int standby_level() { return room_light::standby(minute_of_day()); }'
    declared = '#pragma once\nnamespace esphome::aircard { bool dark_rest(); }\n'
    for name, was, now in (('runtime_tiles.h', '#pragma once\n', '#pragma once\n#include "screen_standby.h"\n'),
                           ('screen_state_lvgl.h', old, old.replace('return ', 'return screen_standby::the().by_hand() || esphome::aircard::dark_rest() ? 0 : '))):
        file = parts / name
        text = swap(file.read_text(), was, now)
        file.unlink()  # a link to Tessera's own file, which stays as it is
        file.write_text(text)
    for name, pairs in (('screen_standby.h', (
            ('#pragma once\n', declared),
            ('last_touch_ = last_use_ = now; }', 'last_touch_ = last_use_ = now; brief_ = false; }'),
            ('    dimmed_ = false;\n    hand_ = false;\n  }', '    dimmed_ = false;\n    hand_ = brief_ = false;\n  }'),
            ('''      last_touch_ = now;
      return;
    }
    wake(now);
''', '''      last_touch_ = now;
      brief_ = brief_ && kind == Wake::EVENT;
      return;
    }
    const bool hand = hand_;
    wake(now);
    brief_ = kind == Wake::EVENT;
    hand_before_ = hand;
'''),
            ('''    const auto &settings = screen_settings::current;
    if (settings.standby_enabled && !dimmed_''', '''    const auto &settings = screen_settings::current;
    // AirCard: something came by itself and nobody touched it. Half a minute after it ended the screen is as it was before. On
    // the battery an alert that stands does not keep it lit for hours: after five minutes it waits in the dark for the button.
    if (brief_ && !dimmed_ && !finger_ && (!glass.owned() ? now - last_touch_ > 30000UL :
        glass.owned() == ALERT && esphome::aircard::dark_rest() && now - last_touch_ > 300000UL)) {
      enter(hand_before_, now);
    }
    if (settings.standby_enabled && !dimmed_'''),
            ('  bool dimmed_ = false, hand_ = false, finger_ = false;\n', '  bool dimmed_ = false, hand_ = false, finger_ = false, brief_ = false, hand_before_ = false;\n'))),
                        ('alert_life.h', (
            ('#pragma once\n', '#pragma once\n#include "screen_standby.h"\n'),
            ('''        glass.reveal(false);
        glass.light(room_light::awake(), END_FADE_MS);''', '''        glass.reveal(false);
        if (!screen_standby::the().in_standby()) glass.light(room_light::awake(), END_FADE_MS);''')))):
        file = parts / name
        text = file.read_text()
        for was, now in pairs:
            text = swap(text, was, now)
        file.unlink()
        file.write_text(text)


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


def own_name(path):
    """More than one AirCard with the same program: each can have a name of its own from the environment."""
    text = path.read_text()
    if 'AIRCARD_NAME' in text:
        return
    line = '    this->name_add_mac_suffix_ = false;\n'
    text = swap(text, line, line + '''#ifdef USE_HOST
    if (const char *own = std::getenv("AIRCARD_NAME"); own != nullptr && *own != 0) {
      name = own;
      name_len = std::strlen(own);
    }
    if (const char *own = std::getenv("AIRCARD_TITLE"); own != nullptr && *own != 0) {
      friendly_name = own;
      friendly_name_len = std::strlen(own);
    }
#endif
''')
    path.write_text(text.replace('#pragma once\n', '#pragma once\n#include <cstdlib>\n#include <cstring>\n', 1))


def safe_settings(path):
    """ESPHome writes the settings straight over the old file, every minute, changed or not. A hang or an empty battery in the
    seconds after that leaves an empty file: the touch calibration and Home Assistant's key are gone. Write a new file, have it
    on the flash, and only then let it take the old one's place; and only when something changed."""
    text = path.read_text()
    if 'AirCard' in text:
        return
    text = swap(text, '''  FILE *fp = fopen(this->filename_.c_str(), "wb");
''', '''  // AirCard: a new file that replaces the old one once it is on the flash
  static std::map<uint32_t, std::vector<uint8_t>> written;
  std::map<uint32_t, std::vector<uint8_t>> now(this->data_.begin(), this->data_.end());
  if (now == written)
    return true;
  const std::string fresh = this->filename_ + ".new";
  FILE *fp = fopen(fresh.c_str(), "wb");
''')
    text = swap(text, '''  fclose(fp);
  return true;
}

bool HostPreferences::reset() {''', '''  bool good = fflush(fp) == 0 && !ferror(fp) && fsync(fileno(fp)) == 0;
  good = fclose(fp) == 0 && good && rename(fresh.c_str(), this->filename_.c_str()) == 0;
  if (!good) {
    ESP_LOGE(TAG, "Failed to write %s, the old settings stay", fresh.c_str());
    return false;
  }
  if (int folder = open(fs::path(this->filename_).parent_path().c_str(), O_RDONLY | O_DIRECTORY); folder >= 0) {
    fsync(folder);
    close(folder);
  }
  written = std::move(now);
  return true;
}

bool HostPreferences::reset() {''')
    path.write_text(text.replace('#include <filesystem>\n', '#include <fcntl.h>\n#include <unistd.h>\n#include <cstdio>\n#include <filesystem>\n', 1)
                    .replace('#include <utility>\n', '#include <map>\n#include <utility>\n#include <vector>\n', 1))


NAME, FRIENDLY = 'aircard', 'AirCard'
own_name(next((BASE / 'venv/lib').glob('python3*/site-packages/esphome/core/application.h')))
real_mac(next((BASE / 'venv/lib').glob('python3*/site-packages/esphome/components/host/helpers.cpp')))
safe_settings(next((BASE / 'venv/lib').glob('python3*/site-packages/esphome/components/host/preferences.cpp')))
item = host.Variant('aircard770s', 'cyd', 'aircard770s.yaml', '', 6053)
build = AirCard(item, tree=TREE, work=WORK, esphome=(str(BASE / 'venv/bin/esphome'),))
WORK.mkdir(exist_ok=True)
build.components()
dark_by_hand(WORK / 'components' / 'smart_display')
rail.popups(WORK / 'components' / 'smart_display')
rail.home(WORK / 'components' / 'smart_display')
rail.parts(WORK / 'components' / 'smart_display')
rail.lamp(WORK / 'components' / 'smart_display')
rail.warmth(WORK / 'components' / 'smart_display')
rail.reading(WORK / 'components' / 'smart_display')
rail.outlook(WORK / 'components' / 'smart_display')
rail.tune(WORK / 'components' / 'smart_display')
rail.guard(WORK / 'components' / 'smart_display')
rail.preferences(WORK / 'components' / 'smart_display')
rail.stand(WORK / 'components' / 'smart_display')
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
