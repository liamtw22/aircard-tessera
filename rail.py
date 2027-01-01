"""The popups beside the side rail (components/aircard/rail.h).

The rail is the way back out of a popup, so a popup's top bar needs no back key and no capsule: it is one line, the name
at the left, the state behind it at the right, then the popup's own keys. build.py calls popups() on the build's copy of
Tessera's component."""
import re

BAR_KEY, BAR_X, BAR_Y = 32, 6, 6

# Every back key a page makes, the newest last. The rail's arrow presses the one on top.
WAY_BACK = '''
// ---- the way back (outputs/AirCard770S-Tessera/rail.py): the rail's arrow presses the back key of the page on top
inline std::vector<lv_obj_t *> &back_keys() {
  static std::vector<lv_obj_t *> list;
  return list;
}
inline lv_obj_t *back_key(lv_obj_t *key) {
  auto &list = back_keys();
  list.push_back(key);
  lv_obj_add_event_cb(key, [](lv_event_t *e) { std::erase(back_keys(), lv_event_get_target_obj(e)); }, LV_EVENT_DELETE, nullptr);
  return key;
}
inline bool press_back() {
  auto &list = back_keys();
  for (size_t i = list.size(); i-- > 0;) {
    bool seen = true;
    for (auto *o = list[i]; o && seen; o = lv_obj_get_parent(o)) seen = !lv_obj_has_flag(o, LV_OBJ_FLAG_HIDDEN);
    if (!seen || lv_obj_get_screen(list[i]) != lv_screen_active()) continue;
    lv_obj_send_event(list[i], LV_EVENT_CLICKED, nullptr);
    return true;
  }
  return false;
}
// The name at the left and the state at the right share one line; the name keeps two thirds of it at least.
inline void share_line(lv_obj_t *title, lv_obj_t *state, const Rect &room) {
  const lv_font_t *font = lv_obj_get_style_text_font(title, LV_PART_MAIN);
  int name = room.w;
  if (state && font) {
    lv_point_t need;
    lv_text_get_size(&need, lv_label_get_text(title), font, 0, 0, LV_COORD_MAX, LV_TEXT_FLAG_NONE);
    name = std::min<int>(need.x + 2, room.w * 2 / 3);
    lv_obj_set_x(state, room.x + name + ui::px(8));
    lv_obj_set_width(state, std::max<int>(1, room.w - name - ui::px(8)));
  }
  lv_obj_set_x(title, room.x);
  lv_obj_set_width(title, name);
}
'''


def swap(text, old, new, count=1):
    if text.count(old) != count:
        raise SystemExit(f'Tessera changed shape: {text.count(old)} times {old!r}')
    return text.replace(old, new)


def body(text, head, new):
    """Replaces a whole function: from its head to the brace that closes it at the start of a line."""
    start = text.index(head)
    end = text.index('\n}\n', start) + 3
    return text[:start] + new.strip('\n') + '\n' + text[end:]


def popups(folder):
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()  # maybe a link: never Tessera's own file
        path.write_text(text)

    def bar(text):
        text = swap(text, '#include <string>\n#include "rect.h"', '#include <string>\n#include <vector>\n#include "rect.h"')
        text = body(text, 'inline Metrics metrics() {', f'''
inline Metrics metrics() {{
  return {{{BAR_KEY}, {BAR_X}, {BAR_Y}, 6, {BAR_X}, {BAR_Y}, {BAR_KEY}, 0}};
}}
''')
        text = body(text, 'inline lv_obj_t *capsule(lv_obj_t *parent) {', '''
inline lv_obj_t *capsule(lv_obj_t *parent) {
  auto *bar = kit::room(parent, capsule_slot(parent));
  lv_obj_remove_flag(bar, LV_OBJ_FLAG_CLICKABLE);
  return bar;
}
''')
        text = body(text, 'inline void hazy(lv_obj_t *bar, uint32_t words) {', '''
inline void hazy(lv_obj_t *, uint32_t) {}
''')
        # out of sight, where a finger cannot reach it: the rail presses it
        text = body(text, 'inline Rect back_slot(const lv_obj_t *parent) {', '''
inline Rect back_slot(const lv_obj_t *parent) {
  const auto m = metrics();
  return {glass_left(parent) - 4 * m.key, m.y, m.key, m.key};
}
''')
        text = body(text, 'inline Rect middle(const lv_obj_t *parent, int right = 1) {', '''
inline Rect middle(const lv_obj_t *parent, int right = 1) {
  const auto m = metrics();
  const int keys = std::max(0, right), end = m.x + keys * (m.key + m.gap);
  return {glass_left(parent) + m.x + 4, m.y, std::max(1, overlay_card::screen_width() - m.x - 4 - end), m.key};
}
''')
        text = body(text, 'inline Rect title_room(lv_obj_t *title, const lv_obj_t *parent, int right) {', '''
inline Rect title_room(lv_obj_t *, const lv_obj_t *parent, int right) {
  return middle(parent, right);
}
''')
        text = body(text, 'inline void make_room(const lv_obj_t *parent, lv_obj_t *title, lv_obj_t *state, int right) {', '''
inline void make_room(const lv_obj_t *parent, lv_obj_t *title, lv_obj_t *state, int right) {
  if (!title) return;
  const auto room = middle(parent, right);
  const int end = state ? lv_obj_get_style_x(state, LV_PART_MAIN) + lv_obj_get_style_width(state, LV_PART_MAIN)
                        : lv_obj_get_style_x(title, LV_PART_MAIN) + lv_obj_get_style_width(title, LV_PART_MAIN);
  if (room.x + room.w < end) share_line(title, state, room);
}
''')
        text = swap(text, 'struct Key {\n', WAY_BACK.strip('\n') + '\n\nstruct Key {\n')
        # used before it stands there
        text = swap(text, '// A key a page puts in its bar after make() built it',
                    'inline void share_line(lv_obj_t *title, lv_obj_t *state, const Rect &room);\n\n// A key a page puts in its bar after make() built it')
        text = swap(text, '  bar.back = kit::key(\n', '  bar.back = back_key(kit::key(\n')
        text = swap(text, ".on_tap = back.handler, .user = back.user});", ".on_tap = back.handler, .user = back.user}));")
        text = swap(text, '{.lines = 0, .font = title_font, .align = LV_TEXT_ALIGN_CENTER}', '{.lines = 0, .font = title_font, .align = LV_TEXT_ALIGN_LEFT}')
        text = body(text, 'inline lv_obj_t *state_line(lv_obj_t *parent, const Bar &bar, const lv_font_t *font) {', '''
inline lv_obj_t *state_line(lv_obj_t *parent, const Bar &bar, const lv_font_t *font) {
  if (!bar.title || !font || !title_font) return nullptr;
  const auto m = metrics();
  auto *state = kit::words(parent, "", {.font = font, .ink = theme::MUTED, .align = LV_TEXT_ALIGN_RIGHT});
  int keys = 0;
  for (auto *k : bar.right) keys += k && !lv_obj_has_flag(k, LV_OBJ_FLAG_HIDDEN);
  // On the name's baseline.
  const int foot = m.y + (m.key + lv_font_get_line_height(title_font)) / 2 - title_font->base_line;
  const int line = lv_font_get_line_height(font);
  lv_obj_set_y(state, foot - line + font->base_line);
  lv_obj_set_height(state, line);
  share_line(bar.title, state, middle(parent, keys));
  rolling_line::roll(state);
  lv_obj_set_user_data(state, bar.title);  // drop_state() gives the name the whole line back
  return state;
}
''')
        return body(text, 'inline void drop_state(lv_obj_t *state) {', '''
inline void drop_state(lv_obj_t *state) {
  if (!state) return;
  lv_obj_add_flag(state, LV_OBJ_FLAG_HIDDEN);
  auto *title = static_cast<lv_obj_t *>(lv_obj_get_user_data(state));
  if (title)
    lv_obj_set_width(title, lv_obj_get_style_x(state, LV_PART_MAIN) + lv_obj_get_style_width(state, LV_PART_MAIN) -
                                lv_obj_get_style_x(title, LV_PART_MAIN));
}
''')

    edit('detail_bar.h', bar)

    # A card that is built again takes the key away from under a finger, and the press with it: it waits for the finger.
    edit('detail_lvgl.h', lambda t: body(t, 'inline void show_card_again() {', '''
inline bool finger_down() {
  for (auto *indev = lv_indev_get_next(nullptr); indev; indev = lv_indev_get_next(indev))
    if (lv_indev_get_state(indev) == LV_INDEV_STATE_PRESSED) return true;
  return false;
}
inline lv_timer_t *card_waits = nullptr;
inline void show_card_again() {
  lv_async_call(
      [](void *) {
        if (!finger_down()) {
          if (detail_shown()) show_detail(detail_index);
        } else if (!card_waits) {
          card_waits = lv_timer_create(
              [](lv_timer_t *timer) {
                if (finger_down()) return;
                card_waits = nullptr;
                lv_timer_delete(timer);
                if (detail_shown()) show_detail(detail_index);
              },
              30, nullptr);
        }
      },
      nullptr);
}
'''))
    edit('detail_show_lvgl.h', lambda t: swap(t, '''  auto *input = lv_indev_get_next(nullptr);
  if (input && lv_indev_get_state(input) == LV_INDEV_STATE_PRESSED) return;
  show_detail(index);
''', '''  if (finger_down()) show_card_again();
  else show_detail(index);
'''))
    # No hairline around a surface: the fill alone shows where it ends.
    edit('kit.cpp', lambda t: swap(t, '    lv_obj_set_style_border_width(o, 1, 0);\n', '    lv_obj_set_style_border_width(o, 0, 0);\n'))
    # The corrections of a touch panel measured before the rail stay right: they are in the panel's own readings, and only
    # the place where Tessera's part of the glass begins has moved.
    edit('cyd_calibration.cpp', lambda t: swap(t, '  bool valid = preference.load(&stored);\n', '''  bool valid = preference.load(&stored);
  if (stored.bounds[0] == 294) stored.bounds[0] = calibration.bounds[0];
'''))


SKY_WORDS = '''
static void lay_sky(View &v, Widgets &w, const Tile &t, const std::string &value, int) {
  // The home page's sky (outputs/AirCard770S-Tessera/rail.py): the time and the date at the left, the weather at the right.
  const lv_font_t *name = w.title_font, *note = w.value_font;
  const bool available = fresh() && t.available();
  const uint32_t ink = available ? tone::BRIGHT : theme::hex(theme::INK),
                 soft = available ? tone::BRIGHT : theme::hex(theme::MUTED);
  const auto when = now_time ? now_time() : esphome::ESPTime{};
  const int side = 14, room = v.w - 2 * side, date_y = v.h - 9 - high(note), day_y = date_y - high(name) + 2;
  v.disc = 0;
  v.percent = -1;
  v.row = false;
  v.words.clear();
  const auto put = [&](std::string text, const lv_font_t *font, int y, int width, lv_text_align_t align, uint32_t color) {
    if (!text.empty() && font)
      v.words.push_back({fit(std::move(text), font, width), font, align == LV_TEXT_ALIGN_LEFT ? side : v.w - side - width, y,
                         width, align, color, 0});
  };
  const lv_font_t *digits = sky_time_font ? sky_time_font : setpoint_font;
  put(time_text(when), digits, (day_y - high(digits)) / 2 + 3, room * 3 / 5, LV_TEXT_ALIGN_LEFT, ink);
  put(weekday_text(when), name, day_y, room / 2, LV_TEXT_ALIGN_LEFT, ink);
  if (when.is_valid()) {
    const std::string month = tr(txt::date_months + when.month - 1), day = std::to_string(when.day_of_month);
    put(screen_settings::current.clock_24h ? day + " " + month : month + " " + day, note, date_y, room / 2, LV_TEXT_ALIGN_LEFT, soft);
  }
  std::string says = available ? weather_text(t.state) : value;
  if (available && !t.extra().forecast.empty()) {
    const auto &today = t.extra().forecast.front();
    if (std::isfinite(today.high) && std::isfinite(today.low)) says += ", " + degrees(today.high) + " / " + degrees(today.low);
  }
  put(says, note, date_y, room * 3 / 5, LV_TEXT_ALIGN_RIGHT, soft);
  const lv_font_t *warm = sky_degrees_font ? sky_degrees_font : watch_value_font;
  if (available && std::isfinite(t.current))
    put(degrees(std::round(t.current)), warm, date_y - high(warm) + warm->base_line - 1, room / 2, LV_TEXT_ALIGN_RIGHT, ink);
  put("\U000F0493", mini_icon_font, 11, 24, LV_TEXT_ALIGN_RIGHT, soft);  // the settings (tile_tap_lvgl.h)
}
'''

TONES = '''
// ---- the rail's icons (outputs/AirCard770S-Tessera/rail.py): each in the colour of what is going on on its page. Red is
// danger, orange something open, amber a lamp, blue a machine at work; 0 where all is quiet.
inline std::vector<uint32_t> rail_tones() {
  std::vector<uint32_t> out(page_count(), 0);
  if (!model.configured || !fresh()) return out;
  std::vector<int> rank(out.size(), 0);
  std::array<Placement, TILES_MAX> placement;
  place(model, placement);
  for (size_t i = 0; i < model.count; ++i) {
    const Tile &t = model.tiles[i];
    const size_t page = placement[i].page;
    if (page >= out.size() || !t.available() || !t.active()) continue;
    int r = 0;
    uint32_t c = 0;
    if (t.domain() == Domain::BINARY_SENSOR) {
      const std::string &k = t.device_class;
      if (k == "smoke" || k == "gas" || k == "carbon_monoxide" || k == "moisture" || k == "safety" || k == "problem" ||
          k == "tamper" || k == "heat")
        r = 4, c = theme::dark ? 0xF97386 : 0xA8364B;
      else if (k == "door" || k == "window" || k == "garage_door" || k == "opening" || k == "lock")
        r = 3, c = theme::dark ? 0xFF9C5C : 0x97470F;
    } else if (t.domain() == Domain::LIGHT) {
      r = 2, c = theme::dark ? 0xF5BD3D : 0x7A5900;
    } else if (t.domain() == Domain::MEDIA_PLAYER) {
      if (t.state == "playing" || t.state == "buffering" || t.state == "on") r = 1, c = theme::dark ? 0xE8BBE6 : 0x725572;
    } else if (material_busy(t)) {
      r = 1, c = theme::dark ? 0x8AB4FF : 0x1A5FB0;
    }
    if (r > rank[page]) rank[page] = r, out[page] = c;
  }
  return out;
}
'''


GLANCE = '''// Standing up (rail.py): what a card's side edge has more than its upper one, so that all four are the same.
inline int upright_edge(const Widgets &w) {
  return std::max<int>(0, lv_obj_get_style_space_left(w.tile, LV_PART_MAIN) - lv_obj_get_style_space_top(w.tile, LV_PART_MAIN));
}
// A single tile of the home page (outputs/AirCard770S-Tessera/rail.py): the icon at the left, a small name over what the
// tile is there for, as large as there is room.
inline std::string glance_text(const Tile &t, const std::string &line) {
  if (!fresh() || !t.available()) return line;
  const auto whole = [](float v) { return std::to_string(static_cast<int>(std::lround(v))) + "°"; };
  if (tile_controls::degrees(t)) return std::isfinite(t.current) ? whole(t.current) : line;
  if (t.unit.rfind("°", 0) == 0) {
    char *end = nullptr;
    const float v = strtof(t.state.c_str(), &end);
    if (end && !*end && end != t.state.c_str() && std::isfinite(v)) return whole(v);
  }
  return line + (t.unit.empty() || !t.extra().state_word.empty() ? "" : t.unit == "%" ? t.unit : " " + t.unit);
}
inline void layout_glance(Widgets &w, const Tile &t, const TileLine &line, CardRoom room) {
  lv_obj_add_flag(w.slider, LV_OBJ_FLAG_HIDDEN);
  hide_panel(w);
  hide_extra(w);
  set_hidden(w.unit, true);
  const bool tall = standing_up && room.height >= 48;  // what it says beside the icon, and the name under both
  const int edge = tall ? upright_edge(w) : 0, circle = tall ? 32 : std::min(room.height, 38), x = circle + 8, width = std::max(1, room.width - x);
  set_hidden(w.circle, false);
  const int circle_y = tall ? edge : (room.height - circle) / 2;
  kit::place(w.circle, {0, circle_y, circle, circle});
  set_font(w.icon, w.icon_font);
  center_icon(w.icon);
  tile_picture_place(w, t, circle, 0, circle_y);
  const std::string text = glance_text(t, line.text);
  const lv_font_t *face = w.title_font;
  for (const lv_font_t *f : {watch_value_font, watch_font})
    if (f && face_covers(f, text) && text_width(text, f) <= width) {
      face = f;
      break;
    }
  const lv_font_t *name = w.value_font;
  const int name_h = lv_font_get_line_height(name), text_h = lv_font_get_line_height(face);
  if (tall) {
    set_font(w.title, name);
    set_text_align(w.title, LV_TEXT_ALIGN_LEFT);
    kit::place(w.title, {1, room.height - edge - name_h + name->base_line, room.width - 1, name_h});
    set_font(w.value, face);
    set_text_align(w.value, LV_TEXT_ALIGN_RIGHT);
    kit::place(w.value, {x, edge + (circle - text_h + face->base_line / 2) / 2, width, text_h});
    label(w.value, text);
    return;
  }
  const int top = (room.height - name_h - text_h + face->base_line / 2) / 2;
  set_font(w.title, name);
  set_text_align(w.title, LV_TEXT_ALIGN_LEFT);
  kit::place(w.title, {x, top, width, name_h});
  set_font(w.value, face);
  set_text_align(w.value, LV_TEXT_ALIGN_LEFT);
  kit::place(w.value, {x, top + name_h - 1, width, text_h});
  label(w.value, text);
}

'''


