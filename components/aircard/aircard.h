#pragma once
// AirCard 770S hardware for ESPHome's host platform. Paths can be moved with the environment (AIRCARD_FB,
// AIRCARD_TOUCH, AIRCARD_KEYS, AIRCARD_BACKLIGHT), so the program can also run against plain files.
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
#include <string>

namespace esphome::aircard {

static constexpr int WIDTH = 320, HEIGHT = 240;

/// The first IPv4 address that is not loopback or the USB link, or "" without one.
std::string ip_address();

/// The Wi-Fi signal in dBm from the driver, or 0 (Tessera's "no reading") while not joined to a network.
int wifi_rssi();

/// The battery as swiapp, the charge controller, reports it. NAN and -1 until the first reading and when it stops
/// answering, so nothing shows an old or invented number.
float battery_level();
int battery_charging();
float battery_voltage();  // volts
float battery_current();  // milliamps, averaged by the gauge
static constexpr int NO_CURRENT = -1000000;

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

/// The kernel's input_event as a 32-bit Linux 3.0 writes it. musl's own struct has 64-bit time and would not match.
struct KernelEvent {
  unsigned long sec, usec;
  uint16_t type, code;
  int32_t value;
};

/// RGB565 framebuffer. Rows LVGL touched are written once per main loop, as each write goes out to the panel.
class FbDisplay final : public display::Display {
 public:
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
  int get_width_internal() override { return WIDTH; }
  int get_height_internal() override { return HEIGHT; }
  void dirty_(int top, int bottom);
  uint16_t pixels_[HEIGHT][WIDTH]{};
  int top_{HEIGHT}, bottom_{-1}, fd_{-1};
};

#ifdef USE_TOUCHSCREEN
class EvdevTouch final : public touchscreen::Touchscreen {
 public:
  void setup() override;
  void update_touches() override;
  /// What Tessera's calibration wizard sets and reads.
  void set_raw_correction(float xx, float xy, float xc, float yx, float yy, float yc);
  int16_t filtered_raw_x() const { return this->x_; }
  int16_t filtered_raw_y() const { return this->y_; }

 protected:
  int fd_{-1};
  int16_t x_{0}, y_{0};
  bool down_{false}, tapped_{false};
  float c_[6]{1, 0, 0, 0, 1, 0};
};
#endif

#ifdef USE_OUTPUT
class Backlight final : public Component, public output::FloatOutput {
 public:
  void write_state(float state) override;
};
#endif

#ifdef USE_BINARY_SENSOR
class PowerKey final : public Component, public binary_sensor::BinarySensor {
 public:
  void setup() override;
  void loop() override;

 protected:
  int fd_{-1};
};
#endif

}  // namespace esphome::aircard
#endif
