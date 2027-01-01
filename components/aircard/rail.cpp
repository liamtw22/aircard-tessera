#ifdef USE_HOST
#include "rail.h"
#include <algorithm>
#include <cmath>

namespace esphome::aircard {

// The dashboard's colours (material.py): page, the patch behind the chosen icon, the icon on it, the other icons, and
// the patch and icon of the way back out of a popup.
struct Look {
  uint32_t page, patch, chosen, other, back, on_back;
};
static constexpr Look DARK{0x080C10, 0x475174, 0xDDE2FF, 0x8F909B, 0xBBC5EE, 0x353F61};
static constexpr Look LIGHT{0xF7F7FF, 0xB7C5FA, 0x303E6B, 0x797A84, 0x505D8C, 0xFAF8FF};
static constexpr int MOST = 6, EDGE = 6, GAP = 4, CORNER = 14;  // the same edge as the tiles and the popups keep
static const char *const ARROW_LEFT = "\U000F004D", *const DOT = "\U000F0765";

static Color mix(uint32_t under, uint32_t over, float share) {
  const auto part = [&](int shift) {
    const float a = under >> shift & 255, b = over >> shift & 255;
    return static_cast<uint8_t>(std::lround(a + (b - a) * share));
  };
  return Color(part(16), part(8), part(0));
}

void Rail::key_(int index, int x0, int y0, int w, int h) {
  const Look &look = this->state_.dark ? DARK : LIGHT;
  const bool here = index == this->state_.page, back = here && this->state_.card, held = index == this->shown_held_;
  uint32_t patch = back ? look.back : here ? look.patch : look.page;
  if (held && !here)
    patch = this->state_.dark ? 0x24252E : 0xE2E1ED;
  // The patch with smooth corners: how much of a pixel it covers follows from the distance to the corner's middle.
  for (int y = 0; y < h; y++) {
    for (int x = 0; x < w; x++) {
      const float dx = std::max({CORNER - (x + 0.5f), x + 0.5f - (w - CORNER), 0.0f});
      const float dy = std::max({CORNER - (y + 0.5f), y + 0.5f - (h - CORNER), 0.0f});
      const float share = std::clamp(CORNER + 0.5f - std::sqrt(dx * dx + dy * dy), 0.0f, 1.0f);
      this->draw_pixel_at(x0 + x, y0 + y, mix(look.page, patch, share));
    }
  }
  const std::string &own = index < static_cast<int>(this->state_.icons.size()) ? this->state_.icons[index] : "";
  const uint32_t own_tone = index < static_cast<int>(this->state_.tones.size()) ? this->state_.tones[index] : 0;
  const uint32_t ink = back ? look.on_back : own_tone ? own_tone : here ? look.chosen : look.other;
  this->print(x0 + w / 2, y0 + h / 2, this->icons_, mix(ink, ink, 0), display::TextAlign::CENTER,
              back ? ARROW_LEFT : own.empty() ? DOT : own.c_str(), mix(patch, patch, 0));
}

void Rail::draw_() {
  const Look &look = this->state_.dark ? DARK : LIGHT;
  this->filled_rectangle(0, 0, this->get_width(), this->get_height(), mix(look.page, look.page, 0));
  const int keys = std::min<int>(this->state_.icons.size(), MOST);
  const int thick = FbDisplay::RAIL - 2 * EDGE;
  if (this->screen_->upright()) {  // the same share of the width for each, its patch in the middle of it
    const int room = HEIGHT - 2 * EDGE, wide = std::min(room / std::max(keys, 1), thick);
    for (int i = 0; i < keys; i++)
      this->key_(i, EDGE + (room * (2 * i + 1) / keys - wide) / 2, EDGE, wide, thick);
    return;
  }
  const int room = HEIGHT - 2 * EDGE + GAP;
  for (int i = 0; i < keys; i++)
    this->key_(i, EDGE, EDGE + room * i / keys, thick, room / keys - GAP);
}

int Rail::held() const {
  const int row = rail_finger();
  const int keys = std::min<int>(this->state_.icons.size(), MOST);
  return row < 0 || keys == 0 ? -1 : std::min(row * keys / HEIGHT, keys - 1);
}

void Rail::show(const RailState &state) {
  const int held = this->held();
  if (this->drawn_ && state == this->state_ && held == this->shown_held_)
    return;
  this->state_ = state;
  this->shown_held_ = held;
  this->drawn_ = true;
  this->screen_->rail_shown(true);
  this->draw_();
}

int Rail::tapped() {
  const int row = rail_tap();
  const int keys = std::min<int>(this->state_.icons.size(), MOST);
  return row < 0 || keys == 0 ? -1 : std::min(row * keys / HEIGHT, keys - 1);
}

}  // namespace esphome::aircard
#endif