def home(folder):
    """The home page: a sky with the time on it over tiles of an even size."""
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()
        path.write_text(text)

    edit('fonts_lvgl.h', lambda t: swap(t, 'inline const lv_font_t *clock_font = nullptr;\n', '''inline const lv_font_t *clock_font = nullptr;
// The time and the temperature on the home page's sky (outputs/AirCard770S-Tessera/rail.py).
inline const lv_font_t *sky_time_font = nullptr, *sky_degrees_font = nullptr;
'''))
    edit('module_scene_tiles.cpp', lambda t: body(t, 'static void lay_sky(View &v, Widgets &w, const Tile &t, const std::string &value, int pad) {', SKY_WORDS))
    edit('redraw_lvgl.h', lambda t: swap(t, '(hour && model.tiles[i].domain() == Domain::WEATHER)',
                                         '(model.tiles[i].domain() == Domain::WEATHER && (hour || model.tiles[i].display == "sky"))'))
    edit('place_page_lvgl.h', lambda t: swap(t, '  // A bedside clock takes the whole page; its keys take', '''  // A page of four rows with a sky over the first two: the sky a little lower, the tiles under it a little taller.
  if (tile_grid && grid.rows == 4) {
    const auto *top = model.configured && shown[0] < model.count ? &model.tiles[shown[0]] : nullptr;
    const bool sky = top && top->domain() == Domain::WEATHER && top->display == "sky";
    // A page that needs only three gives them all of its height.
    bool last = false;
    for (size_t s = 0; model.configured && s < grid.slots() && s < shown.size(); ++s)
      if (shown[s] < model.count) last |= s / grid.columns + (model.tiles[shown[s]].full ? 4 : model.tiles[shown[s]].row_span()) > 3;
    std::array<int32_t, 4> rows;
    for (int r = 0; r < 4; ++r) rows[r] = sky ? LV_GRID_FR((standing_up ? r < 2 ? 50 : 70 : r < 2 ? 4 : 5)) : r < 3 || last ? LV_GRID_FR(1) : 0;
    if (!std::equal(rows.begin(), rows.end(), grid_rows_dsc.begin())) {
      std::copy(rows.begin(), rows.end(), grid_rows_dsc.begin());
      lv_obj_set_grid_dsc_array(tile_grid, grid_columns_dsc.data(), grid_rows_dsc.data());
      // The empty row takes no gap either: the third ends where the fourth would.
      static const int32_t foot = lv_obj_get_style_pad_bottom(tile_grid, LV_PART_MAIN);
      lv_obj_set_style_pad_bottom(tile_grid, rows[3] ? foot : foot - lv_obj_get_style_pad_row(tile_grid, LV_PART_MAIN), 0);
    }
  }
  // A bedside clock takes the whole page; its keys take'''))
    # Beside the rail a tile is narrower: its name gets the room its icon can spare, and a thermostat's line says the
    # temperature first and leaves "Now" out.
    edit('tile_widgets_lvgl.h', lambda t: swap(swap(t, 'return circle + ui::px(large ? 10 : 12); }', 'return circle + 8; }'),
        '  return !ui::large() && wide_name_font && room >= wide_name_room() ? wide_name_font : w.title_font;\n',
        '  return w.title_font;  // one size for every name on a page\n'))
    edit('tile_controls.h', lambda t: swap(t, '  parts &= ~drop;\n  std::string line;\n', '''  parts &= ~drop;
  if ((parts & CLIMATE_PART_ACTION) && (parts & CLIMATE_PART_NOW) && std::isfinite(t.current)) {
    const std::string doing = lower_case(t.extra().hvac_action);
    return temperature_text(t.current) + ", " +
           lower_case(climate_off(t) ? thermostat_mode_text(t, "off") : doing.empty() ? state_mode_text(t) : std::string(climate_action_text(doing)));
  }
  std::string line;
'''))
    edit('runtime_tiles.h', lambda t: swap(t, '#undef RUNTIME_TILES_PARTS\n', 'namespace runtime_tiles {' + TONES + '}  // namespace runtime_tiles\n#undef RUNTIME_TILES_PARTS\n'))
    edit('tile_layout_lvgl.h', lambda t: swap(
        swap(t, '// The large value ("watch"): a small icon and the name over', GLANCE + '// The large value ("watch"): a small icon and the name over'),
        '  if (form.watch) return layout_value(w, t, line, room);\n',
        '  if (form.watch) return w.wide ? layout_value(w, t, line, room) : layout_glance(w, t, line, room);\n'))


PARTS = '''
// ---- the shapes of the house's own dashboard (outputs/AirCard770S-Tessera/rail.py): a card in one tone with everything on
// it in shades of that tone, a slider with a standing handle in a gap, and keys joined to one group.
struct Shade {
  uint32_t ground, words, soft, quiet, pressed, key, on_key;
  kit::Tone plain() const { return {quiet, pressed, words, kit::Tone::NEVER}; }
  kit::Tone chosen() const { return {key, pressed, on_key, kit::Tone::NEVER}; }
};
inline Shade shade_of(const theme::material::Hue *hue) {
  using theme::hex;
  if (!hue) return {hex(theme::CARD), hex(theme::INK), hex(theme::MUTED), hex(theme::KEY), hex(theme::KEY_PRESSED), hex(theme::ACCENT), hex(theme::ON_ACCENT)};
  return {hue->tile, hue->words, theme::mix(hue->words, hue->tile, 200), theme::mix(hue->words, hue->tile, 41), theme::mix(hue->words, hue->tile, 90), hue->key, hue->on_key};
}
// A piece in one colour whose two ends have corners of their own.
inline void soft_piece(lv_layer_t *layer, const lv_area_t &at, int left, int right, lv_color_t colour) {
  const int w = lv_area_get_width(&at), h = lv_area_get_height(&at);
  if (w < 1 || h < 1) return;
  left = std::min(left, std::min(w, h) / 2);
  right = std::min(right, std::min(w, h) / 2);
  lv_draw_rect_dsc_t dsc;
  lv_draw_rect_dsc_init(&dsc);
  dsc.bg_opa = LV_OPA_COVER;
  dsc.bg_color = colour;
  dsc.radius = std::max(left, right);
  lv_draw_rect(layer, &dsc, &at);
  if (left == right) return;
  lv_area_t end = at;  // the end with the smaller corners once more, over the rounder one
  if (left > right) end.x1 += left;
  else end.x2 -= right;
  dsc.radius = std::min(left, right);
  lv_draw_rect(layer, &dsc, &end);
}
// ---- the slider: what is filled, the handle, and the rest, each a piece of its own. Its three colours are those of the
// parts of the LVGL slider under it, which draws nothing itself. `scale` lays a scale of colours under the handle.
constexpr int SLIDE_HANDLE = 4, SLIDE_AIR = 5, SLIDE_OVER = 5;
enum SlideScale : int { SLIDE_FILLS, SLIDE_WHITES, SLIDE_HUES };
struct SlideStop { uint8_t at; uint32_t colour; };
inline constexpr SlideStop SLIDE_WHITE_STOPS[] = {{0, 0xFF8C28}, {12, 0xFFA64D}, {26, 0xFFC27A}, {42, 0xFFD8A6}, {60, 0xFFE9D0}, {80, 0xFFF4EA}, {100, 0xDFE8FF}};
inline constexpr SlideStop SLIDE_HUE_STOPS[] = {{0, 0xFF4D4D}, {17, 0xFFF04D}, {33, 0x4DFF6A}, {50, 0x4DF3FF}, {67, 0x4D6AFF}, {83, 0xF04DFF}, {100, 0xFF4D4D}};
inline void slide_scale(lv_layer_t *layer, const lv_area_t &track, const SlideStop *stops, int count, int round) {
  const int w = lv_area_get_width(&track), from = track.x1 + round, span = w - 2 * round;
  lv_area_t cap = track;
  cap.x2 = track.x1 + 2 * round;
  soft_piece(layer, cap, round, 0, lv_color_hex(stops[0].colour));
  cap = track;
  cap.x1 = track.x2 - 2 * round;
  soft_piece(layer, cap, 0, round, lv_color_hex(stops[count - 1].colour));
  lv_draw_rect_dsc_t dsc;
  lv_draw_rect_dsc_init(&dsc);
  dsc.bg_opa = LV_OPA_COVER;
  dsc.bg_grad.dir = LV_GRAD_DIR_HOR;
  dsc.bg_grad.stops_count = 2;
  for (int i = 0; i + 1 < count; ++i) {
    dsc.bg_grad.stops[0] = {lv_color_hex(stops[i].colour), LV_OPA_COVER, 0};
    dsc.bg_grad.stops[1] = {lv_color_hex(stops[i + 1].colour), LV_OPA_COVER, 255};
    lv_area_t piece{from + span * stops[i].at / 100, track.y1, from + span * stops[i + 1].at / 100 - 1, track.y2};
    lv_draw_rect(layer, &dsc, &piece);
  }
}
inline void slide_draw(lv_event_t *e) {
  const int what = static_cast<int>(reinterpret_cast<intptr_t>(lv_event_get_user_data(e))), round = what & 0xFF, scale = what >> 8;
  auto *s = lv_event_get_current_target_obj(e);
  auto *layer = lv_event_get_layer(e);
  lv_area_t all;
  lv_obj_get_coords(s, &all);
  const int w = lv_area_get_width(&all), low = lv_slider_get_min_value(s), high = lv_slider_get_max_value(s);
  const int along = static_cast<int>(static_cast<int64_t>(lv_slider_get_value(s) - low) * w / std::max(1, high - low));
  const int at = all.x1 + std::clamp(along, SLIDE_HANDLE / 2, w - SLIDE_HANDLE / 2);
  const bool bare = lv_obj_has_state(s, LV_STATE_USER_1);  // nothing to stand at
  lv_area_t track = all;
  track.y1 += SLIDE_OVER;
  track.y2 -= SLIDE_OVER;
  if (scale) {
    const bool whites = scale == SLIDE_WHITES;
    slide_scale(layer, track, whites ? SLIDE_WHITE_STOPS : SLIDE_HUE_STOPS, 7, round);
    if (!bare) {
      lv_area_t gap = track;
      gap.x1 = at - SLIDE_HANDLE / 2 - SLIDE_AIR;
      gap.x2 = at + SLIDE_HANDLE / 2 + SLIDE_AIR - 1;
      soft_piece(layer, gap, 0, 0, lv_obj_get_style_bg_color(s, LV_PART_INDICATOR));
    }
  } else {
    lv_area_t first = track, rest = track;
    first.x2 = at - SLIDE_HANDLE / 2 - SLIDE_AIR - 1;
    rest.x1 = at + SLIDE_HANDLE / 2 + SLIDE_AIR;
    if (bare) rest = track;
    else if (lv_area_get_width(&first) >= 4) soft_piece(layer, first, round, 3, lv_obj_get_style_bg_color(s, LV_PART_INDICATOR));
    if (lv_area_get_width(&rest) >= 4) soft_piece(layer, rest, bare ? round : 3, round, lv_obj_get_style_bg_color(s, LV_PART_MAIN));
  }
  if (bare) return;
  lv_area_t handle = all;
  handle.x1 = at - SLIDE_HANDLE / 2;
  handle.x2 = handle.x1 + SLIDE_HANDLE - 1;
  soft_piece(layer, handle, 2, 2, lv_obj_get_style_bg_color(s, LV_PART_KNOB));
}
// `look.at` is the track; the handle stands out above and below it.
inline lv_obj_t *slide(kit::Slider look, SlideScale scale = SLIDE_FILLS, int round = 12) {
  look.at = {look.at.x, look.at.y - SLIDE_OVER, look.at.w, look.at.h + 2 * SLIDE_OVER};
  look.stub = false;
  look.handle = SLIDE_HANDLE;
  look.faded = LV_OPA_50;
  auto *s = kit::slider(detail_root, look);
  for (const lv_part_t part : {LV_PART_MAIN, LV_PART_INDICATOR, LV_PART_KNOB}) lv_obj_set_style_bg_opa(s, LV_OPA_TRANSP, part);
  lv_obj_add_event_cb(s, slide_draw, LV_EVENT_DRAW_MAIN, reinterpret_cast<void *>(static_cast<intptr_t>(round | scale << 8)));
  return s;
}
inline void slide_wear(lv_obj_t *s, uint32_t rest, uint32_t filled, uint32_t handle) {
  set_color(s, LV_STYLE_BG_COLOR, lv_color_hex(rest), LV_PART_MAIN);
  set_color(s, LV_STYLE_BG_COLOR, lv_color_hex(filled), LV_PART_INDICATOR);
  set_color(s, LV_STYLE_BG_COLOR, lv_color_hex(handle), LV_PART_KNOB);
}
inline void slide_bare(lv_obj_t *s, bool bare) {
  if (lv_obj_has_state(s, LV_STATE_USER_1) == bare) return;
  if (bare) lv_obj_add_state(s, LV_STATE_USER_1);
  else lv_obj_remove_state(s, LV_STATE_USER_1);
  lv_obj_invalidate(s);
}
// ---- keys joined to a group: round at its two ends, close together between them.
inline void joined_draw(lv_event_t *e) {
  const int ends = static_cast<int>(reinterpret_cast<intptr_t>(lv_event_get_user_data(e)));
  auto *key = lv_event_get_current_target_obj(e);
  lv_area_t at;
  lv_obj_get_coords(key, &at);
  soft_piece(lv_event_get_layer(e), at, ends & 0xFF, ends >> 8, lv_obj_get_style_bg_color(key, LV_PART_MAIN));
}
inline void joined(lv_obj_t *key, int left, int right) {
  lv_obj_set_style_radius(key, std::max(left, right), 0);
  if (left != right) lv_obj_add_event_cb(key, joined_draw, LV_EVENT_DRAW_MAIN, reinterpret_cast<void *>(static_cast<intptr_t>(left | right << 8)));
}
constexpr int JOINED_GAP = 2, JOINED_ROUND = 18, JOINED_CORNER = 6;
inline lv_obj_t *joined_key(const Rect &at, int i, int count, const kit::Tone &tone, const Does &does, bool pill = false) {
  auto *key = card_key({.at = at, .tone = tone, .radius = JOINED_CORNER}, does);
  const int round = std::min(JOINED_ROUND, at.h / 2);
  if (pill) joined(key, round, round);
  else joined(key, i == 0 ? round : JOINED_CORNER, i + 1 == count ? round : JOINED_CORNER);
  return key;
}
inline lv_obj_t *on_key_words(lv_obj_t *key, const std::string &text, int y, int w, const lv_font_t *font, uint32_t ink) {
  auto *o = kit::words(key, text, {.x = 0, .y = y, .w = w, .font = font, .ink = ink, .align = LV_TEXT_ALIGN_CENTER});
  lv_obj_remove_flag(o, LV_OBJ_FLAG_CLICKABLE);
  return o;
}
struct JoinedKey {
  std::string name, under;
  int arg = 0;
  bool chosen = false;
  const char *icon = nullptr;  // over the name
};
// A group to pick one of: each key as wide as its words and an equal share of what is left.
inline std::vector<lv_obj_t *> choices(const Rect &at, const std::vector<JoinedKey> &all, const Shade &s, CardTap tap, When when = When::LOCAL) {
  std::vector<lv_obj_t *> keys;
  const int count = static_cast<int>(all.size());
  if (!count) return keys;
  const lv_font_t *under = small_font ? small_font : detail_font, *name = label_font ? label_font : under, *icons = lamp_icon_font ? lamp_icon_font : mini_icon_font;
  const int room = at.w - JOINED_GAP * (count - 1);
  std::vector<int> wide(count);
  int sum = 0;
  const auto measure = [&] {
    sum = 0;
    for (int i = 0; i < count; ++i) sum += wide[i] = std::max({30, text_width(all[i].name, name), text_width(all[i].under, under)});
  };
  measure();
  if (sum + 6 * count > room) {
    name = under;
    measure();
  }
  // Equal keys wherever the widest word still fits in one.
  if (*std::max_element(wide.begin(), wide.end()) + 6 <= room / count) {
    std::fill(wide.begin(), wide.end(), room / count);
    sum = room;
  }
  const int name_h = lv_font_get_line_height(name);
  for (int i = 0, x = at.x; i < count; ++i) {
    const int w = i + 1 == count ? at.right() - x : sum <= room ? wide[i] + (room - sum) / count : room / count;
    const kit::Tone tone = all[i].chosen ? s.chosen() : s.plain();
    const uint32_t ink = all[i].chosen ? s.on_key : s.words;
    auto *key = joined_key({x, at.y, w, at.h}, i, count, tone, {tap, all[i].arg, when, when != When::LOCAL}, all[i].chosen);
    const int more = all[i].icon ? lv_font_get_line_height(icons) + 1 : all[i].under.empty() ? 0 : lv_font_get_line_height(under) - 1, y = (at.h - name_h - more) / 2;
    if (all[i].icon) on_key_words(key, all[i].icon, y, w, icons, ink);
    on_key_words(key, all[i].name, all[i].icon ? y + more : y, w, name, ink);
    if (!all[i].icon && !all[i].under.empty()) on_key_words(key, all[i].under, y + name_h - 1, w, under, ink);
    keys.push_back(key);
    x += w + JOINED_GAP;
  }
  return keys;
}
inline lv_obj_t *pill(const Rect &at, const char *icon, const std::string &words, const kit::Tone &tone, const Does &does) {
  return card_key({.at = at, .icon = icon, .words = words.c_str(), .font = detail_font, .icon_font = mini_icon_font ? mini_icon_font : detail_font,
                   .icon_ink = tone.ink, .tone = tone, .radius = at.h / 2}, does);
}
// The card every popup is: from the bar to the foot of the glass.
constexpr int BIG_X = 6, BIG_Y = 44, BIG_PAD = 10;
inline Rect big_card(const CardPage &page, const Shade &s) {
  opened.placed = true;
  const Rect at{BIG_X, BIG_Y, page.width - 2 * BIG_X, page.height - (standing_up ? 0 : BIG_X) - BIG_Y};
  lv_obj_remove_flag(kit::box(detail_root, {at, s.ground, 20}), LV_OBJ_FLAG_CLICKABLE);
  return {at.x + BIG_PAD, at.y + BIG_PAD, at.w - 2 * BIG_PAD, at.h - 2 * BIG_PAD};
}
// The icon on its rounded square, at the head of a card.
inline lv_obj_t *head_icon(const Rect &at, const char *icon, uint32_t ground, uint32_t ink) {
  const lv_font_t *font = tile_icon_font();
  auto *square = kit::box(detail_root, {at, ground, at.h * 10 / 32});
  lv_obj_remove_flag(square, LV_OBJ_FLAG_CLICKABLE);
  on_key_words(square, icon, (at.h - lv_font_get_line_height(font)) / 2, at.w, font, ink);
  return square;
}
'''


