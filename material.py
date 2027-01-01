"""The look of the house's own dashboard ("Home") for Tessera on the AirCard: its Material 3 colours, tiles that fill with
colour while something is on, rounded square icons and no outlines.

build.py calls look() on the build's copy of Tessera's component; Tessera's own files stay as they are. Every colour is
the dashboard's: the surfaces from its live theme (seed #4C5C92), the hues from material-dashboard/src/home/home.css."""
import re

# role: (light, dark). A role that is not here keeps Tessera's colour.
ROLES = {
    'PAGE': (0xFAF8FE, 0x080C10), 'PAGE_SOFT': (0xF4F3FB, 0x121318), 'PAGE_PRESSED': (0xE2E1ED, 0x181920),
    'CARD': (0xE8E7F1, 0x1E1F26), 'CARD_PRESSED': (0xDCDBE7, 0x2B2D36), 'LINE': (0xD3D2DE, 0x2E2F3A),
    'RAISED': (0xE8E7F1, 0x24252E), 'RAISED_LINE': (0xE8E7F1, 0x24252E),
    'KEY': (0xDEE1F9, 0x2C3040), 'KEY_PRESSED': (0xCDD1EA, 0x363B4D), 'TRACK': (0xDBE2F9, 0x2C3040),
    'GRID': (0xD3D2DE, 0x2A2B35), 'TICK': (0xB1B1BC, 0x464750), 'BUTTON': (0xDEE1F9, 0x363B4D),
    'SETTING_KEY': (0xDEE1F9, 0x2C3040), 'SETTING_KEY_PRESSED': (0xCDD1EA, 0x363B4D),
    'TOGGLE_OFF': (0xB1B1BC, 0x464750), 'SWITCH_OFF': (0xB1B1BC, 0x464750),
    'PANEL_TOGGLE_OFF': (0xDBE2F9, 0x363B4D), 'PANEL_TOGGLE_OFF_PRESSED': (0xCDD1EA, 0x464B5E),
    'KNOB': (0xFFFFFF, 0xE5E4F0), 'STEPPER_KEY': (0xDEE1F9, 0x363B4D), 'STEPPER_KEY_PRESSED': (0xCDD1EA, 0x464B5E),
    'SLIDER_KNOB': (0x505D8C, 0xE5E4F0), 'SPINNER_TRACK': (0xDBE2F9, 0x363B4D),
    'INK': (0x30323B, 0xE5E4F0), 'INK_SOFT': (0x4C5164, 0xC6C6D0), 'MUTED': (0x5D5E68, 0xAAAAB5),
    'SUBTLE': (0x5D5E68, 0x8F909B), 'SLATE': (0x4C5164, 0xBABED5), 'BEDSIDE': (0x30323B, 0x8F909B),
    'ROW_ICON': (0x4C5164, 0xC1C5DD), 'CHEVRON': (0x797A84, 0x74757F), 'OFF': (0x797A84, 0x8F909B),
    'ON_ACCENT': (0xFAF8FF, 0x353F61), 'ACCENT': (0x505D8C, 0xBBC5EE), 'ACCENT_PRESSED': (0x434F7C, 0xA5AFD8),
    'ACCENT_BRIGHT': (0x505D8C, 0xBBC5EE), 'ACCENT_TINT': (0xB7C5FA, 0x475174), 'ACCENT_ICON': (0x303E6B, 0xDDE2FF),
    'ICON_OFF': (0x797A84, 0x8F909B), 'KEY_ON': (0xB7C5FA, 0x475174), 'KEY_ON_ICON': (0x303E6B, 0xDDE2FF),
    'BUTTON_DARK': (0x505D8C, 0xBBC5EE), 'BUTTON_DARK_PRESSED': (0x434F7C, 0xA5AFD8),
    'BATTERY': (0x5A5E72, 0xC1C5DD), 'SUN_PATH': (0xB1B1BC, 0x363B4D), 'AMBER_TRACK': (0xFFE9BF, 0x3F2F00),
    'HISTORY_OFF': (0xB1B1BC, 0x464750), 'HISTORY_EMPTY': (0xE2E1ED, 0x24252E),
    'WEATHER_CLOUD': (0x5A5E72, 0xC1C5DD), 'WEATHER_CLOUD_BACK': (0x797A84, 0x8F95AE),
    # PAGE: the dashboard's 0D0E12 has no near neighbour on this screen that is not violet; this one is the closest blue.
    'SECTION': (0xF4F3FB, 0x121318), 'INSTRUMENT': (0x30323B, 0x181920), 'INSTRUMENT_LINE': (0x4C5164, 0x2C3040),
}

