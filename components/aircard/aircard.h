#pragma once
// AirCard 770S hardware for ESPHome's host platform. Paths can be moved with the environment (AIRCARD_FB,
// AIRCARD_TOUCH, AIRCARD_KEYS, AIRCARD_BACKLIGHT, AIRCARD_LED, AIRCARD_MODEM), so the program can also run against plain files.
#ifdef USE_HOST
#include "esphome/core/component.h"
#include "esphome/core/defines.h"
#include "esphome/components/display/display.h"
#ifdef USE_TOUCHSCREEN
#include "esphome/components/touchscreen/touchscreen.h"
#endif
#ifdef USE_OUTPUT
#include "esphome/components/output/float_output.h"
#endif
#ifdef USE_BINARY_SENSOR
#include "esphome/components/binary_sensor/binary_sensor.h"
#endif
#include <cmath>
#include <string>

namespace esphome::aircard {

static constexpr int WIDTH = 320, HEIGHT = 240;

/// The first IPv4 address that is not loopback or the USB link, or "" without one.
std::string ip_address();

/// The Wi-Fi signal in dBm from the driver, or 0 (Tessera's "no reading") while not joined to a network.
int wifi_rssi();

/// What swiapp, the charge controller, and the modem report. "", NAN and -1 until the first reading and when they stop
/// answering, so nothing shows an old or invented value.
std::string reading(const char *name);
float number(const char *name);
float battery_level();
int battery_charging();
int battery_problem();
std::string power_source();
/// "87%, charging" for the settings page.
std::string battery_line();
std::string sim_card();
int mobile_radio();
void mobile_radio(bool on);
/// Why the AirCard started this time.
std::string restart_reason();
/// Megabytes, with what Linux gives back when a program asks.
float free_memory();
void power_off();
/// Stops in the boot loader, where the system can be repaired over the cable. Only the AirCard's own Linux has a safe way
/// there, not AT&T's system. Taking the battery out, or "fastboot reboot", ends it.
bool can_repair();
void repair_mode();
/// Real deep sleep while the screen is off and the battery feeds the AirCard; only its own Linux knows how. See sleep.cpp.
bool can_sleep();
/// On the battery, with deep sleep switched on: a screen in standby is dark then, whatever its settings say.
bool dark_rest();
void wants_sleep(bool on);
/// Dark altogether, and not about to be switched off.
bool resting();
void sleep_if_quiet(bool free);
/// True once every five minutes that were mostly slept: time for what Home Assistant should know.
bool readings_due();
/// Asks for the battery's state now, not at the next round.
void read_again();
/// Starts the program afresh in the same process, so that boot.sh sees no stop. For turning a quarter: everything that is
/// measured from the glass is measured at the start.
void start_again();

/// The same in Tessera's battery_status::host_reading, which holds a made-up 76% otherwise.
template<typename Reading> void fill_battery(Reading &reading) {
  reading.present = true;
  reading.level = battery_level();
  reading.charging = battery_charging();
}

/// Puts the AirCard's own network in Tessera's wifi_status::host_link, which holds a made-up good signal otherwise.
template<typename Link> void fill_link(Link &link) {
  link.wifi = true;
  link.rssi = wifi_rssi();
  link.joined = link.rssi < 0;
  link.connected = link.joined && !ip_address().empty();
}

/// The finger on the side rail: the row it is on now, or -1; and the row where one was lifted since the last question.
int rail_finger();
int rail_tap();
/// Off altogether, not just dimmed: touches count for nothing then, and the main loop takes longer breaks.
void screen_is_off(bool off);

/// The kernel's input_event as a 32-bit Linux 3.0 writes it. musl's own struct has 64-bit time and would not match.
struct KernelEvent {
  unsigned long sec, usec;
  uint16_t type, code;
  int32_t value;
};

/// RGB565 framebuffer. Rows LVGL touched are written once per main loop, as each write goes out to the panel.
///
/// Tessera gets the glass without a strip at the left, which belongs to the side rail (rail.h). Standing up, turned by a
/// quarter, the same strip is the bar at the foot. `turned`: by 180 or 270 degrees, so the strip is at the other end.
class FbDisplay final : public display::Display {
 public:
  static constexpr int RAIL = 56;
  void turn(int degrees) { this->degrees_ = degrees; }
  bool turned() const { return this->degrees_ >= 180; }
  bool upright() const { return this->degrees_ % 180 != 0; }
  int degrees() const { return this->degrees_; }
  /// Without a rail, before Home Assistant has sent the pages, Tessera's part is in the middle of the glass and what is
  /// left beside it goes on in the same colours.
  void rail_shown(bool shown);
  bool rail_shown() const { return this->rail_; }
  /// The column where Tessera's part starts.
  int start() const { return !this->rail_ ? RAIL / 2 : this->turned() ? 0 : RAIL; }
  /// A pixel of the rail, or of the bar at the foot, seen the way the AirCard hangs.
  void put_pixel(int x, int y, Color color);
  display::DisplayType get_display_type() override { return display::DISPLAY_TYPE_COLOR; }
  float get_setup_priority() const override { return setup_priority::HARDWARE; }
  void setup() override;
  void loop() override;
  void update() override { this->do_update_(); }
  void dump_config() override;
  void draw_pixel_at(int x, int y, Color color) override;

 protected:
  void draw_pixels_internal(int x_start, int y_start, int w, int h, const uint8_t *ptr, display::ColorBitness bitness,
                            bool big_endian, int x_offset, int y_offset, int x_pad) override;
  int get_width_internal() override { return WIDTH - RAIL; }
  int get_height_internal() override { return HEIGHT; }
  void dirty_(int top, int bottom);
  uint16_t pixels_[HEIGHT][WIDTH]{};
  int top_{HEIGHT}, bottom_{-1}, fd_{-1};
  int degrees_{0};
  bool rail_{false};
};

#ifdef USE_TOUCHSCREEN
class EvdevTouch final : public touchscreen::Touchscreen {
 public:
  void setup() override;
  void update_touches() override;
  /// What Tessera's calibration wizard sets and reads.
  void set_raw_correction(float xx, float xy, float xc, float yx, float yy, float yc);
  int16_t filtered_raw_x() const { return static_cast<int16_t>(std::lround(this->x_ + this->beside_())); }
  int16_t filtered_raw_y() const { return this->y_; }

 protected:
  float per_pixel_() const { return (this->x_raw_max_ - this->x_raw_min_) / static_cast<float>(WIDTH - FbDisplay::RAIL); }
  /// How far Tessera's part is from where the touch range has it, right after the rail, in the panel's own readings.
  float beside_() const;
  int fd_{-1};
  int16_t x_{0}, y_{0};
  bool down_{false}, tapped_{false}, on_rail_{false}, landed_{false}, deaf_{false};
  float c_[6]{1, 0, 0, 0, 1, 0};
};
#endif

#ifdef USE_OUTPUT
class Backlight final : public Component, public output::FloatOutput {
 public:
  void write_state(float state) override;
  void loop() override;

 protected:
  void light_();
  int wanted_() const;
  int level_{-1};  // what the light should be, 0 to 255
  uint32_t looked_{0};
};

class Led final : public Component, public output::BinaryOutput {
 public:
  void setup() override;
  void write_state(bool on) override;
};
#endif

#ifdef USE_BINARY_SENSOR
class PowerKey final : public Component, public binary_sensor::BinarySensor {
 public:
  void setup() override;
  void loop() override;
  void off_when_let_go();

 protected:
  int fd_{-1};
  uint32_t down_at_{0};
  bool gone_{false};
};
#endif

}  // namespace esphome::aircard
#endif