def parts(folder):
    """What the popups are made of."""
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()
        path.write_text(text)

    def keys(text):
        end = text.rindex('}  // namespace runtime_tiles')
        return text[:end] + 'inline const lv_font_t *lamp_icon_font = nullptr;  // the rail\'s icons, from the board\'s lambda\n' + PARTS.lstrip('\n') + text[end:]

    edit('card_keys_lvgl.h', keys)


LAMP = '''
// ---- the light's popup (outputs/AirCard770S-Tessera/rail.py), the dashboard's room card: how bright, off, its colour, and
// at the foot the room's lamps, of which one picked takes the whole card for itself. A room of lamps that only switch has
// a key for each of them instead.
SD_GLOBAL std::string lamp_one;           // the lamp that is picked; empty: all of them
inline int lamp_view = 0, lamp_page = 0;  // 1: its colours instead of its strength; which lamps the foot shows
inline lv_obj_t *lamp_glyph = nullptr;
inline Rect lamp_track;
constexpr int LAMP_PERCENT[] = {100, 60, 10}, LAMP_KELVIN[] = {4000, 2700, 2200};
inline bool lamp_mode(const Tile &t, std::initializer_list<const char *> modes) {
  for (const char *mode : modes)
    if (t.modes.find(mode) != std::string::npos) return true;
  return false;
}
// "Living Room Table Lamp Table Lamp" is the table lamp on the living room's own card: what its ID says after the room's,
// in the words Home Assistant has for it. A lamp whose name says something else keeps it.
inline std::string lamp_name(const Lamp &l, const std::string &group) {
  const std::string whole = l.name.empty() ? l.entity.substr(l.entity.find('.') + 1) : l.name;
  const std::string id = l.entity.substr(l.entity.find('.') + 1), room = group.substr(group.find('.') + 1);
  size_t same = 0;
  for (size_t i = 0; i < id.size() && i < room.size() && id[i] == room[i]; ++i)
    if (id[i] == '_') same = i + 1;
  std::string own = id.substr(same);
  for (char &c : own)
    if (c == '_') c = ' ';
  if (own.empty()) return whole;
  const auto low = [](std::string text) {
    for (char &c : text) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return text;
  };
  const size_t at = low(whole).rfind(own);
  if (at != std::string::npos) return whole.substr(at, own.size());
  if (l.name.size() < 31) return whole;  // not cut off on its way here
  bool first = true;
  for (char &c : own) {
    if (first) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
    first = c == ' ';
  }
  return own;
}
// "Desk Lamp" among the lamps of a room is "Desk".
inline std::string lamp_short(const Lamp &l, const std::string &group) {
  std::string name = lamp_name(l, group);
  for (const std::string word : {" Lamps", " Lamp", " Lights", " Light", " Floodlight"}) {
    const size_t at = name.find(word);
    if (at == std::string::npos || at == 0 || (at + word.size() < name.size() && name[at + word.size()] != ' ')) continue;
    name.erase(at, word.size());
    break;
  }
  return name.size() > 6 && name.compare(0, 6, "Light ") == 0 ? name.substr(6) : name;
}
inline const Lamp *lamp_picked(const Tile &t) {
  if (!lamp_one.empty())
    for (const auto &l : t.extra().lamps)
      if (l.entity == lamp_one) return &l;
  return nullptr;
}
// What the card is about: the lamp that is picked, or the light itself.
struct LampNow {
  bool on = false, gone = false, dims = true, white = false, colour = false, told = true;  // told: it says how bright it is
  int raw = 0, kelvin = 0, hue = 0, saturation = 0, low = 2000, high = 6500;
};
inline LampNow lamp_now(const Tile &t) {
  LampNow n;
  if (const Lamp *l = lamp_picked(t)) {
    n.gone = l->unavailable;
    n.on = l->on && !n.gone;
    n.dims = l->dimmable;
    n.white = l->temperature;
    n.colour = l->color;
    n.told = !n.dims || l->level > 0;
    n.raw = !n.on || !n.told ? 0 : n.dims ? std::clamp<int>(l->level, 1, 100) * 10 : 1000;
    n.kelvin = l->saturation == 100 ? 0 : l->kelvin;  // a colour just picked leaves the last white in the lamp
    n.hue = l->hue;
    n.saturation = l->saturation;
    n.low = group_page::kelvin_low(*l);
    n.high = group_page::kelvin_high(*l);
    return n;
  }
  n.gone = !fresh() || !t.available();
  n.on = !n.gone && t.state == "on";
  n.dims = tile_controls::light_dims(t);
  n.white = lamp_mode(t, {"color_temp"}) && t.max_kelvin > t.min_kelvin;
  n.colour = lamp_mode(t, {"hs", "rgb", "xy"});
  n.told = std::isfinite(t.brightness);
  n.raw = n.on && n.told ? std::max(10, slider_value(t)) : 0;
  n.kelvin = n.white && t.white && t.kelvin > 0 ? static_cast<int>(t.kelvin) : 0;
  n.hue = t.has_hs_color ? static_cast<int>(t.hue) : 0;
  n.saturation = t.has_hs_color ? static_cast<int>(t.saturation) : 0;
  if (n.white) n.low = static_cast<int>(t.min_kelvin), n.high = static_cast<int>(t.max_kelvin);
  return n;
}
// The light it gives, a little paler than it is, as the dashboard paints it; a lamp that names none is amber.
inline uint32_t lamp_light(const LampNow &n) {
  if (n.kelvin > 0) {
    const float k = std::clamp(n.kelvin, 1500, 6600) / 100.0f;
    const int g = std::clamp(static_cast<int>(99.47f * std::log(k) - 161.12f), 0, 255), b = k <= 19 ? 0 : std::clamp(static_cast<int>(138.52f * std::log(k - 10) - 305.04f), 0, 255);
    return theme::mix(0xFF0000u | static_cast<uint32_t>(g) << 8 | static_cast<uint32_t>(b), 0xFFFFFF, 170);
  }
  if (n.saturation >= 10) return tile_controls::lamp_color(n.hue, n.saturation);
  return theme::material::hue(theme::material::YELLOW).key;
}
// The slider's handle: by day the lamp's own colour would hardly show on the pale card.
inline uint32_t lamp_handle(const LampNow &n) { return theme::dark ? lamp_light(n) : theme::material::hue(theme::material::YELLOW).key; }
inline const theme::material::Hue *lamp_hue(bool on) { return on ? &theme::material::hue(theme::material::YELLOW) : nullptr; }

// ---- what its keys and sliders ask for
inline void lamp_level(Tile &t, int percent) {
  if (const Lamp *l = lamp_picked(t)) {
    const std::string lamp = l->entity, value = std::to_string(percent);
    wish_part(t.entity, optimistic::Field::LAMP_LEVEL, lamp, value, "light.turn_on", "brightness_pct", value, false);
    return;
  }
  const std::string bright = std::to_string((percent * 255 + 50) / 100);
  wish(t, optimistic::Field::BRIGHTNESS, bright, "light.turn_on", "brightness", bright);
}
inline void lamp_white(Tile &t, int kelvin, int percent = 0) {
  const std::string value = std::to_string(kelvin);
  if (const Lamp *l = lamp_picked(t)) {
    const std::string lamp = l->entity;
    wish_part(t.entity, optimistic::Field::LAMP_KELVIN, lamp, value, "light.turn_on", "color_temp_kelvin", value, false);
    if (percent) lamp_level(t, percent);
  } else if (percent) {
    wish(t, optimistic::Field::KELVIN, value, "light.turn_on", "color_temp_kelvin", value, "", "", false, "brightness", std::to_string((percent * 255 + 50) / 100));
  } else {
    wish(t, optimistic::Field::KELVIN, value, "light.turn_on", "color_temp_kelvin", value);
  }
}
inline void lamp_hue_to(Tile &t, int hue) {
  const std::string value = std::to_string(hue), pair = "[" + value + ", 100]";
  if (const Lamp *l = lamp_picked(t)) {
    const std::string lamp = l->entity;
    wish_part(t.entity, optimistic::Field::LAMP_HUE, lamp, value, "light.turn_on", "hs_color", pair, true);
  } else {
    wish(t, optimistic::Field::HUE, value, "light.turn_on", "hs_color", pair, "", "", true);
  }
}
inline void lamp_flip(Tile &t, const std::string &lamp, bool on) {
  wish_part(t.entity, optimistic::Field::LAMP_ON, lamp, on ? "1" : "0", on ? "light.turn_on" : "light.turn_off", "", "", false);
}
inline void lamp_power(Tile &t, int) {
  if (const Lamp *l = lamp_picked(t)) lamp_flip(t, std::string(l->entity), !l->on);
  else toggle_wish(t);
}
inline void lamp_all(Tile &t, int on) {
  if ((t.state == "on") != (on == 1)) toggle_wish(t);
  else action(on ? "light.turn_on" : "light.turn_off", t.entity, "", "");  // some are on, and all are asked for
}
inline void lamp_member(Tile &t, int i) {
  const auto &lamps = t.extra().lamps;
  if (i >= 0 && i < static_cast<int>(lamps.size()) && !lamps[i].unavailable) lamp_flip(t, std::string(lamps[i].entity), !lamps[i].on);
}
inline void lamp_pick(Tile &t, int i) {
  const auto &lamps = t.extra().lamps;
  if (i == -2) lamp_page += 1;
  else if (i >= 0 && i < static_cast<int>(lamps.size())) lamp_one = lamps[i].entity;
  else lamp_one.clear();
  redraw_detail();
}
inline void lamp_colours(Tile &, int) {
  lamp_view = 1;
  redraw_detail();
}
inline bool lamp_back() {
  if (!lamp_view) return false;
  lamp_view = 0;
  redraw_detail();
  return true;
}
inline void lamp_scene(Tile &t, int i) {
  const LampNow n = lamp_now(t);
  if (n.white) lamp_white(t, std::clamp(LAMP_KELVIN[i], n.low, n.high), LAMP_PERCENT[i]);
  else lamp_level(t, LAMP_PERCENT[i]);
}
inline bool lamp_scene_is(const LampNow &n, int i) {
  return n.on && std::abs(n.raw - LAMP_PERCENT[i] * 10) <= 25 && (!n.white || (n.kelvin > 0 && std::abs(n.kelvin - std::clamp(LAMP_KELVIN[i], n.low, n.high)) <= 150));
}

// ---- the slider and what is said over it
inline void lamp_say(const LampNow &n, int raw) {
  if (light_value) label(light_value, n.gone ? std::string(tr(txt::ha_unavailable)) : raw > 0 ? screen_text::percent(std::max(1, (raw + 5) / 10)) : std::string(tr(n.on ? txt::ha_on : txt::ha_off)));
  if (lamp_glyph) set_hidden(lamp_glyph, lamp_track.w * raw / 1000 < 44);
}
inline void lamp_slider_event(lv_event_t *e) {
  const auto code = lv_event_get_code(e);
  if ((code != LV_EVENT_VALUE_CHANGED && code != LV_EVENT_RELEASED) || detail_index >= model.count) return;
  auto *slider = lv_event_get_target_obj(e);
  auto &t = model.tiles[detail_index];
  const int raw = std::clamp<int>(lv_slider_get_value(slider), 0, 1000);
  LampNow n = lamp_now(t);
  if (code == LV_EVENT_VALUE_CHANGED) {
    if (lv_slider_get_value(slider) != raw) lv_slider_set_value(slider, raw, LV_ANIM_OFF);
    const uint32_t light = lamp_light(n);
    slide_bare(slider, false);
    set_color(slider, LV_STYLE_BG_COLOR, lv_color_hex(light), LV_PART_INDICATOR);
    set_color(slider, LV_STYLE_BG_COLOR, lv_color_hex(lamp_handle(n)), LV_PART_KNOB);
    lamp_say(n, std::max(10, raw));
  } else if (screen_input::touch_guard.accept_slider(esphome::millis(), 380)) {
    // A lamp's own strength, or the light's as its tile's slider sends it.
    if (lamp_picked(t)) lamp_level(t, std::max(1, (raw + 5) / 10));
    else commit_slider(detail_index, raw);
  }
}
inline void lamp_slider_paint(lv_obj_t *slider, const Tile &t, const CardPart &) {
  const LampNow n = lamp_now(t);
  const Shade s = shade_of(lamp_hue(n.on));
  if (lv_obj_has_state(slider, LV_STATE_PRESSED)) return;
  slide_wear(slider, s.quiet, n.on ? lamp_light(n) : s.quiet, n.on ? lamp_handle(n) : s.soft);
  if (lv_slider_get_value(slider) != n.raw) lv_slider_set_value(slider, n.raw, LV_ANIM_OFF);
  slide_bare(slider, n.on && !n.told);
  lamp_say(n, n.raw);
}
inline void lamp_white_event(lv_event_t *e) {
  if (lv_event_get_code(e) == LV_EVENT_VALUE_CHANGED) return slide_bare(lv_event_get_target_obj(e), false);
  if (lv_event_get_code(e) != LV_EVENT_RELEASED || detail_index >= model.count || !screen_input::touch_guard.accept_slider(esphome::millis(), 380)) return;
  auto &t = model.tiles[detail_index];
  const LampNow n = lamp_now(t);
  lamp_white(t, std::clamp<int>(lv_slider_get_value(lv_event_get_target_obj(e)) / 50 * 50, n.low, n.high));
}
inline void lamp_white_paint(lv_obj_t *slider, const Tile &t, const CardPart &) {
  const LampNow n = lamp_now(t);
  if (lv_obj_has_state(slider, LV_STATE_PRESSED)) return;
  if (n.kelvin > 0 && lv_slider_get_value(slider) != n.kelvin) lv_slider_set_value(slider, n.kelvin, LV_ANIM_OFF);
  slide_bare(slider, !n.on || n.kelvin <= 0);
}
inline void lamp_hue_event(lv_event_t *e) {
  if (lv_event_get_code(e) == LV_EVENT_VALUE_CHANGED) return slide_bare(lv_event_get_target_obj(e), false);
  if (lv_event_get_code(e) != LV_EVENT_RELEASED || detail_index >= model.count || !screen_input::touch_guard.accept_slider(esphome::millis(), 380)) return;
  lamp_hue_to(model.tiles[detail_index], std::clamp<int>(lv_slider_get_value(lv_event_get_target_obj(e)), 0, 360));
}
inline void lamp_hue_paint(lv_obj_t *slider, const Tile &t, const CardPart &) {
  const LampNow n = lamp_now(t);
  if (lv_obj_has_state(slider, LV_STATE_PRESSED)) return;
  const bool coloured = n.on && n.kelvin <= 0 && n.saturation >= 10;
  if (coloured && lv_slider_get_value(slider) != n.hue) lv_slider_set_value(slider, n.hue, LV_ANIM_OFF);
  slide_bare(slider, !coloured);
}
inline std::string lamp_state(const Lamp &l) {
  return l.unavailable ? std::string("Away") : !l.on ? std::string(tr(txt::ha_off)) : l.dimmable && l.level ? screen_text::percent(l.level) : std::string(tr(txt::ha_on));
}
inline void lamp_state_paint(lv_obj_t *line, const Tile &t, const CardPart &part) {
  for (const auto &l : t.extra().lamps)
    if (l.entity == part.value) label(line, lamp_state(l));
}
inline int lamps_on(const Tile &t) {
  int on = 0;
  for (const auto &l : t.extra().lamps) on += l.on && !l.unavailable;
  return on;
}
// The lamps worth a key: those that answer, or all where none does.
inline std::vector<int> lamps_there(const Tile &t) {
  std::vector<int> all, there;
  const auto &lamps = t.extra().lamps;
  for (int i = 0; i < static_cast<int>(lamps.size()); ++i) {
    all.push_back(i);
    if (!lamps[i].unavailable) there.push_back(i);
  }
  return there.empty() ? all : there;
}
// Of more than fit the ones of this turn, and a key to the next.
inline bool lamps_turn(std::vector<int> &there, int most) {
  const int count = static_cast<int>(there.size());
  if (count <= most) return false;
  const int each = most - 1, turns = (count + each - 1) / each, from = lamp_page % turns * each;
  there = std::vector<int>(there.begin() + from, there.begin() + std::min(count, from + each));
  return true;
}
// Four beside "All", or fewer with "More" where their names need the room.
inline int lamps_fit(const Tile &t, const std::vector<int> &there, int room) {
  const lv_font_t *font = small_font ? small_font : detail_font;
  const auto need = [&](const std::string &word) { return std::max(30, text_width(word, font)) + 6 + JOINED_GAP; };
  const int count = static_cast<int>(there.size());
  for (int most = 4; most > 2; --most) {
    const bool more = count > most;
    const int each = more ? most - 1 : most;
    bool fits = true;
    for (int from = 0; from < count && fits; from += each) {
      int sum = need("All") + (more ? need("More") : 0);
      for (int i = from; i < std::min(count, from + each); ++i) sum += need(lamp_short(t.extra().lamps[there[i]], t.entity));
      fits = sum - JOINED_GAP <= room;
    }
    if (fits) return most;
  }
  return 3;
}
inline uint32_t lamp_card_shape(const Tile &t) {
  Fingerprint f;
  f.add(t.entity);
  f.add(t.modes);
  f.add(t.state);
  f.write(fresh() && t.available());
  for (const auto &l : t.extra().lamps) {
    f.add(l.entity);
    f.write(l.unavailable ? 'u' : l.on ? '1' : '0');
    f.write(l.dimmable ? 'd' : 's');
  }
  f.add(lamp_one);
  f.write(static_cast<char>('0' + lamp_view));
  f.write(static_cast<char>('0' + lamp_page % 10));
  return f.value;
}

// ---- the card
inline void lamp_head(const Rect &in, const std::string &name, const Shade &s, const lv_font_t *value) {
  const lv_font_t *words = control_font ? control_font : detail_font;
  const int high = 28, half = in.w * 3 / 5;
  kit::words(detail_root, name, {.x = in.x + 2, .y = in.y + (high - lv_font_get_line_height(words)) / 2 - 2, .w = half, .font = words, .ink = s.words});
  light_value = kit::words(detail_root, "", {.x = in.x + half, .y = in.y + (high - lv_font_get_line_height(value)) / 2 - 2, .w = in.w - half - 2, .font = value, .ink = s.words, .align = LV_TEXT_ALIGN_RIGHT});
}
inline void lamp_scenes(const Rect &at, const LampNow &n, const Shade &s) {
  static const char *const NAMES[] = {"Bright", "Relax", "Night"};
  std::vector<JoinedKey> all;
  for (int i = 0; i < 3; ++i) all.push_back({NAMES[i], "", i, lamp_scene_is(n, i)});
  choices(at, all, s, lamp_scene, When::WISH);
}
// Its whites, its colours, and three that are always right.
inline void render_lamp_colours(const CardPage &page) {
  auto &t = page.t;
  const LampNow n = lamp_now(t);
  const Shade s = shade_of(lamp_hue(n.on));
  const Rect in = big_card(page, s);
  const Lamp *one = lamp_picked(t);
  if (auto *line = detail_bar::state_line(detail_root, page.bar, detail_font)) label(line, one ? lamp_name(*one, t.entity) : t.extra().lamps.empty() ? std::string("Color") : std::string("All lamps"));
  const lv_font_t *small = label_font ? label_font : small_font;
  const int line = lv_font_get_line_height(small), foot = 38, strips = n.white && n.colour ? 2 : 1, room = in.h - foot - 14, each = room / strips;
  int y = in.y;
  const auto strip = [&](const char *name, bool whites) {
    const int high = std::min(40, each - line - 16);
    kit::words(detail_root, name, {.x = in.x + 2, .y = y, .w = in.w, .font = small, .ink = s.words});
    auto *o = slide({.at = {in.x, y + line + 9, in.w, high},
                     .low = whites ? n.low : 0, .high = whites ? n.high : 360, .value = whites ? std::max(n.low, n.kelvin) : n.hue,
                     .enabled = !n.gone, .on_move = whites ? lamp_white_event : lamp_hue_event},
                    whites ? SLIDE_WHITES : SLIDE_HUES);
    slide_wear(o, s.quiet, s.ground, 0xFFFFFF);
    card_bind(o, t, whites ? lamp_white_paint : lamp_hue_paint);
    y += each;
  };
  if (n.white) strip("White, warm to cool", true);
  if (n.colour) strip("Color", false);
  lamp_scenes({in.x, in.bottom() - foot, in.w, foot}, n, s);
  card_shaped(t, lamp_card_shape);
}
// Lamps that only switch: a key for each, in one row, or two of them from four on.
inline void render_switch_lamps(const CardPage &page) {
  auto &t = page.t;
  const bool away = !fresh() || !t.available(), lit = !away && (t.state == "on" || lamps_on(t) > 0);
  const Shade s = shade_of(lamp_hue(lit));
  const Rect in = big_card(page, s);
  const auto &lamps = t.extra().lamps;
  const int on = lamps_on(t), all = static_cast<int>(lamps.size());
  lamp_head(in, all ? "All lamps" : "Lamp", s, all ? (label_font ? label_font : detail_font) : (watch_value_font ? watch_value_font : detail_font));
  label(light_value, away ? std::string(tr(txt::ha_unavailable)) : !all ? std::string(tr(lit ? txt::ha_on : txt::ha_off)) : on ? std::to_string(on) + " of " + std::to_string(all) + " on" : "All off");
  int y = in.y + 32;
  if (!all) {
    pill({in.x, y, in.w, 56}, "\\U000F0425", lit ? "Turn off" : "Turn on", lit ? s.chosen() : s.plain(), {lamp_power, 0, When::WISH});
    card_shaped(t, lamp_card_shape);
    return;
  }
  const int high = 36;
  if (all > 1) {
    const int half = (in.w - JOINED_GAP) / 2;
    for (int i = 0; i < 2; ++i) {
      auto *key = joined_key({in.x + i * (half + JOINED_GAP), y, half, high}, i, 2, s.plain(), {lamp_all, 1 - i, When::WISH});
      on_key_words(key, i ? "All off" : "All on", (high - lv_font_get_line_height(detail_font)) / 2, half, detail_font, s.words);
    }
    y += high + 8;
  }
  auto there = lamps_there(t);
  const bool more = lamps_turn(there, 6);
  const int count = static_cast<int>(there.size()) + more, rows = count > 3 ? 2 : 1, cols = (count + rows - 1) / rows, gap = 6;
  const int w = (in.w - (cols - 1) * gap) / cols, h = (in.bottom() - y - (rows - 1) * gap) / rows;
  const lv_font_t *icons = mini_icon_font ? mini_icon_font : detail_font, *name = label_font ? label_font : detail_font, *small = small_font ? small_font : name;
  const int icon_h = lv_font_get_line_height(icons), name_h = lv_font_get_line_height(name), small_h = lv_font_get_line_height(small);
  for (int i = 0; i < count; ++i) {
    const bool next = more && i + 1 == count;
    const Rect at{in.x + i % cols * (w + gap), y + i / cols * (h + gap), i % cols + 1 == cols ? in.w - (cols - 1) * (w + gap) : w, h};
    if (next) {
      on_key_words(card_key({.at = at, .tone = s.plain(), .radius = 14}, {lamp_pick, -2, When::LOCAL}), "More", (h - name_h) / 2, at.w, name, s.words);
      continue;
    }
    const Lamp &l = lamps[there[i]];
    const bool shines = l.on && !l.unavailable;
    const uint32_t ink = shines ? shade_of(lamp_hue(true)).on_key : s.words;
    auto *key = card_key({.at = at, .tone = shines ? shade_of(lamp_hue(true)).chosen() : s.plain(), .radius = 14, .enabled = !l.unavailable}, {lamp_member, there[i], When::WISH});
    const char *bulb = shines ? "\\U000F0335" : "\\U000F0335";
    if (rows == 1 && h >= icon_h + name_h + small_h + 8) {  // the bulb over its name
      const int top = (h - icon_h - name_h - small_h - 6) / 2;
      on_key_words(key, bulb, top, at.w, icons, ink);
      on_key_words(key, lamp_short(l, t.entity), top + icon_h + 6, at.w, name, ink);
      on_key_words(key, lamp_state(l), top + icon_h + 6 + name_h, at.w, small, ink);
    } else {
      const bool beside = at.w >= 96;
      const int left = beside ? 10 + icon_h + 6 : 6, top = (h - name_h - small_h) / 2;
      if (beside) lv_obj_remove_flag(kit::words(key, bulb, {.x = 10, .y = (h - icon_h) / 2, .font = icons, .ink = ink}), LV_OBJ_FLAG_CLICKABLE);
      for (int k = 0; k < 2; ++k)
        lv_obj_remove_flag(kit::words(key, k ? lamp_state(l) : lamp_short(l, t.entity),
                                      {.x = left, .y = top + k * name_h, .w = at.w - left - 6, .font = k ? small : name, .ink = ink, .align = beside ? LV_TEXT_ALIGN_LEFT : LV_TEXT_ALIGN_CENTER}),
                           LV_OBJ_FLAG_CLICKABLE);
    }
  }
  card_shaped(t, lamp_card_shape);
}
inline void render_light_detail(const CardPage &page) {
  auto &t = page.t;
  lamp_glyph = nullptr;
  if (t.domain() != Domain::LIGHT) return render_light_detail_tall(page);
  light_value = nullptr;
  if (opened.status) {  // the card says it
    detail_bar::drop_state(opened.status);
    opened.status = nullptr;
  }
  if (!lamp_picked(t)) lamp_one.clear();
  if (!tile_controls::light_dims(t)) return render_switch_lamps(page);
  const LampNow n = lamp_now(t);
  if (lamp_view && (n.white || n.colour)) return render_lamp_colours(page);
  lamp_view = 0;
  const Shade s = shade_of(lamp_hue(n.on));
  const Rect in = big_card(page, s);
  const auto &lamps = t.extra().lamps;
  const Lamp *one = lamp_picked(t);
  lamp_head(in, one ? lamp_name(*one, t.entity) : lamps.size() > 1 ? std::string("All lamps") : std::string("Brightness"), s, watch_value_font ? watch_value_font : detail_font);
  const int foot = 40, keys = 36, high = in.h - 33 - 11 - keys - 8 - foot, y = in.y + 33;
  lamp_track = {in.x, y, in.w, high};
  if (n.dims) {
    auto *slider = slide({.at = lamp_track, .value = n.raw, .enabled = !n.gone, .on_move = lamp_slider_event});
    const lv_font_t *icons = mini_icon_font ? mini_icon_font : detail_font;
    lamp_glyph = kit::icon(detail_root, "\\U000F0335", {.x = in.x + 10, .y = y + (high - lv_font_get_line_height(icons)) / 2, .font = icons, .ink = 0x2A1A05});
    lv_obj_remove_flag(lamp_glyph, LV_OBJ_FLAG_CLICKABLE);
    card_bind(slider, t, lamp_slider_paint);
  } else {
    const lv_font_t *words = label_font ? label_font : detail_font;
    label(light_value, lamp_state(*one));
    kit::words(detail_root, "This lamp only turns on and off", {.x = in.x + 2, .y = y + (high - lv_font_get_line_height(words)) / 2, .w = in.w, .font = words, .ink = s.soft});
  }
  const int row = in.bottom() - foot - 8 - keys, half = (in.w - 6) / 2;
  const bool coloured = n.white || n.colour;
  pill({in.x, row, coloured ? half : in.w, keys}, "\\U000F0425", n.on ? "Turn off" : "Turn on", s.plain(), {lamp_power, 0, When::WISH});
  if (coloured) pill({in.x + half + 6, row, in.w - half - 6, keys}, "\\U000F03D8", "Color", s.plain(), {lamp_colours, 0, When::LOCAL});
  const Rect at{in.x, in.bottom() - foot, in.w, foot};
  if (lamps.size() < 2) {
    lamp_scenes(at, n, s);
  } else {
    auto there = lamps_there(t);
    const bool more = lamps_turn(there, lamps_fit(t, there, in.w));
    const int on = lamps_on(t);
    std::vector<JoinedKey> all{{"All", on ? std::to_string(on) + " on" : std::string(tr(txt::ha_off)), -1, !one}};
    for (const int i : there) all.push_back({lamp_short(lamps[i], t.entity), lamp_state(lamps[i]), i, one == &lamps[i]});
    if (more) all.push_back({"More", "", -2, false});
    const auto made = choices(at, all, s, lamp_pick);
    for (size_t i = 0; i < there.size(); ++i) card_bind(lv_obj_get_child(made[i + 1], 1), t, lamp_state_paint, lamps[there[i]].entity);
  }
  card_shaped(t, lamp_card_shape);
}
'''


