#ifdef USE_HOST
#include "aircard.h"
#include "esphome/core/application.h"
#include "esphome/core/hal.h"
#include "esphome/core/log.h"
#include "esphome/core/wake.h"
#include "esphome/components/display/display_color_utils.h"
#include <arpa/inet.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <ifaddrs.h>
#include <linux/input.h>
#include <net/if.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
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
  if (!this->rail_) {
    const int from = this->start(), to = from + WIDTH - RAIL;
    for (int y = this->top_; y <= this->bottom_; y++) {
      std::fill_n(this->pixels_[y], from, this->pixels_[y][from]);
      std::fill_n(&this->pixels_[y][to], WIDTH - to, this->pixels_[y][to - 1]);
    }
  }
  const size_t size = (this->bottom_ - this->top_ + 1) * sizeof(this->pixels_[0]);
  const off_t at = this->top_ * sizeof(this->pixels_[0]);
  if (pwrite(this->fd_, this->pixels_[this->top_], size, at) != static_cast<ssize_t>(size))
    ESP_LOGW(TAG, "Framebuffer write failed: %s", std::strerror(errno));
  this->top_ = HEIGHT;
  this->bottom_ = -1;
}

void FbDisplay::rail_shown(bool shown) {
  if (shown == this->rail_)
    return;
  const int from = this->start();
  this->rail_ = shown;
  for (auto &row : this->pixels_)  // Tessera does not draw again what has not changed for it
    std::memmove(&row[this->start()], &row[from], (WIDTH - RAIL) * sizeof(row[0]));
  this->dirty_(0, HEIGHT - 1);
}

void FbDisplay::draw_pixels_internal(int x_start, int y_start, int w, int h, const uint8_t *ptr,
                                     display::ColorBitness bitness, bool big_endian, int x_offset, int y_offset,
                                     int x_pad) {
  if (this->rotation_ != display::DISPLAY_ROTATION_0_DEGREES || bitness != display::COLOR_BITNESS_565) {
    Display::draw_pixels_internal(x_start, y_start, w, h, ptr, bitness, big_endian, x_offset, y_offset, x_pad);
    return;
  }
  const int stride = x_offset + w + x_pad;
  const int left = std::max(x_start, 0), right = std::min(x_start + w, WIDTH - RAIL), strip = this->start();
  const int top = std::max(y_start, 0), bottom = std::min(y_start + h, HEIGHT);
  if (left >= right || top >= bottom)
    return;
  for (int y = top; y < bottom; y++) {
    const uint8_t *from = ptr + (stride * (y - y_start + y_offset) + x_offset + left - x_start) * 2;
    uint16_t *to = &this->pixels_[y][strip + left];
    std::memcpy(to, from, (right - left) * 2);
    if (big_endian) {
      for (int x = 0; x < right - left; x++)
        to[x] = __builtin_bswap16(to[x]);
    }
  }
  this->dirty_(top, bottom - 1);
}

void FbDisplay::put_pixel(int x, int y, Color color) {
  const int across = this->upright() ? y : x, along = this->upright() ? x : y;
  if (across < 0 || along < 0 || across >= RAIL || along >= HEIGHT)
    return;
  // The glass's left edge is the rail's outer one. Standing up it is the lower one, and the bar counts from above.
  x = this->upright() ? RAIL - 1 - across : across;
  y = along;
  if (this->turned()) {
    x = WIDTH - 1 - x;
    y = HEIGHT - 1 - y;
  }
  this->pixels_[y][x] = display::ColorUtil::color_to_565(color);
  this->dirty_(y, y);
}