# Tessera's card colours in its own order, each with the dashboard's hue: tile, icon behind, words, bright key, on key.
HUES = [
    ('red', (0xF97386, 0xFFD9DD, 0x6E0523, 0xA8364B, 0xFFFFFF), (0x871C34, 0x5E1426, 0xFFD9DD, 0xF97386, 0x490013)),
    ('orange', (0xFCD9C1, 0xFDE4D3, 0x5C2C08, 0x97470F, 0xFFFFFF), (0x5A3115, 0x432411, 0xFFC09B, 0xFF9C5C, 0x2B1500)),
    ('yellow', (0xFFDF9F, 0xFFE9BF, 0x4A3500, 0x7A5900, 0xFFFFFF), (0x5C4400, 0x3F2F00, 0xFFE08A, 0xF5BD3D, 0x261A00)),
    ('green', (0xB4F0C6, 0xC7F2D4, 0x0F4524, 0x2E7D4F, 0xFFFFFF), (0x1F4A2C, 0x183822, 0xB6F0C2, 0x8FD6A0, 0x002110)),
    ('mint', (0xC2E6E1, 0xCDE9E6, 0x00433C, 0x00695F, 0xFFFFFF), (0x0A3F39, 0x0A342F, 0xA0DBD2, 0x7CCFC3, 0x001F1B)),
    ('blue', (0xD3E7FD, 0xD3E7FC, 0x0F3A72, 0x1A5FB0, 0xFFFFFF), (0x18345E, 0x142A4B, 0xAAC6FF, 0x8AB4FF, 0x001A47)),
    ('purple', (0xFDD7FA, 0xFBDFF9, 0x593D5A, 0x725572, 0xFFFFFF), (0x593D5A, 0x402C41, 0xFDD7FA, 0xE8BBE6, 0x3A1F3C)),
    ('pink', (0xF7DDEC, 0xFAE6F1, 0x5A2A45, 0x8E4585, 0xFFFFFF), (0x5A2A45, 0x3F1F31, 0xFFD8EA, 0xF0A9CD, 0x3B0A24)),
    ('gray', (0xDEE1F9, 0xDBE2F9, 0x4C5164, 0x5A5E72, 0xFFFFFF), (0x363B4D, 0x2C3040, 0xBABED5, 0xC1C5DD, 0x22263A)),
]

def on_glass(color):
    """The nearest colour the AirCard's screen has (5, 6 and 5 bits): it would cut the rest off, and a dark violet-grey
    card came out greenish."""
    r, g, b = color >> 16, color >> 8 & 255, color & 255
    r, g, b = round(r * 31 / 255), round(g * 63 / 255), round(b * 31 / 255)
    return (r << 3 | r >> 2) << 16 | (g << 2 | g >> 4) << 8 | (b << 3 | b >> 2)


HUE_CODE = '''
// ---- the hues of the house's own dashboard (outputs/AirCard770S-Tessera/material.py)
namespace material {
struct Hue { uint32_t tile, behind, words, key, on_key; };
struct Pair2 { Hue light, dark; };
inline constexpr Pair2 HUES[] = {
%s
};
static_assert(sizeof(HUES) / sizeof(HUES[0]) == SWATCH_COUNT, "a hue for every card colour");
enum : uint8_t { RED, ORANGE, YELLOW, GREEN, MINT, BLUE, PURPLE, PINK, GRAY };
// Which hue a colour of Home Assistant belongs to: by its place on the colour circle, grey where it has hardly any.
inline uint8_t family(uint32_t c) {
  const int r = c >> 16 & 255, g = c >> 8 & 255, b = c & 255;
  const int top = std::max(r, std::max(g, b)), span = top - std::min(r, std::min(g, b));
  if (!top || span * 100 < top * 26) return GRAY;
  int h = top == r ? 60 * (g - b) / span : top == g ? 120 + 60 * (b - r) / span : 240 + 60 * (r - g) / span;
  if (h < 0) h += 360;
  return h < 12 || h >= 345 ? RED : h < 40 ? ORANGE : h < 70 ? YELLOW : h < 160 ? GREEN : h < 195 ? MINT
       : h < 256 ? BLUE : h < 318 ? PURPLE : PINK;
}
inline const Hue &hue(uint8_t index) { return dark ? HUES[index].dark : HUES[index].light; }
inline const Hue &of(uint32_t c) { return hue(family(c)); }
// Home Assistant's own state colours, which take the dashboard's tone; a lamp's or a person's own colour stays itself.
inline bool known(uint32_t c) {
  for (const uint32_t k : {ha::AMBER, ha::ORANGE, ha::DEEP_ORANGE, ha::RED, ha::PURPLE, ha::DEEP_PURPLE, ha::INDIGO,
                           ha::BLUE, ha::LIGHT_BLUE, ha::CYAN, ha::TEAL, ha::GREEN, ha::SWITCH_ON, ha::SUNNY, ha::RAIN})
    if (c == k) return true;
  return false;
}
// Tiles filled with colour while they are on. AIRCARD_PLAIN=1 keeps every tile grey, to compare the two in a preview.
inline bool fills() {
  static const bool on = !std::getenv("AIRCARD_PLAIN");
  return on;
}
}  // namespace material
'''