def lamp(folder):
    """The light's popup. A fan keeps Tessera's own."""
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()
        path.write_text(text)

    def card(text):
        text = swap(text, 'inline void render_light_detail(const CardPage &page) {', 'inline void render_light_detail_tall(const CardPage &page) {')
        end = text.rindex('}  // namespace runtime_tiles')
        return text[:end] + LAMP.lstrip('\n') + text[end:]

    edit('light_card_lvgl.h', card)
    edit('tile_words_lvgl.h', lambda t: swap(t, '  if (!tile.icon.empty()) return tile.icon.c_str();\n',
        '  if (tile.domain() == Domain::LIGHT && (tile.icon.empty() || tile.icon == "\\U000F1253")) return "\\U000F0335";\n  if (!tile.icon.empty()) return tile.icon.c_str();\n'))
    edit('card_kinds_lvgl.h', lambda t: swap(t, '     .own_state = true,\n     .forget = [] { light_value = nullptr; }},', '''     .own_state = true,
     .start = [](const Tile &) { lamp_one.clear(); lamp_view = lamp_page = 0; },
     .back = lamp_back,
     .forget = [] { light_value = lamp_glyph = nullptr; }},'''))
    # A light with a colour opens the same popup; its colours are a key there. On its tile the bulb switches it and the
    # rest of the tile opens the popup.
    edit('tile_tap_lvgl.h', lambda t: swap(swap(t, '    colour_open(tile);\n    return;\n', '    show_detail(index);\n    return;\n'),
        'inline void tap_entity(Widgets &w, Tile &t, bool held) {\n  if (!fresh()) return;\n', '''inline void tap_entity(Widgets &w, Tile &t, bool held) {
  if (!fresh()) return;
  lv_point_t finger;
  if (!held && t.domain() == Domain::LIGHT && t.tap == "auto" && w.circle && finger_at(finger)) {
    lv_area_t bulb, tile;
    lv_obj_get_coords(w.circle, &bulb);
    lv_obj_get_coords(w.tile, &tile);
    held = bulb.x1 > (tile.x1 + tile.x2) / 2 && finger.x < bulb.x1 - 8;
  }
'''))
    edit('tile_layout_lvgl.h', lambda t: swap(swap(t, 'inline void layout_row(Widgets &w, const Tile &t, const CardForm &form, const TileLine &line, CardRoom room) {\n',
        '''inline void layout_row(Widgets &w, const Tile &t, const CardForm &form, const TileLine &line, CardRoom room);
// A light's tile as the dashboard has it (rail.py): what it is and how it is at the left, the bulb that switches it at the
// right.
inline void layout_lamp(Widgets &w, const Tile &t, const CardForm &form, const TileLine &line, CardRoom room) {
  layout_row(w, t, form, line, room);
  const int circle = std::min(room.height, 34), x = room.width - circle, y = (room.height - circle) / 2, wide = std::max(1, x - 5);
  lv_obj_set_size(w.circle, circle, circle);
  lv_obj_set_pos(w.circle, x, y);
  tile_picture_place(w, t, circle, x, y);
  for (auto *o : {w.title, w.value}) {
    lv_obj_set_x(o, 2);
    lv_obj_set_width(o, wide);
  }
  fit_line(w, t, line, wide);
}
// Standing up a single card is too narrow for a name beside an icon: the name has the whole width, and the icon stands
// under it at the right.
inline void layout_upright(Widgets &w, const Tile &t, const CardForm &form, const TileLine &line, CardRoom room) {
  layout_row(w, t, form, line, room);
  const int edge = upright_edge(w), title_h = line_height(w.title), value_h = line_height(w.value);
  const int circle = std::clamp(room.height - 2 * edge - title_h - 1, 26, 34), x = room.width - circle, y = room.height - edge - circle;
  lv_obj_set_size(w.circle, circle, circle);
  lv_obj_set_pos(w.circle, x, y);
  tile_picture_place(w, t, circle, x, y);
  const int top = edge - 1, under = top + title_h + head_gap(), wide = under + value_h > y ? x - 4 : room.width - 1;
  lv_obj_set_pos(w.title, 1, top);
  lv_obj_set_width(w.title, room.width - 1);
  lv_obj_set_pos(w.value, 1, under);
  lv_obj_set_width(w.value, wide);
  fit_line(w, t, line, wide);
}
inline void layout_row(Widgets &w, const Tile &t, const CardForm &form, const TileLine &line, CardRoom room) {
'''), '  layout_row(w, t, form, line, room);\n}\n}  // namespace runtime_tiles', '''  if (standing_up && !w.wide && !form.slider && !form.graph && !form.panel) return layout_upright(w, t, form, line, room);
  if (t.domain() == Domain::LIGHT && !form.slider && !form.graph && !form.panel) return layout_lamp(w, t, form, line, room);
  layout_row(w, t, form, line, room);
}
}  // namespace runtime_tiles'''))