void FbDisplay::draw_pixel_at(int x, int y, Color color) {
  switch (this->rotation_) {
    case display::DISPLAY_ROTATION_90_DEGREES:
      std::swap(x, y);
      x = WIDTH - RAIL - x - 1;
      break;
    case display::DISPLAY_ROTATION_180_DEGREES:
      x = WIDTH - RAIL - x - 1;
      y = HEIGHT - y - 1;
      break;
    case display::DISPLAY_ROTATION_270_DEGREES:
      std::swap(x, y);
      y = HEIGHT - y - 1;
      break;
    default:
      break;
  }
  if (x < 0 || y < 0 || x >= WIDTH - RAIL || y >= HEIGHT)
    return;
  this->pixels_[y][this->start() + x] = display::ColorUtil::color_to_565(color);
  this->dirty_(y, y);
}

// ---- touch and key

static std::atomic<int> finger_row{-1}, tap_row{-1};
static std::atomic<bool> panel_slept{false};
/// The AirCard is about to go off: the light stays out, whatever it should be.
static std::atomic<bool> leaving{false};
/// The screen is off altogether, not just dimmed.
static std::atomic<bool> screen_off{false};
static bool light_out = false;

int rail_finger() { return finger_row; }
int rail_tap() { return tap_row.exchange(-1); }

/// Nobody looks: the main loop takes a break of a tenth of a second instead of a sixtieth. Home Assistant and the button
/// still wake it at once.
static void pace() { App.set_loop_interval(screen_off && light_out ? 100 : 16); }
bool resting() { return screen_off && light_out && !leaving; }

void screen_is_off(bool off) {
  screen_off = off;
  pace();
}

/// Keeps the device for this program while it runs. swiapp reads the panel and the key as well, and answered each press
/// of the key with a change of the backlight of its own. What it still does without them: Backlight::loop().
static void keep(int fd) {
  if (ioctl(fd, EVIOCGRAB, 1) != 0)
    ESP_LOGW(TAG, "Cannot keep the input for this program alone: %s", std::strerror(errno));
}