FILL_CODE = '''// Which hue fills a tile while it is on, as on the dashboard: lamps amber, heating and an open door orange, danger red.
// -1: the tile stays a plain card. Readings (a temperature, a washer's word) never fill.
// A machine that says its state in a word (a washer, an oven): at work, or waiting.
inline bool material_word(const Tile &t, std::initializer_list<const char *> starts) {
  if (t.domain() != Domain::SENSOR || !t.unit.empty()) return false;
  std::string word = t.state;
  for (char &c : word) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  for (const char *s : starts)
    if (word.rfind(s, 0) == 0) return true;
  return false;
}
inline bool material_busy(const Tile &t) {
  return material_word(t, {"running", "paus", "delay", "preheat", "bak", "broil", "cook", "heating", "washing", "drying",
                           "rins", "spin", "warm", "proof"});
}
inline bool material_idle(const Tile &t) {
  // A thermostat that rests, and a reading: nothing is going on, so its icon is quiet.
  if (t.domain() == Domain::CLIMATE) return t.extra().hvac_action == "idle" || t.extra().hvac_action == "off";
  if (t.domain() == Domain::SENSOR && !t.unit.empty()) return true;
  if (t.domain() == Domain::MEDIA_PLAYER) return t.state != "playing" && t.state != "buffering" && t.state != "on";
  return material_word(t, {"off", "standby", "idle", "finished", "clean", "none", "disarmed", "ready", "end of", "all off", "all idle"});
}
// The house's own lines ("All quiet", "Front door open", "2 on"): what they have in them.
inline bool material_says(const Tile &t, std::initializer_list<const char *> parts) {
  if (t.domain() != Domain::SENSOR || !t.unit.empty()) return false;
  std::string word = t.state;
  for (char &c : word) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  for (const char *part : parts)
    if (word.find(part) != std::string::npos) return true;
  return false;
}
inline int material_fill(const Tile &t) {
  using namespace theme::material;
  if (!fills() || t.transparent || !fresh() || !t.available() || !t.active()) return -1;
  switch (t.domain()) {
    case Domain::LIGHT: return YELLOW;
    case Domain::SENSOR: return material_says(t, {"all quiet"}) ? GREEN : material_says(t, {" open"}) ? ORANGE
                                : material_says(t, {"leak", "smoke", "alarm"}) ? RED : material_says(t, {" on"}) ? YELLOW
                                : material_busy(t) ? BLUE : -1;
    // Only while it works: that it could heat is true all winter.
    case Domain::CLIMATE: {
      const std::string &doing = t.extra().hvac_action;
      if (doing == "idle" || doing == "off") return -1;
      return doing == "cooling" || t.state == "cool" ? BLUE : t.state == "heat" ? ORANGE : MINT;
    }
    case Domain::BINARY_SENSOR: {
      const std::string &c = t.device_class;
      if (c == "door" || c == "window" || c == "garage_door" || c == "opening" || c == "lock") return ORANGE;
      if (c == "smoke" || c == "gas" || c == "carbon_monoxide" || c == "moisture" || c == "safety" || c == "problem" ||
          c == "tamper" || c == "heat")
        return RED;
      return BLUE;
    }
    case Domain::LOCK: return ORANGE;
    case Domain::ALARM_CONTROL_PANEL: return t.state == "triggered" ? RED : BLUE;
    case Domain::MEDIA_PLAYER: return t.state == "playing" || t.state == "buffering" || t.state == "on" ? (t.device_class == "tv" ? GRAY : PURPLE) : -1;
    case Domain::SWITCH:
    case Domain::FAN:
    case Domain::INPUT_BOOLEAN:
    case Domain::VACUUM: return MINT;
    default: return -1;
  }
}
'''


def swap(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f'Tessera changed shape: {text.count(old)} times {old!r}')
    return text.replace(old, new)