WARMTH = '''
// ---- a thermostat's popup (outputs/AirCard770S-Tessera/rail.py), the dashboard's climate card in the colour of what it
// does: the room's temperature large, what it is set to between - and +, and at the foot the house's other thermostats,
// or this one's modes where it has more than one. One with more than that keeps Tessera's.
inline void show_card_again();
inline const theme::material::Hue *warmth_hue(const Tile &t) {
  const std::string &doing = t.extra().hvac_action;
  if (!fresh() || !t.available() || tile_controls::climate_off(t) || doing == "idle" || doing == "off") return nullptr;
  return &theme::material::hue(doing == "cooling" || t.state == "cool" ? theme::material::BLUE
                               : t.state == "heat"                     ? theme::material::ORANGE
                                                                       : theme::material::MINT);
}
inline std::string warmth_now(const Tile &t) {
  return std::isfinite(t.current) ? std::to_string(static_cast<int>(std::lround(t.current))) + "°" : std::string("--");
}
inline void warmth_now_paint(lv_obj_t *number, const Tile &t, const CardPart &) { label(number, warmth_now(t)); }
inline void warmth_step_paint(lv_obj_t *key, const Tile &t, const CardPart &part) {
  climate_limit_paint(key, t, part);
  kit::wear(key, shade_of(warmth_hue(t)).plain());
}
inline bool warmth_unset(const Tile &t) { return tile_controls::climate_off(t) && !std::isfinite(tile_controls::edit_target(t)); }
inline void warmth_number_paint(lv_obj_t *number, const Tile &t, const CardPart &) {
  label(number, warmth_unset(t) ? std::string(tr(txt::ha_off)) : climate_number_text(t));
}
inline void warmth_goal_paint(lv_obj_t *line, const Tile &t, const CardPart &) {
  label(line, tile_controls::climate_off(t) || warmth_unset(t) ? std::string() : "to " + climate_number_text(t));
}
// The thermostats of the house, each once, in the order of the pages.
inline std::vector<int> warmth_zones() {
  std::vector<int> all;
  for (unsigned i = 0; i < model.count; ++i) {
    const Tile &o = model.tiles[i];
    if (o.domain() != Domain::CLIMATE || std::any_of(all.begin(), all.end(), [&](int k) { return model.tiles[k].entity == o.entity; })) continue;
    all.push_back(static_cast<int>(i));
  }
  return all;
}
inline uint32_t warmth_house() {
  Fingerprint f;
  for (const int i : warmth_zones()) f.add(warmth_now(model.tiles[i]));
  return f.value;
}
inline uint32_t warmth_house_shown = 0;
inline void warmth_tick(Tile &) {
  if (warmth_house_shown && warmth_house_shown != warmth_house()) {
    warmth_house_shown = 0;
    show_card_again();
  }
}
inline uint32_t warmth_card_shape(const Tile &t) {
  Fingerprint f;
  f.add(std::to_string(climate_card_shape(t)));
  f.add(t.state);
  f.add(t.extra().hvac_action);
  f.add(t.extra().fan_mode);
  return f.value;
}
inline void warmth_cross(Tile &t, int other) {
  if (other >= 0 && other < static_cast<int>(model.count) && model.tiles[other].entity != t.entity)
    lv_async_call([](void *index) {
      const auto i = static_cast<unsigned>(reinterpret_cast<uintptr_t>(index));
      if (i < model.count && detail_shown()) show_detail(i);
    }, reinterpret_cast<void *>(static_cast<uintptr_t>(other)));
}
// Off, or back to what it does.
inline void warmth_power(Tile &t, int) {
  const auto all = tile_controls::climate_modes(t);
  const bool off = tile_controls::climate_off(t);
  for (size_t i = 0; i < all.size(); ++i)
    if ((all[i] == "off") != off) return climate_mode_tap(t, static_cast<int>(i));
  climate_power_tap(t, 0);
}
// A fan that is only on or off has a key beside the power key; a thermostat with more to set keeps Tessera's own card.
inline bool warmth_fan(const Tile &t, tile_controls::ClimateRow &fan) {
  auto rows = tile_controls::climate_rows(t);
  if (rows.size() != 1 || rows[0].kind != 'f' || rows[0].values.size() != 2) return false;
  fan = std::move(rows[0]);
  return true;
}
inline bool warmth_fan_runs(const tile_controls::ClimateRow &fan) { return !fan.current.empty() && fan.current != "off" && fan.current != "auto"; }
inline void warmth_fan_tap(Tile &t, int) {
  tile_controls::ClimateRow fan;
  if (warmth_fan(t, fan)) climate_choose(t, choice_of('f', fan.values[0] == fan.current ? 1 : 0));
}
inline void render_warmth_detail(const CardPage &page) {
  auto &t = page.t;
  warmth_house_shown = 0;
  const auto all = tile_controls::climate_modes(t);
  auto modes = all;
  std::erase(modes, std::string("off"));
  tile_controls::ClimateRow listed, fan;
  const bool blows = warmth_fan(t, fan);
  if (t.domain() != Domain::CLIMATE || !tile_controls::climate_setpoint(t) || tile_controls::climate_range(t) || modes.empty() ||
      modes.size() > 3 || (!blows && !tile_controls::climate_rows(t).empty()) || climate_list_open(t, &listed))
    return render_climate_detail(page);
  const bool off = tile_controls::climate_off(t), away = !fresh() || !t.available();
  const Shade s = shade_of(warmth_hue(t));
  const Rect in = big_card(page, s);
  const lv_font_t *huge = sky_time_font ? sky_time_font : climate_setpoint_face(&t), *big = watch_value_font ? watch_value_font : detail_font,
                  *text = control_font ? control_font : detail_font, *small = label_font ? label_font : small_font;
  // Standing up there is no room for words between the temperature and two keys: they have a line of their own there.
  const bool low = standing_up && blows;
  const int foot = 42, step = 56, head = 48, words = low ? lv_font_get_line_height(text) + 2 : 0, gap = (in.h - foot - step - head - words) / 2;

  // How warm it is, what the thermostat does about it, and its power key.
  const std::string now = warmth_now(t);
  const int now_w = text_width(now, huge) + 4, key = 44, at = in.x + 2 + now_w + 8, room = in.right() - (blows ? 2 : 1) * (key + 6) - at;
  card_bind(kit::words(detail_root, now, {.x = in.x + 2, .y = in.y + (head - lv_font_get_line_height(huge)) / 2, .w = now_w, .font = huge, .ink = s.words}), t, warmth_now_paint);
  const std::string says = away                            ? std::string(tr(txt::ha_unavailable))
                           : off                           ? tile_controls::thermostat_mode_text(t, "off")
                           : t.extra().hvac_action.empty() ? tile_controls::state_mode_text(t)
                                                           : std::string(tile_controls::climate_action_text(t.extra().hvac_action));
  const int line = lv_font_get_line_height(text), under = lv_font_get_line_height(small), y = in.y + (head - line - (off ? 0 : under)) / 2;
  if (low) {
    const int does_w = text_width(says, text) + 2, does_y = in.y + head + 2;
    kit::words(detail_root, says, {.x = in.x + 4, .y = does_y, .w = does_w, .font = text, .ink = s.words});
    card_bind(kit::words(detail_root, "", {.x = in.x + 4 + does_w + 4, .y = does_y + line - text->base_line - under + small->base_line, .w = in.w - does_w - 8, .font = small, .ink = s.soft}), t, warmth_goal_paint);
  } else {
    kit::words(detail_root, says, {.x = at, .y = y, .w = room, .font = text_width(says, text) <= room ? text : small, .ink = s.words});
    card_bind(kit::words(detail_root, "", {.x = at, .y = y + line, .w = room, .font = small, .ink = s.soft}), t, warmth_goal_paint);
  }
  if (std::find(all.begin(), all.end(), "off") != all.end() || tile_controls::climate_power(t) != tile_controls::ClimatePower::NONE)
    card_key({.at = {in.right() - key, in.y + (head - key) / 2, key, key}, .icon = "\\U000F0425", .font = lamp_icon_font ? lamp_icon_font : tile_icon_font(),
              .tone = off ? s.plain() : s.chosen(), .radius = 14}, {warmth_power, 0, When::WISH});
  if (blows)
    card_key({.at = {in.right() - 2 * key - 6, in.y + (head - key) / 2, key, key}, .icon = tile_controls::glyph::FAN, .font = lamp_icon_font ? lamp_icon_font : tile_icon_font(),
              .tone = warmth_fan_runs(fan) ? s.chosen() : s.plain(), .radius = 14}, {warmth_fan_tap, 0, When::WISH});

  // What it is set to, between the keys that change it.
  const int row = in.y + head + words + gap, side = 70, mid = in.w - 2 * side - 2 * JOINED_GAP;
  const lv_font_t *icons = lamp_icon_font ? lamp_icon_font : tile_icon_font();
  const auto step_key = [&](int i, const char *icon, int way) {
    auto *o = joined_key({i ? in.right() - side : in.x, row, side, step}, i ? 2 : 0, 3, s.plain(), {climate_step, way, When::SERIES, true, climate_hold});
    on_key_words(o, icon, (step - lv_font_get_line_height(icons)) / 2, side, icons, s.words);
    card_bind(o, t, warmth_step_paint, "", way);
  };
  step_key(0, tile_controls::glyph::MINUS, -1);
  auto *field = kit::box(detail_root, {{in.x + side + JOINED_GAP, row, mid, step}, s.quiet, JOINED_CORNER});
  lv_obj_remove_flag(field, LV_OBJ_FLAG_CLICKABLE);
  climate_widgets.number = on_key_words(field, "", (step - lv_font_get_line_height(big)) / 2, mid, big, s.words);
  card_bind(climate_widgets.number, t, warmth_number_paint);
  step_key(1, tile_controls::glyph::PLUS, 1);

  const Rect last{in.x, in.bottom() - foot, in.w, foot};
  if (modes.size() > 1) {
    std::vector<JoinedKey> list;
    const std::string current = off ? std::string("off") : tile_controls::current_mode(t);
    for (size_t i = 0; i < all.size(); ++i) list.push_back({tile_controls::thermostat_mode_text(t, all[i]), "", static_cast<int>(i), all[i] == current});
    choices(last, list, s, climate_mode_tap, When::WISH);
  } else if (const auto zones = warmth_zones(); zones.size() > 1 && zones.size() < 6) {
    std::vector<JoinedKey> list;
    for (const int i : zones) list.push_back({model.tiles[i].name, warmth_now(model.tiles[i]), i, model.tiles[i].entity == t.entity});
    choices(last, list, s, warmth_cross);
    warmth_house_shown = warmth_house();
  }
  card_shaped(t, warmth_card_shape);
}
'''


def warmth(folder):
    """The thermostat's popup."""
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()
        path.write_text(text)

    order = (folder / 'runtime_tiles.h').read_text()
    assert order.index('"light_card_lvgl.h"') >= 0 and order.index('"climate_card_lvgl.h"') >= 0
    edit('climate_card_lvgl.h', lambda t: t[:t.rindex('}  // namespace runtime_tiles')] + WARMTH.lstrip('\n')
         + t[t.rindex('}  // namespace runtime_tiles'):])

    def kinds(text):
        text = swap(text, '     .build = render_climate_detail,\n', '     .build = render_warmth_detail,\n')
        at = text.index('           select_page = -1;\n         },\n', text.index('render_warmth_detail')) + len('           select_page = -1;\n         },\n')
        return text[:at] + '     .tick = warmth_tick,\n' + text[at:]

    edit('card_kinds_lvgl.h', kinds)
    # A thermostat's icon is no switch: a finger that only wants the card would turn the heating off.
    edit('render_tile_lvgl.h', lambda t: swap(t, '''  const bool circle_taps = form.panel && tile_controls::thermostat(t) &&
                           tile_controls::climate_power(t) != tile_controls::ClimatePower::NONE;
''', '  const bool circle_taps = false;  // a thermostat is switched on its card (rail.py)\n'))


READING = '''
// ---- a reading's popup (outputs/AirCard770S-Tessera/rail.py), the dashboard's chart card: one card in the colour of its
// state, with its icon, its value and what the history says about it, the graph under them, and at the foot how far back.
inline void render_reading_detail(const CardPage &page) {
  auto &t = page.t;
  auto &c = history_chart;
  const int fill = material_fill(t);
  const auto *hue = fill >= 0 ? &theme::material::hue(static_cast<uint8_t>(fill)) : nullptr;
  const Shade s = shade_of(hue);
  history_ground = s.ground;
  history_ink = s.words;
  history_soft = s.soft;
  if (t.domain() == Domain::NUMBER || t.domain() == Domain::INPUT_NUMBER) return render_history_detail(page);
  history_forget();
  if (history_asked_entity != t.entity || history_asked_hours != history_hours ||
      (!history_fits(t) && esphome::millis() - history_asked_at > 30000))
    history_request(t.entity, history_hours);
  c.ready = history_fits(t);
  c.line = c.ready ? history.line : history_line_guess(t);
  c.accent = tile_controls::accent(t);
  // The line in the card's own bright colour; on a plain card in the dashboard's blue, unless the reading has a colour.
  history_key = hue ? hue->key : theme::material::hue(theme::material::family(c.accent) == theme::material::GRAY ? theme::material::BLUE : theme::material::family(c.accent)).key;
  if (c.line) c.accent = history_key;
  c.first_text.clear();
  c.second_text.clear();
  const float current = history_number(t);
  if (c.line) history_line_words(t, current);
  else history_state_words(t);

  const Rect in = big_card(page, s);
  const int foot = 34, head = 40, mid = in.y + head / 2;
  const bool quiet = !hue && (!t.active() || material_idle(t));
  head_icon({in.x, in.y, head, head}, icon_for(t), hue ? s.key : s.quiet, hue ? s.on_key : quiet ? theme::hex(theme::INK_SOFT) : theme::state(tile_controls::accent(t)));
  const lv_font_t *big = history_value_font(), *text = small_font ? small_font : detail_font;
  c.head_x = in.x + head + 10;
  int right = in.right();
  if (t.is_switch()) {
    history_make_switch(t, {right - 52, mid - 14, 52, 28});
    right -= 60;
  }
  c.head_w = std::max(40, right - c.head_x);
  c.head_y = mid;
  const auto aside = [&](const std::string &words) {
    return kit::words(detail_root, words, {.x = c.head_x, .y = mid, .w = c.head_w, .font = text, .ink = history_soft, .align = LV_TEXT_ALIGN_RIGHT});
  };
  c.value = kit::words(detail_root, c.value_text, {.x = c.head_x, .y = mid, .w = c.head_w, .font = big, .ink = history_ink});
  c.first = aside(c.first_text);
  c.second = aside(c.second_text);
  history_head();
  const int from = in.y + head + 2;
  history_graph({in.x - 8, from, in.w + 16, in.bottom() - foot - 4 - from}, current);

  static constexpr uint16_t NAMES[] = {txt::history_range_hour, txt::history_range_day, txt::history_range_week};
  std::vector<JoinedKey> ranges;
  for (int i = 0; i < 3; ++i) ranges.push_back({tr(NAMES[i]), "", i, HISTORY_RANGES[i] == history_hours});
  choices({in.x, in.bottom() - foot, in.w, foot}, ranges, s, history_range);
  card_shaped(t, picture_card_shape);
}
'''


