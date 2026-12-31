#ifdef USE_HOST
#include "aircard.h"
#include "esphome/core/log.h"
#include "esphome/components/display/display_color_utils.h"
#include <arpa/inet.h>
#include <atomic>
#include <chrono>
#include <thread>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <ifaddrs.h>
#include <net/if.h>
#include <unistd.h>

namespace esphome::aircard {

static const char *const TAG = "aircard";

static const char *path(const char *variable, const char *standard) {
  const char *set = std::getenv(variable);
  return set != nullptr ? set : standard;
}

std::string ip_address() {
  ifaddrs *all = nullptr;
  std::string found;
  if (getifaddrs(&all) != 0)
    return found;
  for (ifaddrs *i = all; i != nullptr && found.empty(); i = i->ifa_next) {
    if (i->ifa_addr == nullptr || i->ifa_addr->sa_family != AF_INET || (i->ifa_flags & IFF_LOOPBACK))
      continue;
    if (std::strncmp(i->ifa_name, "eth", 3) != 0 && std::strncmp(i->ifa_name, "wlan", 4) != 0)
      continue;
    char text[INET_ADDRSTRLEN];
    if (inet_ntop(AF_INET, &reinterpret_cast<sockaddr_in *>(i->ifa_addr)->sin_addr, text, sizeof(text)) != nullptr)
      found = text;
  }
  freeifaddrs(all);
  return found;
}

int wifi_rssi() {
  // "eth0: 0001  255   160   160 ...": status, quality, level and noise. The level is dBm + 256.
  int carrier = 0, level = 0;
  if (FILE *f = std::fopen("/sys/class/net/eth0/carrier", "r")) {
    if (std::fscanf(f, "%d", &carrier) != 1)
      carrier = 0;
    std::fclose(f);
  }
  if (carrier == 0)
    return 0;
  if (FILE *f = std::fopen("/proc/net/wireless", "r")) {
    char line[160];
    while (std::fgets(line, sizeof(line), f) != nullptr) {
      if (const char *at = std::strstr(line, "eth0:"))
        std::sscanf(at, "eth0: %*s %*d%*[. ] %d", &level);
    }
    std::fclose(f);
  }
  if (level > 0)
    level -= 256;
  return level < 0 ? level : 0;
}

// "dx battery" prints lines such as " [BatPercentInt] - 99" and " [BatStatus] - Charging". It runs on a thread of its
// own: at boot swiapp may not answer yet, and the screen must not wait for it. BatPercentInt is the gauge's percentage.
// BatPercent is the one for AT&T's screen, which still says 100 when the gauge is lower.
static std::atomic<int> bat_percent{-1}, bat_charging{-1}, bat_millivolts{0}, bat_milliamps{NO_CURRENT};

static void read_battery() {
  while (true) {
    int percent = -1, charging = -1, millivolts = 0, milliamps = NO_CURRENT;
    if (FILE *f = popen("timeout -t 5 dx battery 2>/dev/null", "r")) {
      char line[160];
      while (std::fgets(line, sizeof(line), f) != nullptr) {
        if (const char *at = std::strstr(line, "[BatPercentInt] - "))
          std::sscanf(at + 18, "%d", &percent);
        else if (const char *volt = std::strstr(line, "[BatVoltage] - "))
          std::sscanf(volt + 15, "%d", &millivolts);
        else if (const char *amp = std::strstr(line, "[BatAvgCurr] - "))
          std::sscanf(amp + 15, "%d", &milliamps);
        else if (const char *state = std::strstr(line, "[BatStatus] - "))
          charging = std::strncmp(state + 14, "Charging", 8) == 0;
      }
      pclose(f);
    }
    const bool good = percent >= 0 && percent <= 100;
    bat_percent = good ? percent : -1;
    bat_charging = good ? charging : -1;
    bat_millivolts = good ? millivolts : 0;
    bat_milliamps = good ? milliamps : NO_CURRENT;
    std::this_thread::sleep_for(std::chrono::seconds(good ? 30 : 5));
  }
}

static void start_battery() {
  static bool started = false;
  if (!started) {
    started = true;
    std::thread(read_battery).detach();
  }
}

float battery_level() {
  start_battery();
  const int percent = bat_percent;
  return percent < 0 ? NAN : static_cast<float>(percent);
}

int battery_charging() {
  start_battery();
  return bat_charging;
}

float battery_voltage() {
  start_battery();
  const int millivolts = bat_millivolts;
  return millivolts <= 0 ? NAN : millivolts / 1000.0f;
}

float battery_current() {
  start_battery();
  const int milliamps = bat_milliamps;
  return milliamps == NO_CURRENT ? NAN : static_cast<float>(milliamps);
}

// ---- screen

void FbDisplay::setup() {
  this->fd_ = open(path("AIRCARD_FB", "/dev/fb0"), O_RDWR | O_CLOEXEC);
  if (this->fd_ < 0) {
    ESP_LOGE(TAG, "Cannot open the framebuffer: %s", std::strerror(errno));
    this->mark_failed();
    return;
  }
  this->dirty_(0, HEIGHT - 1);
}

void FbDisplay::dump_config() { LOG_DISPLAY("", "AirCard framebuffer", this); }

void FbDisplay::dirty_(int top, int bottom) {
  this->top_ = std::min(this->top_, top);
  this->bottom_ = std::max(this->bottom_, bottom);
}

void FbDisplay::loop() {
  if (this->bottom_ < this->top_)
    return;
  const size_t size = (this->bottom_ - this->top_ + 1) * sizeof(this->pixels_[0]);
  const off_t at = this->top_ * sizeof(this->pixels_[0]);
  if (pwrite(this->fd_, this->pixels_[this->top_], size, at) != static_cast<ssize_t>(size))
    ESP_LOGW(TAG, "Framebuffer write failed: %s", std::strerror(errno));
  this->top_ = HEIGHT;
  this->bottom_ = -1;
}

void FbDisplay::draw_pixels_internal(int x_start, int y_start, int w, int h, const uint8_t *ptr,
                                     display::ColorBitness bitness, bool big_endian, int x_offset, int y_offset,
                                     int x_pad) {
  if (this->rotation_ != display::DISPLAY_ROTATION_0_DEGREES || bitness != display::COLOR_BITNESS_565) {
    Display::draw_pixels_internal(x_start, y_start, w, h, ptr, bitness, big_endian, x_offset, y_offset, x_pad);
    return;
  }
  const int stride = x_offset + w + x_pad;
  const int left = std::max(x_start, 0), right = std::min(x_start + w, WIDTH);
  const int top = std::max(y_start, 0), bottom = std::min(y_start + h, HEIGHT);
  if (left >= right || top >= bottom)
    return;
  for (int y = top; y < bottom; y++) {
    const uint8_t *from = ptr + (stride * (y - y_start + y_offset) + x_offset + left - x_start) * 2;
    uint16_t *to = &this->pixels_[y][left];
    std::memcpy(to, from, (right - left) * 2);
    if (big_endian) {
      for (int x = 0; x < right - left; x++)
        to[x] = __builtin_bswap16(to[x]);
    }
  }
  this->dirty_(top, bottom - 1);
}

void FbDisplay::draw_pixel_at(int x, int y, Color color) {
  switch (this->rotation_) {
    case display::DISPLAY_ROTATION_90_DEGREES:
      std::swap(x, y);
      x = WIDTH - x - 1;
      break;
    case display::DISPLAY_ROTATION_180_DEGREES:
      x = WIDTH - x - 1;
      y = HEIGHT - y - 1;
      break;
    case display::DISPLAY_ROTATION_270_DEGREES:
      std::swap(x, y);
      y = HEIGHT - y - 1;
      break;
    default:
      break;
  }
  if (x < 0 || y < 0 || x >= WIDTH || y >= HEIGHT)
    return;
  this->pixels_[y][x] = display::ColorUtil::color_to_565(color);
  this->dirty_(y, y);
}

// ---- touch

#ifdef USE_TOUCHSCREEN
void EvdevTouch::setup() {
  this->fd_ = open(path("AIRCARD_TOUCH", "/dev/input/event1"), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
  if (this->fd_ < 0) {
    ESP_LOGE(TAG, "Cannot open the touch panel: %s", std::strerror(errno));
    this->mark_failed();
  }
}

void EvdevTouch::set_raw_correction(float xx, float xy, float xc, float yx, float yy, float yc) {
  const float c[6] = {xx, xy, xc, yx, yy, yc};
  std::memcpy(this->c_, c, sizeof(c));
}

void EvdevTouch::update_touches() {
  KernelEvent event;
  while (read(this->fd_, &event, sizeof(event)) == static_cast<ssize_t>(sizeof(event))) {
    if (event.type == 3 && event.code == 0) {
      this->x_ = event.value;
    } else if (event.type == 3 && event.code == 1) {
      this->y_ = event.value;
    } else if (event.type == 1 && event.code == 330) {
      this->down_ = event.value != 0;
      this->tapped_ |= this->down_;  // a tap shorter than one read still counts
    }
  }
  if (this->down_ || this->tapped_) {
    const float x = this->x_, y = this->y_;
    const auto fit = [](float v) { return static_cast<int16_t>(std::lround(std::min(std::max(v, 0.0f), 4095.0f))); };
    this->add_raw_touch_position_(0, fit(this->c_[0] * x + this->c_[1] * y + this->c_[2]),
                                  fit(this->c_[3] * x + this->c_[4] * y + this->c_[5]));
  }
  this->tapped_ = false;
}
#endif

// ---- backlight

#ifdef USE_OUTPUT
void Backlight::write_state(float state) {
  const int fd = open(path("AIRCARD_BACKLIGHT", "/sys/class/backlight/ili9341bl/brightness"), O_WRONLY | O_CLOEXEC);
  if (fd < 0)
    return;
  char text[8];
  const int size = std::snprintf(text, sizeof(text), "%d", static_cast<int>(std::lround(state * 255.0f)));
  if (write(fd, text, size) != size)
    ESP_LOGW(TAG, "Backlight write failed: %s", std::strerror(errno));
  close(fd);
}
#endif

// ---- power key

#ifdef USE_BINARY_SENSOR
void PowerKey::setup() {
  this->fd_ = open(path("AIRCARD_KEYS", "/dev/input/event0"), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
  this->publish_initial_state(false);
  if (this->fd_ < 0)
    this->mark_failed();
}

void PowerKey::loop() {
  KernelEvent event;
  while (read(this->fd_, &event, sizeof(event)) == static_cast<ssize_t>(sizeof(event))) {
    if (event.type == 1 && event.code == 116 && event.value != 2)
      this->publish_state(event.value != 0);
  }
}
#endif

}  // namespace esphome::aircard
#endif