def look(folder):
    """Dress the build's smart_display component (links to Tessera's files) in the dashboard's look."""
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()  # the link, not Tessera's file
        path.write_text(text)

    def theme(text):
        for role, pair in ROLES.items():
            light, dark = map(on_glass, pair)
            text, n = re.subn(rf'(/\* {role} \*/\s*)\{{0x[0-9A-F]{{6}}, 0x[0-9A-F]{{6}}\}}',
                              rf'\g<1>{{0x{light:06X}, 0x{dark:06X}}}', text)
            if n != 1:
                raise SystemExit(f'Tessera changed shape: role {role} found {n} times')
        hues = [(name, tuple(map(on_glass, light)), tuple(map(on_glass, dark))) for name, light, dark in HUES]
        # Tessera finds a card colour by its light value, so no two may be the same.
        assert len({light[0] for _, light, _ in hues}) == len(hues)
        for name, light, dark in hues:
            text, n = re.subn(rf'\{{"{name}", 0x[0-9A-F]{{6}}, 0x[0-9A-F]{{6}}\}},',
                              f'{{"{name}", 0x{light[0]:06X}, 0x{dark[0]:06X}}},', text, count=1)
            if n != 1:
                raise SystemExit(f'Tessera changed shape: card colour {name}')
        row = lambda h: '{' + ', '.join(f'0x{c:06X}' for c in h) + '}'
        rows = ',\n'.join(f'  {{{row(light)}, {row(dark)}}}' for _, light, dark in hues)
        text = swap(text, '}  // namespace ha\n', '}  // namespace ha\n' + HUE_CODE % rows)
        return swap(text, '#pragma once\n', '#pragma once\n#include <algorithm>\n#include <cctype>\n#include <cstdlib>\n#include <initializer_list>\n')

    def lit(text):
        text = swap(text, 'inline uint32_t state(uint32_t color) {\n  if (!dark) return color;\n',
                    'inline uint32_t state(uint32_t color) {\n  if (material::known(color)) return material::of(color).key;\n'
                    '  if (!dark) return color;\n')
        text = swap(text, 'inline Dress tile_disc(uint32_t color, bool available, bool, bool) { return state_disc(color, available, true, 38); }',
                    'inline Dress tile_disc(uint32_t color, bool available, bool key, bool) {\n'
                    '  if (key) return state_disc(color, available, true, 38);\n'
                    '  const auto &h = material::of(available ? color : STATE_OFF);\n'
                    '  return {h.behind, available ? h.words : hex(OFF)};\n}')
        # No outlines: a card's edge is the card.
        text, n = re.subn(r'inline uint32_t outline\(Face f\) \{.*?\n\}\ninline uint32_t outline\(uint32_t own\) \{.*?\n\}',
                          'inline uint32_t outline(Face f) { return surface(f); }\n'
                          'inline uint32_t outline(uint32_t own) { return surface(own); }', text, flags=re.S)
        if n != 1:
            raise SystemExit('Tessera changed shape: outline')
        return text

    def controls(text):
        # The strip of - and + (and its keys) is a shade of a filled tile, as on the dashboard, not the grey of a plain one.
        text = swap(text, '  if (w.pill) {\n    set_color(w.pill, LV_STYLE_BG_COLOR, theme::color(theme::TRACK));\n',
                    '  const bool filled = card_face(w).kind == theme::Face::SWATCH;\n'
                    '  const uint32_t words = filled ? theme::material::hue(card_face(w).swatch).words : 0;\n'
                    '  if (filled && w.pill)\n'
                    '    for (auto *key : w.keys)\n'
                    '      if (key && lv_obj_get_parent(key) == w.pill) {\n'
                    '        set_color(key, LV_STYLE_BG_COLOR, lv_color_hex(theme::mix(words, surface, 72)));\n'
                    '        set_color(key, LV_STYLE_BG_COLOR, lv_color_hex(theme::mix(words, surface, 110)), LV_STATE_PRESSED);\n'
                    '      }\n'
                    '  if (w.pill) {\n    set_color(w.pill, LV_STYLE_BG_COLOR,\n'
                    '              filled ? lv_color_hex(theme::mix(words, surface, 41)) : theme::color(theme::TRACK));\n')
        return swap(text, 'inline theme::Face card_face(const Widgets &w) {\n',
                    FILL_CODE + 'inline theme::Face card_face(const Widgets &w) {\n').replace(
            '  return theme::Face::of(model.tiles[w.index].background);\n',
            '  const Tile &t = model.tiles[w.index];\n  const int fill = t.background ? -1 : material_fill(t);\n'
            '  if (fill >= 0) return {theme::Face::SWATCH, uint8_t(fill)};\n  return theme::Face::of(t.background);\n')

    def paint(text):
        text = swap(text, '  const theme::Dress dress = theme::tile_disc(state_color, tone.available, w.key, tight);\n',
                    '  const bool filled = !w.key && !bare && face.kind == theme::Face::SWATCH;\n'
                    '  const theme::material::Hue &hue = theme::material::hue(filled ? face.swatch : theme::material::GRAY);\n'
                    '  theme::Dress dress = theme::tile_disc(state_color, tone.available, w.key, tight);\n'
                    '  if (filled) dress = tone.on && tone.available ? theme::Dress{hue.key, hue.on_key} : theme::Dress{hue.behind, hue.words};\n')
        text = swap(text, '  const auto ink = theme::color(theme::INK);\n',
                    '  const auto ink = filled ? lv_color_hex(hue.words) : theme::color(theme::INK);\n')
        text = swap(text, '                           : theme::color(face.kind != theme::Face::CARD ? theme::SLATE : theme::MUTED);\n',
                    '                   : filled ? lv_color_hex(theme::mix(hue.words, hue.tile, 205))\n'
                    '                           : theme::color(face.kind != theme::Face::CARD ? theme::SLATE : theme::MUTED);\n')
        text = swap(text, '  set_color(w.circle, LV_STYLE_BG_COLOR, ground);\n',
                    '  set_color(w.circle, LV_STYLE_BG_COLOR, ground);\n'
                    '  // The dashboard\'s icons stand on rounded squares, 10 in 32.\n'
                    '  if (!w.key && !t.is_button()) set_number(w.circle, LV_STYLE_RADIUS, t.domain() == Domain::LIGHT && !tone.on ? disc / 2 : disc * 10 / 32);\n')
        text = swap(text, '  set_color(w.unit, LV_STYLE_TEXT_COLOR, theme::color(t.is_page() ? theme::CHEVRON : theme::SLATE));\n',
                    '  set_color(w.unit, LV_STYLE_TEXT_COLOR,\n'
                    '            filled ? muted : theme::color(t.is_page() ? theme::CHEVRON : theme::SLATE));\n')
        text = swap(text, '  set_color(w.title, LV_STYLE_TEXT_COLOR, ink);\n',
                    '  set_color(w.title, LV_STYLE_TEXT_COLOR, t.display == "watch" && !w.key ? muted : ink);\n')
        text = swap(text, '  set_number(w.tile, LV_STYLE_BORDER_WIDTH, 1);\n', '  set_number(w.tile, LV_STYLE_BORDER_WIDTH, 0);\n')
        # A reading shown large is the tile's point: in the words' own colour, not the quiet one.
        text = swap(text, '  set_color(w.value, LV_STYLE_TEXT_COLOR, muted);\n',
                    '  set_color(w.value, LV_STYLE_TEXT_COLOR, t.display == "watch" && !w.key ? ink : muted);\n')
        return swap(text, '  style_panel(w, t, lv_color_hex(theme::state(tone.accent)), ink);\n',
                    '  style_panel(w, t, lv_color_hex(filled ? hue.key : theme::state(tone.accent)), ink);\n')

    def tone(text):  # a machine that waits is as quiet as a lamp that is off
        return swap(text, '  TileTone tone{fresh() && t.available(), t.builtin() || (fresh() && t.active()), fresh() && t.slider_active(), 0};\n',
                    '  TileTone tone{fresh() && t.available(), t.builtin() || (fresh() && t.active() && !material_idle(t)),\n'
                    '                fresh() && t.slider_active(), 0};\n')

    def weather(text):  # its icon stands on the same rounded square
        return swap(text, '    auto *disc = dot(0, x, y, size);\n',
                    '    auto *disc = dot(0, x, y, size);\n    set_number(disc, LV_STYLE_RADIUS, size * 10 / 32);\n')

    def edge(text):  # the point of a tile's outline goes to its padding (build.py does it for the style): it stood around the sky as a ring
        text = swap(text, '  lv_obj_set_style_border_width(tile, 1, 0);\n', '  lv_obj_set_style_border_width(tile, 0, 0);\n')
        return swap(text, '    lv_obj_set_style_pad_top(tile, 4, 0);\n    lv_obj_set_style_pad_bottom(tile, 4, 0);\n',
                    '    lv_obj_set_style_pad_top(tile, 5, 0);\n    lv_obj_set_style_pad_bottom(tile, 5, 0);\n')

    edit('theme.h', theme)
    edit('theme_lit.h', lit)
    edit('tile_controls_lvgl.h', controls)
    edit('tile_paint_lvgl.h', lambda text: tone(paint(text)))
    edit('tile_widgets_lvgl.h', edge)
    edit('weather_tile_lvgl.h', weather)