TIMELINE = '''
// The timeline as the dashboard draws it (rail.py): one long track with round ends, and on it a piece in the card's bright
// colour for every stretch that counts, never too short to be seen.
inline bool history_quiet(int state) {
  const auto &h = history;
  if (state < 0 || state >= static_cast<int>(h.states.size())) return true;
  for (const char *rest : {"off", "idle", "standby", "ready", "none", "stopped"}) {
    const std::string &word = h.states[state].label;
    if (word.size() == strlen(rest) && strncasecmp(word.c_str(), rest, word.size()) == 0) return true;
  }
  const uint32_t own = h.states[state].color;
  const int r = own >> 16 & 0xFF, g = own >> 8 & 0xFF, b = own & 0xFF;
  return std::max({r, g, b}) - std::min({r, g, b}) < 40;
}
inline uint32_t history_state_tone(int state) {
  if (history_quiet(state)) return theme::mix(history_ink, history_ground, state < 0 ? 16 : 41);
  // Where only one state counts it has the card's own colour; several keep theirs.
  int counting = 0;
  for (int i = 0; i < static_cast<int>(history.states.size()); ++i) counting += !history_quiet(i);
  return counting < 2 ? history_key : theme::state(history.states[state].color);
}
inline void history_bar(lv_event_t *e) {
  const auto &h = history;
  if (h.line || !h.slots || h.runs.empty()) return;
  auto *obj = lv_event_get_current_target_obj(e);
  auto *layer = lv_event_get_layer(e);
  lv_area_t area;
  lv_obj_get_coords(obj, &area);
  const int w = lv_area_get_width(&area), round = lv_area_get_height(&area) / 2, least = 4, count = static_cast<int>(h.runs.size());
  soft_piece(layer, area, round, round, lv_color_hex(theme::mix(history_ink, history_ground, 41)));
  int from = 0;  // where the next piece may begin
  for (int i = 0; i < count && from < w; ++i) {
    int end = i + 1 == count ? w : w * history_view::run_end(h.runs, h.slots, i) / h.slots;
    const int state = h.runs[i].state;
    if (!history_quiet(state)) end = std::max(end, from + least);
    if (i + 1 < count && !history_quiet(h.runs[count - 1].state)) end = std::min(end, w - least);
    end = std::min(end, w);
    if (end <= from) continue;
    if (!history_quiet(state) || state < 0) {  // nothing known is a hole in the track
      const lv_area_t piece{area.x1 + from, area.y1, area.x1 + end - 1, area.y2};
      soft_piece(layer, piece, from ? 4 : round, end < w ? 4 : round, lv_color_hex(history_state_tone(state)));
    }
    from = end;
  }
}
'''


def reading(folder):
    """The popup of everything that only says something: sensors, doors, machines."""
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()
        path.write_text(text)

    def card(text):
        text = swap(text, 'inline void history_forget() {\n', '''inline uint32_t history_ground = 0, history_ink = 0, history_soft = 0, history_key = 0;  // the card's own colours (rail.py)
inline int material_fill(const Tile &t);
inline bool material_idle(const Tile &t);
inline void history_forget() {
''')
        text, n = re.subn(r'  lv_color_t ground = theme::color\(theme::CARD\);\n  for \(auto \*o = .*?\n    \}\n', '  const lv_color_t ground = lv_color_hex(history_ground);\n', text, flags=re.S)
        assert n == 1, n
        text = swap(text, '    lv_obj_set_style_text_color(c.value, theme::color(theme::INK), 0);\n', '    lv_obj_set_style_text_color(c.value, lv_color_hex(history_ink), 0);\n')
        text = swap(text, '    lv_obj_set_style_border_color(o, theme::color(theme::CARD), 0);\n', '    lv_obj_set_style_border_color(o, lv_color_hex(history_ground), 0);\n')
        text = swap(text, '  detail_card(at.x, at.y, at.w, at.h);\n', '')
        # The dashboard's graph: thin lines across with their numbers at the right, a dot where it is now, no rings.
        text = swap(text, '  c.x = card.x + edge + label_w + (label_w ? ui::px(large ? 10 : 5) : 0);\n  c.w = card.right() - ui::px(large ? 18 : 10) - c.x;\n',
                    '  c.x = card.x + edge;\n  c.w = card.right() - edge - (label_w ? label_w + 9 : 5) - c.x;\n')
        text = swap(text, '{{c.x, ty, c.w, 1}, theme::GRID}', '{{c.x, ty, c.w, 1}, theme::mix(history_ink, history_ground, 33)}')
        text = swap(text, '               {.x = card.x + edge,\n                .y = ty - label_h / 2,\n', '               {.x = card.right() - edge - label_w - 2,\n                .y = ty - label_h / 2,\n')
        text = swap(text, '  if (std::isfinite(c.high)) history_ring(large, card.y, c.high, peaks.high_x, true);\n'
                          '  if (std::isfinite(c.low) && c.low != c.high) history_ring(large, card.y, c.low, peaks.low_x, false);\n', '  (void) peaks;\n')
        text = swap(text, 'history_dot(current, float(c.w - 1), ui::px(large ? 12 : 8))', 'history_dot(current, float(c.w - 1), 10)')
        text = swap(text, '  c.h = std::clamp(card.h - 2 * edge - times_gap - 2 * label_h - legend_gap, ui::px(large ? 20 : 12),\n                   ui::px(large ? 56 : 24));\n', '  c.h = 16;\n')
        # The lines beside the value have one size on every popup.
        text = swap(text, '{big, text}, {big, small}, {middle, text}, {middle, small}, {detail_font, small}', '{big, small}, {middle, small}, {detail_font, small}')
        start = text.index('inline void history_times('); end = text.index('inline void history_ranges(')
        part = text[start:end].replace('theme::SUBTLE', 'history_soft')
        # The legend's colours as the track's, in dots, its times flush with the end of the track; no ticks.
        part = swap(part, '    kit::box(detail_root, {{cx, y - (ui::px(large ? 7 : 4)), 1, ui::px(large ? 5 : 3)}, theme::TICK});\n', '')
        part = swap(part, 'theme::state(h.states[i].color), ui::px(large ? 4 : 2)}', 'history_state_tone(static_cast<int>(i)), square / 2}')
        part = swap(part, 'time_x = lx + col_w - after - tw;', 'time_x = lx + col_w - (static_cast<int>(i % columns) + 1 == columns ? -2 : after) - tw;')
        part = swap(part, '.w = std::max(8, time_x - words_x - 6), .font = small}', '.w = std::max(8, time_x - words_x - 6), .font = small, .ink = history_ink}')
        part = swap(part, '{.x = x + w - now_w, .y = y, .w = now_w + 2, .font = bold}', '{.x = x + w - now_w, .y = y, .w = now_w + 2, .font = bold, .ink = history_ink}')
        text = text[:start] + part + text[end:]
        # What was away for a moment is no news, and a name comes before the minutes.
        text = swap(text, "  // Two columns, or one where a state and its time do not fit", '''  std::vector<size_t> listed;
  for (int turn = 0; turn < 2 && listed.empty(); ++turn)
    for (size_t i = 0; i < h.states.size(); ++i)
      if (turn || (h.states[i].label != tr(txt::ha_unavailable) && h.states[i].label != "Unknown") || h.states[i].seconds >= history_hours * 36)
        listed.push_back(i);
  // Two columns, or one where a state and its time do not fit''')
        text = swap(text, 'columns = need > list.w / 2 && static_cast<int>(h.states.size()) <= fits', 'columns = (need > list.w / 2 || listed.size() < 3) && static_cast<int>(listed.size()) <= fits')
        text = swap(text, 'static_cast<int>((h.states.size() + columns - 1) / columns)', 'static_cast<int>((listed.size() + columns - 1) / columns)')
        text = swap(text, 'std::min<size_t>(h.states.size(), static_cast<size_t>(rows) * columns);\n  for (size_t i = 0; i < shown; ++i) {\n',
                    'std::min<size_t>(listed.size(), static_cast<size_t>(rows) * columns);\n  for (size_t i = 0; i < shown; ++i) {\n    const auto &said = h.states[listed[i]];\n')
        text = swap(text, 'history_state_tone(static_cast<int>(i))', 'history_state_tone(static_cast<int>(listed[i]))')
        text = swap(text, '    const std::string time = history_view::duration(h.states[i].seconds);\n', '''    std::string time = history_view::duration(said.seconds);
    if (said.seconds >= 3600 && words_at + text_width(said.label, small) + 8 + text_width(time, small) + after > col_w)
      time = history_view::duration((said.seconds + 1800) / 3600 * 3600);
''')
        text = swap(text, '    kit::words(detail_root, h.states[i].label,\n', '    kit::words(detail_root, said.label,\n')
        text = body(text, 'inline void history_bar(lv_event_t *e) {', TIMELINE)
        end = text.rindex('}  // namespace runtime_tiles')
        return text[:end] + READING.lstrip('\n') + text[end:]

    edit('history_card_lvgl.h', card)
    edit('card_kinds_lvgl.h', lambda t: swap(t, '     .build = render_history_detail,\n', '     .build = render_reading_detail,\n'))


OUTLOOK = '''
// ---- the weather's popup (outputs/AirCard770S-Tessera/rail.py): the sky as it is now with what it is like under it, the
// next hours in a strip where Home Assistant sends them, and a tile for each day.
inline void outlook_fact(const Rect &at, const char *icon, const std::string &says, const lv_font_t *mini, const lv_font_t *text) {
  const int glyph = lv_font_get_line_height(mini), all = glyph + 4 + text_width(says, text), x = at.x + std::max(0, (at.w - all) / 2);
  kit::icon(detail_root, icon, {.x = x, .y = at.y + (at.h - glyph) / 2, .font = mini, .ink = theme::scene::BRIGHT});
  kit::words(detail_root, says, {.x = x + glyph + 4, .y = at.y + (at.h - lv_font_get_line_height(text)) / 2, .w = at.x + at.w - x - glyph - 4,
                                 .font = text, .ink = theme::scene::BRIGHT});
}
inline void render_outlook_detail(const CardPage &page) {
  auto &t = page.t;
  const Extra &x = t.extra();
  opened.placed = true;
  if (opened.status) {  // the panel says it
    detail_bar::drop_state(opened.status);
    opened.status = opened.bar_state = nullptr;
  }
  const bool known = fresh() && t.available();
  const lv_font_t *small = small_font ? small_font : detail_font, *text = label_font ? label_font : detail_font,
                  *mini = mini_icon_font ? mini_icon_font : text, *digits = sky_time_font ? sky_time_font : text;
  const int left = 6, w = page.width - 2 * left, gap = 8, bottom = page.height - (standing_up ? 0 : 6), foot = 66, top = 44, strip = 46, side = 14;
  // The hours from this one on: Home Assistant's forecast can still begin with one that is over.
  const auto clock = now_time ? now_time() : esphome::ESPTime{};
  int first = 0;
  while (clock.is_valid() && first + 3 < static_cast<int>(x.hours.size()) && x.hours[first].at >= 0 && x.hours[first].at < clock.hour) ++first;
  const int hours = std::min<int>(6, static_cast<int>(x.hours.size()) - first), days = std::min<int>(5, x.forecast.size());
  int height = bottom - top;
  if (days) height -= foot + gap;
  if (hours > 2) height -= strip + gap;
  height = std::max(height, 58);

  auto *ground = kit::box(detail_root, {{left, top, w, height}, theme::CARD, 18});
  lv_obj_remove_flag(ground, LV_OBJ_FLAG_CLICKABLE);
#ifdef SD_MOD_SCENE_TILES
  if (known) scene_tiles::backdrop(detail_root, t, left, top, w, height, 18);
#endif
  const auto ink = known ? theme::scene::BRIGHT : theme::hex(theme::MUTED);
  const lv_font_t *name = control_font ? control_font : detail_font;
  const int digits_h = lv_font_get_line_height(digits), name_h = lv_font_get_line_height(name);
  std::string says = known ? weather_text(t.state) : std::string(tr(txt::ha_unavailable));
  if (known && std::isfinite(x.feels)) says += ", feels like " + degrees(std::round(x.feels));
  const bool facts = known && height >= digits_h + name_h + 34;
  const int band = facts ? 28 : 0, room = height - (facts ? band + 6 : 0), y = top + std::max(0, (room - digits_h - name_h) / 2);
  const std::string now = known ? degrees(std::round(t.current)) : std::string("--");
  const bool low = height < digits_h + name_h + 14;
  kit::words(detail_root, now, {.x = left + side, .y = low ? top + (height - digits_h) / 2 : y, .w = w / 2, .font = digits, .ink = ink});
  if (low) {
    const bool feels = known && std::isfinite(x.feels);
    const std::string sky = known ? weather_text(t.state) : std::string(tr(txt::ha_unavailable));
    const int from = left + side + text_width(now, digits) + 14, wide = left + w - 62 - from, under = feels ? lv_font_get_line_height(text) + 2 : 0, sy = top + (height - name_h - under) / 2;
    lv_obj_remove_flag(kit::words(detail_root, sky, {.x = from, .y = sy, .w = wide, .font = text_width(sky, name) <= wide ? name : text, .ink = ink}), LV_OBJ_FLAG_CLICKABLE);
    if (feels)
      lv_obj_remove_flag(kit::words(detail_root, "Feels like " + degrees(std::round(x.feels)), {.x = from, .y = sy + name_h + 2, .w = wide, .font = text, .ink = ink}), LV_OBJ_FLAG_CLICKABLE);
  }
  if (!low) lv_obj_remove_flag(kit::words(detail_root, says, {.x = left + side, .y = y + digits_h - 2, .w = w - 2 * side,
                                              .font = text_width(says, name) <= w - 2 * side ? name : text, .ink = ink}), LV_OBJ_FLAG_CLICKABLE);
  if (facts) {
    const Rect at{left + 6, top + height - band - 6, w - 12, band};
    auto *shade = kit::box(detail_root, {at, 0x000000, 12});
    lv_obj_set_style_bg_opa(shade, 90, 0);
    lv_obj_remove_flag(shade, LV_OBJ_FLAG_CLICKABLE);
    std::vector<std::pair<const char *, std::string>> all;
    if (days) all.push_back({"\\U000F050F", degrees(x.forecast[0].high) + " / " + degrees(x.forecast[0].low)});
    if (std::isfinite(t.humidity)) all.push_back({"\\U000F058E", screen_text::percent(std::lround(t.humidity))});
    if (std::isfinite(x.wind))
      all.push_back({"\\U000F059D", screen_text::with_unit(std::to_string(std::lround(x.wind)), x.wind_unit.empty() ? "km/h" : x.wind_unit)});
    // The room is shared by what each of them needs.
    int need = 0;
    const auto width = [&](const std::string &word) { return lv_font_get_line_height(mini) + 4 + text_width(word, text); };
    for (const auto &fact : all) need += width(fact.second);
    int from = at.x;
    for (size_t i = 0; i < all.size(); ++i) {
      const int own = i + 1 == all.size() ? at.x + at.w - from : width(all[i].second) + std::max(0, at.w - need) / static_cast<int>(all.size());
      outlook_fact({from, at.y, own, at.h}, all[i].first, all[i].second, mini, text);
      from += own;
    }
  }
  if (hours > 2) {
    const int sy = top + height + gap, each = w / hours, high = lv_font_get_line_height(small), low = lv_font_get_line_height(text);
    kit::box(detail_root, {{left, sy, w, strip}, theme::CARD, 14});
    for (int i = 0; i < hours; ++i) {
      const auto &h = x.hours[first + i];
      std::string time = h.time;
      if (h.at >= 0) {
        const int hour = h.at % 24;
        time = screen_settings::current.clock_24h != 0 ? std::to_string(hour) + ":00"
                                                       : std::to_string((hour + 11) % 12 + 1) + (hour < 12 ? " AM" : " PM");
      }
      const int hx = left + i * each, hy = sy + (strip - high - low - 2) / 2;
      kit::words(detail_root, time, {.x = hx, .y = hy, .w = each, .font = small, .ink = theme::MUTED, .align = LV_TEXT_ALIGN_CENTER});
      kit::words(detail_root, degrees(h.temp), {.x = hx, .y = hy + high + 2, .w = each, .font = text, .align = LV_TEXT_ALIGN_CENTER});
    }
  }
  const int each = days ? (w - (days - 1) * 6) / days : 0, high = lv_font_get_line_height(small), icon = lv_font_get_line_height(mini);
  const int today = weather_today();
  for (int i = 0; i < days; ++i) {
    const auto &f = x.forecast[i];
    const int dx = left + i * (each + 6), wide = i + 1 == days ? left + w - dx : each, dy = bottom - foot, pad = (foot - 2 * high - icon - 4) / 2;
    const bool now = f.weekday < 0 ? i == 0 : f.weekday == today && i == 0;
    kit::box(detail_root, {{dx, dy, wide, foot}, now ? theme::KEY : theme::CARD, 14});
    const std::string name = now ? tr(txt::ha_today) : f.weekday < 0 ? f.day : tr(txt::date_weekdays_short + f.weekday);
    kit::words(detail_root, name, {.x = dx, .y = dy + pad, .w = wide, .font = small, .ink = now ? theme::INK : theme::MUTED, .align = LV_TEXT_ALIGN_CENTER});
    auto *glyph = kit::words(detail_root, weather_icon(f.condition), {.x = dx, .y = dy + pad + high + 2, .w = wide, .font = mini, .align = LV_TEXT_ALIGN_CENTER});
    lv_obj_set_style_text_color(glyph, lv_color_hex(weather_accent(f.condition)), 0);
    // The day's high in white, its low beside it a little back.
    const std::string warm = degrees(f.high), cold = degrees(f.low);
    const int warm_w = text_width(warm, small), cold_w = text_width(cold, small), wx = dx + (wide - warm_w - cold_w - 3) / 2, wy = dy + pad + high + icon + 4;
    kit::words(detail_root, warm, {.x = wx, .y = wy, .w = warm_w + 1, .font = small});
    kit::words(detail_root, cold, {.x = wx + warm_w + 3, .y = wy, .w = cold_w + 1, .font = small, .ink = theme::MUTED});
  }
  card_shaped(t, picture_card_shape);
}
'''