#ifdef USE_TOUCHSCREEN
void EvdevTouch::setup() {
  this->fd_ = open(path("AIRCARD_TOUCH", "/dev/input/event1"), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
  if (this->fd_ < 0) {
    ESP_LOGE(TAG, "Cannot open the touch panel: %s", std::strerror(errno));
    this->mark_failed();
    return;
  }
  keep(this->fd_);
}

void EvdevTouch::set_raw_correction(float xx, float xy, float xc, float yx, float yy, float yc) {
  const float c[6] = {xx, xy, xc, yx, yy, yc};
  std::memcpy(this->c_, c, sizeof(c));
}

float EvdevTouch::beside_() const {
  return (FbDisplay::RAIL - static_cast<const FbDisplay *>(this->display_)->start()) * this->per_pixel_();
}

void EvdevTouch::update_touches() {
  if (panel_slept.exchange(false))  // the driver does not say that a finger went up while the panel slept
    this->down_ = false;
  // A pocket touches a screen that is off as well. Such a touch counts for nothing, also when the light comes on under it.
  if (screen_off)
    this->deaf_ = true;
  else if (!this->down_)
    this->deaf_ = false;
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
  if (this->deaf_) {
    this->tapped_ = this->landed_ = false;
    finger_row = -1;
    return;
  }
  if (this->down_ || this->tapped_) {
    const float beside = this->beside_(), x = this->x_ + beside, y = this->y_;
    const auto fit = [](float v) { return static_cast<int16_t>(std::lround(std::min(std::max(v, 0.0f), 4095.0f))); };
    const float at_x = this->c_[0] * x + this->c_[1] * y + this->c_[2];
    const float at_y = this->c_[3] * x + this->c_[4] * y + this->c_[5];
    // Readings of the panel as board/aircard770s.yaml has them: Tessera's part starts at x_raw_min_, the rail before it.
    const auto *screen = static_cast<FbDisplay *>(this->display_);
    const bool in_rail = screen->rail_shown() && (screen->turned() ? at_x > this->x_raw_max_ : at_x < this->x_raw_min_);
    if (!this->landed_)  // where a finger lands decides for as long as it stays
      this->on_rail_ = in_rail;
    this->landed_ = true;
    if (this->on_rail_) {
      const int row = static_cast<int>((at_y - this->y_raw_min_) * HEIGHT / (this->y_raw_max_ - this->y_raw_min_));
      finger_row = std::min(std::max(screen->turned() ? HEIGHT - 1 - row : row, 0), HEIGHT - 1);
    } else {
      this->add_raw_touch_position_(0, fit(at_x), fit(at_y));
    }
  }
  if (!this->down_ && this->landed_) {
    if (this->on_rail_)
      tap_row = finger_row.load();
    finger_row = -1;
    this->landed_ = false;
  }
  this->tapped_ = false;
}
#endif

// ---- backlight

#ifdef USE_OUTPUT
static const char *light_file() { return path("AIRCARD_BACKLIGHT", "/sys/class/backlight/ili9341bl/brightness"); }

static bool put_number(const char *file, int value) {
  const int fd = open(file, O_WRONLY | O_TRUNC | O_CLOEXEC);
  if (fd < 0)
    return false;
  char text[8];
  const int size = std::snprintf(text, sizeof(text), "%d", value);
  const bool good = write(fd, text, size) == size;
  close(fd);
  return good;
}

/// The number in a file, or -1.
static int number_in(const char *file) {
  char text[12]{};
  const int fd = open(file, O_RDONLY | O_CLOEXEC);
  if (fd < 0)
    return -1;
  const ssize_t size = read(fd, text, sizeof(text) - 1);
  close(fd);
  return size > 0 ? std::atoi(text) : -1;
}

int Backlight::wanted_() const { return leaving ? 0 : this->level_; }

void Backlight::light_() {
  if (!put_number(light_file(), this->wanted_()))
    ESP_LOGW(TAG, "Backlight write failed: %s", std::strerror(errno));
}

void Backlight::write_state(float state) {
  this->level_ = static_cast<int>(std::lround(state * 255.0f));
  light_out = this->level_ == 0;
  pace();
  this->light_();
}

/// swiapp has a screen timeout of its own: it lights the screen when it starts and when the cable goes in or out, and a
/// minute later, as it no longer hears of keys and fingers (keep), it puts out the light and the touch panel to sleep.
/// Both are set right again here within a twentieth of a second.
void Backlight::loop() {
  const uint32_t now = millis();
  if (now - this->looked_ < 50)
    return;
  this->looked_ = now;
  const char *panel = path("AIRCARD_PANEL", "/sys/bus/i2c/devices/0-0049/pwr_save");
  if (number_in(panel) == 1) {
    ESP_LOGI(TAG, "swiapp put the touch panel to sleep, waking it");
    if (put_number(panel, 0))
      panel_slept = true;
  }
  if (this->level_ >= 0 && number_in(light_file()) != this->wanted_())
    this->light_();
}
#endif

#ifdef USE_BINARY_SENSOR
void PowerKey::setup() {
  this->fd_ = open(path("AIRCARD_KEYS", "/dev/input/event0"), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
  this->publish_initial_state(false);
  if (this->fd_ < 0) {
    this->mark_failed();
    return;
  }
  keep(this->fd_);
  struct stat info;
  if (fstat(this->fd_, &info) == 0 && S_ISCHR(info.st_mode))
    wake_register_fd(this->fd_);  // a press does not wait for the main loop's next round
}

void PowerKey::loop() {
  KernelEvent event;
  while (read(this->fd_, &event, sizeof(event)) == static_cast<ssize_t>(sizeof(event))) {
    if (event.type == 1 && event.code == 116 && event.value != 2)
      this->publish_state(event.value != 0);
  }
  if (!leaving || this->gone_)
    return;
  if (this->state) {
    this->down_at_ = millis();
  } else if (millis() - this->down_at_ >= 300) {
    this->gone_ = true;
    power_off();
  }
}

/// The power chip starts the AirCard again at once when the button is still down as the power goes. So the screen goes dark
/// first, as the sign to let go, and the power follows then.
void PowerKey::off_when_let_go() { leaving = true; }
#endif

}  // namespace esphome::aircard
#endif
