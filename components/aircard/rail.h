#pragma once
// The side rail: the pages as icons in a strip at the left of the glass. Tessera does not know about it. Its screen is
// the rest of the glass (FbDisplay's `left`), so its cards and popups fit beside the rail and never cover it.
#ifdef USE_HOST
#include "aircard.h"
#include "esphome/components/font/font.h"
#include <vector>

namespace esphome::aircard {

struct RailState {
  int page = -1;      // the page on the glass
  bool card = false;  // a popup is open: the page's own icon is the way back
  bool dark = true;
  std::vector<std::string> icons;  // one glyph per page
  std::vector<uint32_t> tones;     // and its colour, 0 for the usual one
  bool operator==(const RailState &) const = default;
};

class Rail final : public display::Display {
 public:
  void set_screen(FbDisplay *screen) { this->screen_ = screen; }
  void set_icons(font::Font *icons) { this->icons_ = icons; }
  display::DisplayType get_display_type() override { return display::DISPLAY_TYPE_COLOR; }
  void update() override {}
  void draw_pixel_at(int x, int y, Color color) override { this->screen_->put_pixel(x, y, color); }
  /// What the rail shows. Draws only when something changed.
  void show(const RailState &state);
  /// The page whose key was tapped since the last question, or -1.
  int tapped();
  /// The key under a finger, or -1.
  int held() const;

 protected:
  int get_width_internal() override { return FbDisplay::RAIL; }
  int get_height_internal() override { return HEIGHT; }
  void draw_();
  void key_(int index, int top, int height);
  FbDisplay *screen_{nullptr};
  font::Font *icons_{nullptr};
  RailState state_;
  int shown_held_{-1};  // the key drawn as under a finger
  bool drawn_{false};
};

}  // namespace esphome::aircard
#endif