BACKDROP = '''
// The sky as the ground of the weather's popup (outputs/AirCard770S-Tessera/rail.py): the same as a tile's, without its words.
void backdrop(lv_obj_t *parent, const Tile &t, int x, int y, int width, int height, int radius) {
  auto *obj = kit::room(parent);
  kit::place(obj, {x, y, width, height});
  lv_obj_remove_flag(obj, LV_OBJ_FLAG_CLICKABLE);
  auto *v = new View();
  v->obj = obj;
  v->sky = v->fed = true;
  v->entity = t.entity;
  v->w = width;
  v->h = height;
  v->radius = radius;
  v->corners.of(radius);
  views.push_back(v);
  lv_obj_add_event_cb(obj, draw, LV_EVENT_DRAW_MAIN, v);
  lv_obj_add_event_cb(obj, gone, LV_EVENT_DELETE, v);
  fill_spec(*v, width, height, weather_sky::Spec::LEFT);
  const auto &more = t.extra();
  if (v->air) tell(*v->air, t.state, more.air, minutes_of(more.sunrise), minutes_of(more.sunset), false);
  lv_obj_invalidate(obj);
  if (!screen_motion::rests()) wake();
}

'''


def outlook(folder):
    """The weather's popup."""
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()
        path.write_text(text)

    edit('module_scene_tiles.cpp', lambda t: swap(t, 'void saver(lv_obj_t *root, const SaverFace &face) {', BACKDROP.lstrip('\n') + 'void saver(lv_obj_t *root, const SaverFace &face) {'))
    edit('module_scene_tiles.h', lambda t: swap(t, '// A page took the glass:', '// The sky behind the words of the weather\'s popup.\nvoid backdrop(lv_obj_t *parent, const Tile &t, int x, int y, int width, int height, int radius);\n// A page took the glass:'))
    # Last before the register of popups: it uses the words and the pictures that stand before it.
    edit('card_kinds_lvgl.h', lambda t: swap(swap(t, '     .build = render_weather_detail,\n', '     .build = render_outlook_detail,\n'),
                                             'template <Domain... D>\nbool of_domain(', 'inline const char *weather_icon(const std::string &condition);\n' + OUTLOOK.lstrip('\n') + 'template <Domain... D>\nbool of_domain('))


TUNE = '''
// ---- a player's popup (outputs/AirCard770S-Tessera/rail.py), the dashboard's media card: what plays, a wide key to play
// between the one before and the next, and the volume with its own mute. A player that only steps its volume gets keys for
// it. A room's television and its speaker each have a key to the other.
inline lv_obj_t *tune_value = nullptr;
inline Rect tune_track;
inline bool tune_lit(const Tile &t) { return fresh() && media_usable(t) && (media_card::playing(t.state) || t.state == "on"); }
inline bool tune_tv(const Tile &t) {
  return t.device_class == "tv" || (t.entity.size() > 3 && t.entity.compare(t.entity.size() - 3, 3, "_tv") == 0);
}
// Speakers are purple and televisions slate, as on the dashboard.
inline Shade tune_shade(const Tile &t) { return shade_of(tune_lit(t) ? &theme::material::hue(tune_tv(t) ? theme::material::GRAY : theme::material::PURPLE) : nullptr); }
// The other player of the same room: media_player.den_sonos and media_player.den_tv.
inline int tune_other(const Tile &t) {
  const auto room = [](const std::string &entity) { return entity.substr(0, entity.rfind('_')); };
  for (unsigned i = 0; i < model.count; ++i) {
    const Tile &o = model.tiles[i];
    if (o.domain() == Domain::MEDIA_PLAYER && o.entity != t.entity && room(o.entity) == room(t.entity) && tune_tv(o) != tune_tv(t))
      return static_cast<int>(i);
  }
  return -1;
}
inline void tune_cross(Tile &t, int) {
  const int other = tune_other(t);
  // Once this tap is over: the other card takes the place of the one whose key was tapped.
  if (other >= 0)
    lv_async_call([](void *index) {
      const auto i = static_cast<unsigned>(reinterpret_cast<uintptr_t>(index));
      if (i < model.count && detail_shown()) show_detail(i);
    }, reinterpret_cast<void *>(static_cast<uintptr_t>(other)));
}
// The two lines at the head: the title and who plays it, or what the player is at.
inline void tune_words_paint(lv_obj_t *head, const Tile &t, const CardPart &) {
  if (lv_obj_get_child_count(head) < 2) return;
  auto *title = lv_obj_get_child(head, 0), *under = lv_obj_get_child(head, 1);
  const auto &x = t.extra();
  const bool track = media_track(t) && !x.media_title.empty();
  std::string first = track ? x.media_title
                      : t.state == "on" && media_usable(t)
                          ? (x.media_input.empty() ? std::string(tr(txt::ha_on)) : x.media_input)
                          : std::string(media_card::idle_text(media_usable(t) ? t.state : "unavailable"));
  std::string second = t.refused_at ? std::string(refused_words(t)) : track ? media_card::subtitle(x.media_artist, x.media_album) : "";
  if (track && second.empty()) second = media_card::idle_text(t.state);
  label(title, first);
  label(under, second);
  set_hidden(under, second.empty());
  const int high = lv_font_get_line_height(lv_obj_get_style_text_font(title, LV_PART_MAIN)),
            low = second.empty() ? 0 : lv_font_get_line_height(lv_obj_get_style_text_font(under, LV_PART_MAIN)),
            y = (lv_obj_get_style_height(head, LV_PART_MAIN) - high - low) / 2;
  lv_obj_set_y(title, y);
  lv_obj_set_y(under, y + high);
  media_fades(title, t);
  media_fades(under, t);
}
inline void tune_say(const Tile &t, int raw) {
  if (!tune_value) return;
  const Shade s = tune_shade(t);
  const std::string text = t.muted ? std::string(tr(txt::media_muted)) : screen_text::percent((raw + 5) / 10);
  const int words = text_width(text, lv_obj_get_style_text_font(tune_value, LV_PART_MAIN)) + 2, edge = 12, filled = tune_track.w * raw / 1000 - 8;
  // At the end of the rest, or on what is filled where the rest has no room for it.
  const bool on_fill = tune_track.w - filled - 16 < words + 2 * edge;
  label(tune_value, text);
  set_color(tune_value, LV_STYLE_TEXT_COLOR, lv_color_hex(on_fill && !t.muted ? s.on_key : s.words));
  lv_obj_set_x(tune_value, on_fill ? tune_track.x + filled - words - edge : tune_track.right() - words - edge);
  lv_obj_set_width(tune_value, words);
}
inline void tune_slider_event(lv_event_t *e) {
  const auto index = static_cast<unsigned>(reinterpret_cast<uintptr_t>(lv_event_get_user_data(e)));
  if (lv_event_get_code(e) == LV_EVENT_VALUE_CHANGED && index < model.count)
    tune_say(model.tiles[index], std::clamp<int>(lv_slider_get_value(lv_event_get_target_obj(e)), 0, 1000));
  slider_event(e);
}
inline void tune_slider_paint(lv_obj_t *slider, const Tile &t, const CardPart &) {
  const Shade s = tune_shade(t);
  slide_wear(slider, s.quiet, t.muted ? s.pressed : s.key, t.muted ? s.soft : s.key);
  slider_follow(slider, t);
  if (!lv_obj_has_state(slider, LV_STATE_PRESSED)) tune_say(t, slider_value(t));
}
inline void tune_step(Tile &t, int way) {
  if (way) step_wish(t, way);
  else media_mute(t, !t.muted);
}
inline uint32_t tune_card_shape(const Tile &t) {
  Fingerprint f;
  f.add(std::to_string(media_card_shape(t)));
  f.add(t.state);
  f.write(t.muted ? 'm' : '-');
  return f.value;
}
inline void render_tune_detail(const CardPage &page) {
  using namespace tile_controls;
  auto &t = page.t;
  tune_value = nullptr;
  const bool usable = media_usable(t), off = usable && media_off(t), lit = tune_lit(t);
  const auto can = [&](uint32_t bit) { return usable && (!t.supported || (t.supported & bit)); };
  const lv_font_t *icons = lamp_icon_font ? lamp_icon_font : tile_icon_font(), *mini = mini_icon_font ? mini_icon_font : detail_font;

  // The bar: the other player of the room, and at the edge what this one can play from.
  int keys = 0;
  if (usable && media_has_library(t))
    media_widgets.library_key = card_key({.at = bar_key(keys++), .icon = "\\U000F0CB8", .font = mini, .reach = 4}, {media_open_library, 0, When::VIEW, false});
  if (usable && !off && media_has_inputs(t))
    media_widgets.input_key = card_key({.at = bar_key(keys++), .icon = "\\U000F0206", .font = mini, .reach = 4}, {media_open_inputs, 0, When::VIEW, false});
  int taken = keys;
  if (const int other = tune_other(t); other >= 0) {
    const auto m = detail_bar::metrics();
    const lv_font_t *face = label_font ? label_font : detail_font;
    const char *words = tune_tv(model.tiles[other]) ? "TV" : "Speaker";
    const int wide = std::max(m.key + 8, text_width(words, face) + 2 * 12), right = keys ? bar_key(keys - 1).x - m.gap : page.width - m.x;
    card_key({.at = {right - wide, m.y, wide, m.key}, .words = words, .font = face, .radius = m.key / 2, .reach = 4}, {tune_cross, 0, When::LOCAL, false});
    taken += (wide + m.gap + m.key - 1) / (m.key + m.gap);
  }
  if (taken) detail_bar::make_room(detail_root, opened.heading, nullptr, taken);

  const Shade s = tune_shade(t);
  const Rect in = big_card(page, s);
  const bool slides = usable && !off && std::isfinite(t.volume) && (t.supported & feature::MEDIA_VOLUME_SET);
  const bool steps = usable && !off && !slides && (t.supported & feature::MEDIA_VOLUME_STEP);
  const bool power = usable && (off ? can(feature::MEDIA_TURN_ON) : (t.supported & feature::MEDIA_TURN_OFF) != 0);

  // What it is and what is on, and a round key to turn a television off.
  const int head = 44;
  head_icon({in.x, in.y, head, head}, icon_for(t), lit ? s.key : s.quiet, lit ? s.on_key : s.words);
  const int at = in.x + head + 10, wide = in.right() - at - (power && !off ? head + 6 : 0);
  auto *words = kit::room(detail_root, {at, in.y, wide, head});
  const lv_font_t *big = control_font ? control_font : detail_font, *small = label_font ? label_font : small_font;
  auto *title = kit::words(words, "", {.x = 0, .y = 0, .w = wide, .font = big, .ink = s.words});
  auto *under = kit::words(words, "", {.x = 0, .y = 0, .w = wide, .font = small, .ink = s.soft});
  marquee(title);
  marquee(under);
  card_bind(words, t, tune_words_paint);
  if (power && !off)
    card_key({.at = {in.right() - head, in.y, head, head}, .icon = "\\U000F0425", .font = icons, .tone = s.plain(), .radius = head / 2}, {media_turn_off, 0, When::COMMAND});
  if (off) {
    if (power) pill({in.x, in.bottom() - 56, in.w, 56}, "\\U000F0425", "Turn on", s.chosen(), {media_turn_on, 0, When::COMMAND});
    card_shaped(t, tune_card_shape);
    return;
  }

  // The one before, play or pause, the next.
  const int foot = slides || steps ? 44 : 0, row = 52, spare = in.h - head - row - foot, gap = foot ? spare / 2 : spare;
  int y = in.y + head + gap;
  const bool playing = media_card::playing(t.state), before = usable && (t.supported & feature::MEDIA_PREVIOUS), after = usable && (t.supported & feature::MEDIA_NEXT);
  const int side = 56, from = in.x + (before ? side + 6 : 0), to = in.right() - (after ? side + 6 : 0);
  if (before) card_key({.at = {in.x, y, side, row}, .icon = glyph::PREVIOUS, .font = icons, .tone = s.plain(), .radius = row / 2}, {media_previous, 0, When::WISH});
  if (can(feature::MEDIA_PLAY | feature::MEDIA_PAUSE))
    card_key({.at = {from, y, to - from, row}, .icon = playing ? glyph::PAUSE : glyph::PLAY, .font = icons, .tone = s.chosen(), .radius = row / 2}, {media_play, 0, When::WISH});
  if (after) card_key({.at = {in.right() - side, y, side, row}, .icon = glyph::NEXT, .font = icons, .tone = s.plain(), .radius = row / 2}, {media_next, 0, When::WISH});

  y = in.bottom() - foot;
  if (slides) {
    card_key({.at = {in.x, y, foot, foot}, .icon = t.muted ? glyph::MUTED : glyph::VOLUME, .font = icons, .tone = t.muted ? s.chosen() : s.plain(), .radius = foot / 2},
             {tune_step, 0, When::WISH});
    tune_track = {in.x + foot + 8, y + 2, in.w - foot - 8, foot - 4};
    auto *slider = slide({.at = tune_track, .value = slider_value(t), .on_move = tune_slider_event, .user = reinterpret_cast<void *>(static_cast<uintptr_t>(page.index))});
    tune_value = kit::words(detail_root, "", {.x = tune_track.x, .y = tune_track.y + (tune_track.h - lv_font_get_line_height(detail_font)) / 2, .w = 60, .font = detail_font});
    lv_obj_remove_flag(tune_value, LV_OBJ_FLAG_CLICKABLE);
    card_bind(slider, t, tune_slider_paint);
  } else if (steps) {
    static const char *const GLYPHS[] = {"\\U000F075E", glyph::MUTED, "\\U000F075D"};
    const int each = (in.w - 2 * JOINED_GAP) / 3;
    for (int i = 0; i < 3; ++i) {
      const bool mute = i == 1;
      const kit::Tone tone = mute && t.muted ? s.chosen() : s.plain();
      const int left = in.x + i * (each + JOINED_GAP), w = i == 2 ? in.right() - left : each;
      auto *key = joined_key({left, y, w, foot}, i, 3, tone, {tune_step, i - 1, mute ? When::WISH : When::SERIES}, mute && t.muted);
      on_key_words(key, GLYPHS[i], (foot - lv_font_get_line_height(icons)) / 2, w, icons, mute && t.muted ? s.on_key : s.words);
    }
  }
  card_shaped(t, tune_card_shape);
}
'''


def tune(folder):
    """The popup of speakers and televisions."""
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()
        path.write_text(text)

    edit('media_card_lvgl.h', lambda t: t[:t.rindex('}  // namespace runtime_tiles')] + TUNE.lstrip('\n')
         + t[t.rindex('}  // namespace runtime_tiles'):])
    edit('card_kinds_lvgl.h', lambda t: swap(swap(t, '     .build = render_media_detail,\n     .room = overlay_card::picture,\n', '     .build = render_tune_detail,\n'),
                                             '     .forget = [] { media_widgets = {}; },\n', '     .forget = [] { media_widgets = {}; tune_value = nullptr; },\n'))

    # The music list: the same margin as everywhere, no outlines, its icons small enough to stand beside the names.
    def library(text):
        text = swap(text, '  s.pad = m.pad;\n  s.gap = m.gap;\n', '  s.pad = s.gap = 6;\n')
        text = swap(text, 'on ? ui::px(3) : 1, 0);', 'on ? ui::px(3) : 0, 0);')
        text = swap(text, 'badge = std::min(at.h - 2 * ui::px(6), std::max(ui::px(24), at.h * 3 / 5));', 'badge = std::min(34, at.h - 2 * ui::px(6));')
        return swap(text, '  lv_obj_set_style_radius(circle, LV_RADIUS_CIRCLE, 0);\n', '  lv_obj_set_style_radius(circle, 10, 0);\n')

    edit('media_library.cpp', library)
    # There is no bar under the tiles, but a list in a card still turns its pages at the foot of the screen.
    edit('page_bar.h', lambda t: swap(t, 'inline int height() { return band > 0 ? band : ', 'inline int height() { return band > 0 ? std::max(32, band) : '))


GUARD = '''
// ---- the alarm's popup (outputs/AirCard770S-Tessera/rail.py): what it does now on one panel in the colour of it, green
// while it guards, orange while it counts, red while it goes off, and large keys: the ways to arm it, or the one to disarm.
inline const theme::material::Hue *guard_hue(const Tile &t) {
  using namespace theme::material;
  if (!fresh() || !t.available()) return nullptr;
  if (t.state == "triggered") return &hue(theme::material::RED);
  if (t.state == "pending" || t.state == "arming" || t.state == "disarming") return &hue(theme::material::ORANGE);
  return alarm_panel::armed(t.state) ? &hue(theme::material::GREEN) : nullptr;
}
inline void render_guard_detail(const CardPage &page) {
  auto &t = page.t;
  security_begin(t);
  const bool keypad_first = alarm_keypad_follows(t);
  security_forget(t);
  if (alarm_pad.open) {
    security_keypad(page, SecuritySheet(page), alarm_action_text(alarm_pad.mode), keypad_first);
    return;
  }
  if (opened.status) detail_bar::drop_state(opened.status);
  opened.status = opened.bar_state = nullptr;
  const auto *hue = guard_hue(t);
  const Shade s = shade_of(hue);
  const bool guards = alarm_panel::armed(t.state) || alarm_panel::urgent(t.state);
  std::vector<JoinedKey> keys;
  if (fresh() && t.available() && !guards)
    for (unsigned mode : alarm_panel::modes(t.supported))
      if (mode != alarm_panel::DISARM) keys.push_back({alarm_mode_text(mode), "", static_cast<int>(mode), false, alarm_panel::MODES[mode].icon});
  const Rect in = big_card(page, s);
  const bool disarms = guards && fresh() && t.available();
  const int foot = disarms ? 56 : keys.empty() ? 0 : 64, room_h = in.h - (foot ? foot + 8 : 0), disc = 56, at = in.x + 6 + disc + 12, room = in.right() - at;
  const lv_font_t *own = tile_icon_font(), *big = watch_value_font ? watch_value_font : detail_font, *text = label_font ? label_font : detail_font;
  const int icon_h = lv_font_get_line_height(own);
  auto *circle = head_icon({in.x + 6, in.y + (room_h - disc) / 2, disc, disc}, alarm_panel::icon(t.state), hue ? s.key : s.quiet, hue ? s.on_key : s.words);
  if (t.state == "triggered" && awake()) alarm_swing(lv_obj_get_child(circle, 0), icon_h);
  const std::string says = t.available() ? std::string(alarm_state_text(t.state)) : std::string(tr(txt::ha_unavailable)), more = alarm_card_line(t);
  const lv_font_t *face = text_width(says, big) <= room ? big : control_font ? control_font : detail_font;
  const int high = lv_font_get_line_height(face), low = lv_font_get_line_height(text), y = in.y + (room_h - high - low) / 2;
  kit::words(detail_root, says, {.x = at, .y = more.empty() ? in.y + (room_h - high) / 2 : y, .w = room, .font = face, .ink = s.words});
  // The seconds that are left, who changed it last, or why it did not arm: the clock keeps this line up to date.
  opened.status = kit::words(detail_root, more, {.x = at, .y = y + high, .w = room, .font = text, .ink = s.soft});
  rolling_line::roll(opened.status);
  if (disarms) pill({in.x, in.bottom() - foot, in.w, foot}, alarm_panel::MODES[alarm_panel::DISARM].icon, alarm_action_text(alarm_panel::DISARM), s.chosen(), {alarm_mode_tap, static_cast<int>(alarm_panel::DISARM)});
  else choices({in.x, in.bottom() - foot, in.w, foot}, keys, s, alarm_mode_tap, When::COMMAND);
}
'''

def guard(folder):
    """The popup of an alarm panel. Its keypad stays Tessera's."""
    def edit(name, change):
        path = folder / name
        text = change(path.read_text())
        path.unlink()
        path.write_text(text)

    def card(text):
        text = swap(text, '  return alarm_status(t, true);\n}', '''  // The panel says the state itself; this line has what there is besides.
  if (const uint32_t left = alarm_left(t)) return countdown(shown_left(left));
  return t.available() && !t.extra().changed_by.empty() && !alarm_panel::urgent(t.state) ? "By " + t.extra().changed_by : std::string();
}''')
        # The number pad: the dots and the line at the right of the title, the keys over all of the room below, all in one
        # shape. While the alarm goes off they are red, not the ground under them.
        text = swap(text, '''    lv_obj_set_style_bg_color(detail_root, lv_color_hex(theme::state(alarm_panel::RED)), 0);
''', '')
        text = swap(text, '''  const auto l = keypad_layout(m, width, top, bottom, dots_shown(send_after, (unsigned) alarm_pad.code.size()));
''', '''  auto l = keypad_layout(m, width, top, bottom, dots_shown(send_after, (unsigned) alarm_pad.code.size()));
  const lv_font_t *tiny = small_font ? small_font : text;
  const auto &hot = theme::material::hue(theme::material::RED);
  {
    const int x = 6, y = 44, gap = 6, wide = (width - 2 * x - 2 * gap) / 3, high = (bottom + m.gap() - 6 - y - 3 * gap) / 4;
    for (int i = 0; i < 12; ++i) l.keys[i] = {x + i % 3 * (wide + gap), y + i / 3 * (high + gap), wide, high};
    const int shown = static_cast<int>(dots_shown(send_after, (unsigned) alarm_pad.code.size())), line = lv_font_get_line_height(tiny);
    l.dot = 8;
    const int row = shown * l.dot + (shown - 1) * dot_gap(l.dot), up = 6 + (32 - l.dot - 4 - line) / 2;
    l.dots = {width - x - 2 - row, up, row, l.dot};
    const int from = opened.heading ? 6 + 4 + text_width(lv_label_get_text(opened.heading), detail_bar::title_font) + 12 : width / 2;
    l.line = {from, up + l.dot + 4, width - x - 2 - from, line};
  }
''')
        text = swap(text, "{.x = l.line.x, .y = l.line.y, .w = l.line.w, .font = text, .ink = theme::MUTED, .align = LV_TEXT_ALIGN_CENTER}",
                    "{.x = l.line.x, .y = l.line.y, .w = l.line.w, .font = tiny, .ink = theme::MUTED, .align = LV_TEXT_ALIGN_RIGHT}")
        text = swap(text, '  lv_label_set_long_mode(alarm_line, LV_LABEL_LONG_WRAP);\n', '  rolling_line::roll(alarm_line);\n')
        text = swap(text, '  const int radius = std::min(m.radius(), cell.h / 3);\n', '  const int radius = cell.h / 2;\n')
        start = text.index('    const kit::Tone tone = ok ? (red ? ALARM_DARK : kit::ACCENT)'); stop = text.index('    // The keypad keeps its own states', start)
        text = text[:start] + '''    const kit::Tone tone = red ? (ok ? kit::Tone{hot.key, hot.words, hot.on_key} : kit::Tone{hot.tile, theme::mix(hot.words, hot.tile, 60), hot.words})
                           : ok ? kit::Tone{theme::KEY_ON, theme::KEY_PRESSED, theme::KEY_ON_ICON}
                                : kit::Tone{theme::BUTTON, theme::PANEL_TOGGLE_OFF_PRESSED, theme::INK};
''' + text[stop:]
        text, n = re.subn(r'    // On a glass of ink the dark OK key on the red ground.*?\n    if \(ok && red\)[^\n]*\n', '', text, flags=re.S)
        assert n == 1, n
        text = swap(text, 'alarm_red ? theme::state(alarm_panel::RED) : theme::hex(theme::CARD)', 'alarm_red ? theme::material::hue(theme::material::RED).tile : theme::hex(theme::KEY)')
        text = swap(text, 'alarm_red ? theme::hex(theme::ON_ACCENT)\n', 'alarm_red ? theme::material::hue(theme::material::RED).words\n')
        text, n = re.subn(r'    if \(i >= n\) \{\n      lv_obj_set_style_border_width\(dot.*?\n    \}\n', '', text, flags=re.S)
        assert n == 1, n
        text = swap(text, 'alarm_red ? theme::color(theme::ON_ACCENT)\n', 'alarm_red ? lv_color_hex(theme::material::hue(theme::material::RED).words)\n')
        end = text.rindex('}  // namespace runtime_tiles')
        return text[:end] + GUARD.lstrip('\n') + text[end:]

    edit('alarm_panel_lvgl.h', card)
    edit('card_kinds_lvgl.h', lambda t: swap(t, '     .build = render_alarm_detail,\n', '     .build = render_guard_detail,\n'))

# What the settings page has on the AirCard beside Tessera's own rows: the theme, and the words of its own page.
THEME = '''
// ---- the theme (outputs/AirCard770S-Tessera/rail.py): Auto is light by day and dark after sunset
constexpr Row named(Row row, const Own *own) {
  row.own = own;
  return row;
}
inline constexpr const char *THEMES[] = {"Auto", "Light", "Dark"};
inline constexpr Own theme_words{.words = "Theme"}, board_words{.words = "AirCard"}, about_words{.words = "About"}, version_words{.words = "Version"};
inline std::string (*version_text)() = nullptr;
inline int32_t theme_choice = 0;
inline void (*keep_theme)(int32_t) = nullptr;
inline int after_sunset = -1;  // -1: not known yet, and the look stays as it is
inline void follow_theme() {
  static int seen = -1;
  const int now = dark_mode != 0;
  if (seen >= 0 && now != seen) {  // the Dark mode switch in Home Assistant was used: that is a choice as well
    theme_choice = now ? 2 : 1;
    if (keep_theme) keep_theme(theme_choice);
  }
  const int want = theme_choice == 1 ? 0 : theme_choice == 2 ? 1 : after_sunset;
  if (want >= 0 && want != now) set("dark_mode", want);
  seen = dark_mode != 0;
}
inline void choose_theme(int32_t choice) {
  follow_theme();
  theme_choice = std::clamp<int32_t>(choice, 0, 2);
  if (keep_theme) keep_theme(theme_choice);
  follow_theme();
}

'''


def preferences(folder):
    """The settings page: the theme in place of Dark mode, and the parts that do something on a screen with a rail."""
    path = folder / 'tile_tap_lvgl.h'  # the gear in the corner of the home page's sky
    text = swap(path.read_text(), '  if (own) button_view::pressed(w.index, held);\n', '''  lv_point_t at;
  lv_area_t card;
  lv_obj_get_coords(w.tile, &card);
  if (!held && tile.domain() == Domain::WEATHER && tile.display == "sky" && finger_at(at) && at.x > card.x2 - 48 && at.y < card.y1 + 46) {
    if ((!settings_screen::may_open || settings_screen::may_open()) && take_tap(w, tile)) settings_screen::open();
    return;
  }
  if (own) button_view::pressed(w.index, held);
''')
    path.unlink()
    path.write_text(text)
    path = folder / 'settings_screen.cpp'  # cards without an outline, icons on the tiles' rounded squares
    text = path.read_text()
    text = swap(text, 'const int line = theme::hairline(), h = piece.count', 'const int line = 0, h = piece.count')
    text = swap(text, 's.m.radius - theme::hairline()', 's.m.radius')
    text = swap(text, '''  const int size = v.s.m.disc;
''', '''  using namespace theme::material;
  const int size = v.s.m.disc;
  const Hue &tone = hue(v.row->tone == Tone::display ? YELLOW : v.row->tone == Tone::standby ? BLUE : v.row->tone == Tone::extras ? MINT
                        : v.row->tone == Tone::screen ? GRAY : PURPLE);
''')
    text = swap(text, '''                                .ground = disc_role(v.row->tone),
                                .radius = LV_RADIUS_CIRCLE,
''', '''                                .ground = tone.tile,
                                .radius = size * 10 / 32,
''')
    text = swap(text, 'kit::words(disc, v.row->icon, {.font = glyphs(), .ink = theme::ON_ACCENT})', 'kit::words(disc, v.row->icon, {.font = glyphs(), .ink = tone.words})')
    path.unlink()
    path.write_text(text)
    path = folder / 'settings_screen.h'
    text = path.read_text()
    text = swap(text, '  r.line = theme::hairline();\n', '  r.line = 0;\n')
    # A name is never cut: each part of Standby & night is a card of its own, so its brightness needs no second word.
    text = swap(text, '    group(screen_text::txt::settings_standby),\n', '')
    text = swap(text, '    group(screen_text::txt::settings_night),\n', '    group(),\n')
    for name in ('standby', 'night'):
        text = swap(text, f'    number(\n        screen_text::txt::settings_{name}_brightness,', '    number(\n        screen_text::txt::settings_brightness,')
    # About: where it is, what it talks to and what it runs, then the two that take the screen away for a while.
    start = text.index('inline constexpr Row about_rows[] = {'); stop = text.index('    action(\n        screen_text::txt::settings_calibrate_touch', start)
    text = text[:start] + '''inline constexpr Row about_rows[] = {
    info(screen_text::txt::settings_address, [] { return address_text ? address_text() : std::string(); }),
    info(screen_text::txt::settings_wifi, [] { return wifi_text ? wifi_text() : std::string(); }),
    info(screen_text::txt::settings_home_assistant, [] { return link_text ? link_text() : std::string(); }),
    named(info(NO_TEXT, [] { return version_text ? version_text() : std::string(); }), &version_words),
    group(),
''' + text[stop:]
    text = body(text, 'inline Facts screen_facts() {', '''inline Facts screen_facts() {
  const std::string version = version_text ? version_text() : "";
  return {{"Version " + version, version}};
}''')
    text = swap(text, 'std::size(about_rows), 0, nullptr, screen_facts}', 'std::size(about_rows), 0, about_words.words, screen_facts}')
    text = swap(text, 'inline bool has_board_rows() {', 'inline Facts (*board_facts)() = nullptr;\ninline bool has_board_rows() {')
    head = '// ------------------------------------------------------------------ the pages\n'
    text = swap(text, head, head + THEME.lstrip('\n'))
    text = swap(text, '''    toggle(
        screen_text::txt::settings_dark_mode, []() -> int32_t { return dark_mode; },
        [](int32_t value) { set("dark_mode", value); }),
''', '''    named(choice(NO_TEXT, []() -> int32_t { return theme_choice; }, choose_theme, THEMES, 3), &theme_words),
''')
    text = swap(text, '  if (dark_mode) facts.push_back({screen_text::tr(screen_text::txt::settings_dark_mode), ""});\n',
                '  facts.push_back({std::string("Theme ") + THEMES[theme_choice], ""});\n')
    # Page buttons, the home key and turning past the last page belong to the bars the rail replaced. What is left of
    # Navigation, going back Home, stands under Standby & night (build.py).
    start = text.index('inline constexpr Row menu_rows[] = {'); stop = text.index('};\n', start)
    text = text[:start] + '''inline constexpr Row menu_rows[] = {
    page_row(screen_text::txt::settings_display, "\\U000F05A8", 1, Tone::display),
    page_row(screen_text::txt::settings_standby_night, "\\U000F0594", 2, Tone::standby, [] { return can_standby; }),
    named(page_row(screen_text::txt::settings_extras, "\\U000F0493", BOARD_PAGE, Tone::extras, has_board_rows), &board_words),
    named(page_row(screen_text::txt::settings_this_screen, "\\U000F02FD", 4, Tone::screen), &about_words),
    page_row(screen_text::txt::settings_plugins, "\\U000F0A66", PLUGINS_PAGE, Tone::plugins, has_plugin_pages),
''' + text[stop:]
    text = swap(text, '    board.rows = board_rows.data();\n', '    board.words = board_words.words;\n    board.facts = board_facts;\n    board.rows = board_rows.data();\n')
    path.unlink()
    path.write_text(text)


def stand(folder):
    """Standing up. Tessera stands a screen that is not square up with a layout of its own; here the same layout serves
    both ways, so the app is told of none of it and the Rotation setting has all four quarters."""
    def edit(name, *pairs):
        path = folder / name
        text = path.read_text()
        for old, new in pairs:
            text = swap(text, old, new)
        path.unlink()
        path.write_text(text)

    # The rail has the home key and the page's icon. Tessera's own bar, with its mark and a touch area, stays undrawn.
    edit('top_bar_lvgl.h', ('  draw_header(ha_connected() && feed_alive());\n', ''))
    edit('runtime_model.h', ('inline bool canvas_upright = false;\n', '''inline bool canvas_upright = false;
// The AirCard stands up (outputs/AirCard770S-Tessera/rail.py). The layout and its grid stay those of lying down.
inline bool standing_up = false;
'''), ('  canvas_upright = canvas_height > canvas_width;\n', '  standing_up = canvas_height > canvas_width;\n'))
    edit('stored_settings_lvgl.h', ('// When the screen was asked to hang the other way, 0 for never', '''// The Rotation setting as it was kept, before the settings are loaded.
inline int kept_turn() {
  auto kept = esphome::global_preferences->make_preference<uint32_t>(0x524F5431);
  uint32_t turn = 0;
  return kept.load(&turn) && turn <= 270 && turn % 90 == 0 ? static_cast<int>(turn) : 0;
}
// When the screen was asked to hang the other way, 0 for never'''), ('inline uint32_t turn_restart_at = 0;\n', '''inline uint32_t turn_restart_at = 0;
inline void stand_other_way() {  // the setting is kept by then (settings_screen::store)
  if (!turn_restart_at) turn_restart_at = std::max<uint32_t>(1, esphome::millis());
}
'''))
    # Standing up the tiles end where the bar starts, which keeps the edge itself.
    edit('tile_grid_lvgl.h', ('canvas_h - lv_obj_get_y(container) - page_bar_height);', 'canvas_h - lv_obj_get_y(container) - (standing_up ? 0 : page_bar_height));'))
    edit('place_page_lvgl.h', ('lv_obj_get_y(tile_grid) - foot_height(applied_foot);', 'lv_obj_get_y(tile_grid) - (standing_up ? 0 : foot_height(applied_foot));'))
    edit('tick_lvgl.h', ('  turn_restart_at = 0;\n  esphome::App.safe_reboot();\n', '  turn_restart_at = 0;\n  persist_settings();\n  esphome::global_preferences->sync();\n  esphome::aircard::start_again();\n'))
    edit('runtime_tiles.h', ('#pragma once\n', '#pragma once\n#include "esphome/components/aircard/aircard.h"\n'))
