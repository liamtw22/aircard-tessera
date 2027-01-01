#ifdef USE_HOST
#include "aircard.h"
#if defined(USE_OUTPUT) && defined(USE_BINARY_SENSOR)
#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <string>
#include <unistd.h>
#include "esphome/core/hal.h"
#include "esphome/core/log.h"

// Deep sleep on the AirCard's own Linux (ac770s-sleep.c): dark and on the battery, the whole system stops between two moments in
// which there is something to do. It takes about 10 mA then instead of 32. The Wi-Fi chip stays in the network and wakes the
// system for everything sent to this AirCard, so Home Assistant notices nothing but an answer that comes a moment later. The
// button and the time wake it as well. Touch does not: a pocket touches all day.
namespace esphome::aircard {

static const char *const TAG = "aircard.sleep";

static const char *path(const char *variable, const char *otherwise) {
  const char *set = std::getenv(variable);
  return set != nullptr && *set != 0 ? set : otherwise;
}
static const char *const MEM = "/sys/power/state";
static std::string driver(const char *name) { return std::string(path("AIRCARD_SLEEP", "/sys/module/ac770s_sleep/parameters")) + "/" + name; }

static std::string text_of(const std::string &file) {
  char text[2048];
  const int fd = open(file.c_str(), O_RDONLY | O_CLOEXEC);
  if (fd < 0)
    return "";
  const ssize_t size = read(fd, text, sizeof(text));
  close(fd);
  return size > 0 ? std::string(text, static_cast<size_t>(size)) : "";
}

static bool put(const std::string &file, const std::string &text) {
  const int fd = open(file.c_str(), O_WRONLY | O_TRUNC | O_CLOEXEC);
  if (fd < 0)
    return false;
  const bool good = write(fd, text.data(), text.size()) == static_cast<ssize_t>(text.size());
  const int why = errno;
  close(fd);
  errno = why;
  return good;
}

/// How many pieces came in and went out over TCP since the start: Home Assistant's connection, and nobody else's noise.
static unsigned long traffic() {
  const std::string all = text_of(path("AIRCARD_SNMP", "/proc/net/snmp"));
  size_t at = all.find("Tcp: ");
  at = at == std::string::npos ? at : all.find("Tcp: ", at + 5);  // the first line has the names
  unsigned long in = 0, out = 0;
  if (at == std::string::npos || std::sscanf(all.c_str() + at, "Tcp: %*s %*s %*s %*s %*s %*s %*s %*s %*s %lu %lu", &in, &out) != 2)
    return 0;
  return in + out;
}

static long seconds(clockid_t clock) {
  timespec now{};
  clock_gettime(clock, &now);
  return now.tv_sec;
}

bool can_sleep() {
  static const bool can = text_of(path("AIRCARD_STATE", MEM)).find("mem") != std::string::npos && access(driver("longest").c_str(), W_OK) == 0;
  return can;
}

/// keeper switches the USB part off 15 seconds after the cable is gone, and on again when it is back.
static bool on_battery() { return access(path("AIRCARD_USB", "/sys/bus/platform/drivers/msm_hsusb/12500000.usb"), F_OK) != 0; }
static bool wanted = false;
void wants_sleep(bool on) { wanted = on; }
bool dark_rest() { return wanted && can_sleep() && on_battery(); }

static uint32_t fresh_at = 0;
bool readings_due() {
  if (fresh_at == 0 || static_cast<int32_t>(millis() - fresh_at) < 0)
    return false;
  fresh_at = 0;
  return true;
}

/// Called about ten times a second while the screen is off. `free`: nothing needs the processor as far as Tessera knows.
void sleep_if_quiet(bool free) {
  static uint32_t until = 0, tries = 0, alone = 0, looked = 0;
  static unsigned long heard = 0, woken[3]{};
  static long nap = 60;
  static bool joined = true, quiet = false;
  uint32_t now = millis();
  const auto stay = [&](uint32_t ms) { if (static_cast<int32_t>(now + ms - until) > 0) until = now + ms; };
  if (now - looked < 90)
    return;
  looked = now;
  // Not in the first minute and a half: a new version, or a new system, has to show first that it works.
  static const uint32_t ready = std::atoi(path("AIRCARD_AWAKE", "90000"));
  if (!free || !resting() || now < ready || !can_sleep() || !on_battery()) {
    stay(3000);
    quiet = false;
    return;
  }
  const unsigned long counted = traffic();
  if (counted != heard) {  // the answer to an answer takes up to 40 ms, and news seldom comes alone
    heard = counted;
    stay(300);
  }
  // Without a network the Wi-Fi chip cannot wake anybody. Time to look for one, then a nap, and a longer one each time.
  const bool here = text_of(path("AIRCARD_LINK", "/sys/class/net/eth0/operstate")).compare(0, 2, "up") == 0;
  if (here != joined) {
    joined = here;
    alone = 0;
    nap = 60;
    until = now + (here ? 3000 : 20000);
  }
  if (static_cast<int32_t>(until - now) > 0)
    return;
  if (!quiet) {
    quiet = true;
    ESP_LOGI(TAG, "The screen is off: deep sleep between two messages from now on");
  }

  put(driver("longest"), std::to_string(nap));
  // The button's pin, and the Wi-Fi chip's, which it holds down all the time without a network.
  put(driver("pins"), std::to_string(joined ? 1u << 7 | 1u << 19 : 1u << 7));
  const bool slept = put(path("AIRCARD_STATE", MEM), "mem");
  const int why = errno;
  until = now = millis();
  unsigned long pins = 0;
  if (slept) {
    const std::string result = text_of(driver("result"));
    const size_t at = result.find("pins ");
    pins = at == std::string::npos ? 0 : std::strtoul(result.c_str() + at + 5, nullptr, 16);
    tries = 0;
  }
  if (!slept) {
    tries++;
    if (tries == 1 || tries % 50 == 0)
      ESP_LOGW(TAG, "No deep sleep, try %u: %s", static_cast<unsigned>(tries), std::strerror(why));
    stay(std::min<uint32_t>(tries * 2000, 300000));
  } else if (pins & 1u << 7) {  // the button: what it says comes through the kernel in a moment
    woken[0]++;
    stay(3000);
  } else if (pins & 1u << 19) {
    woken[1]++;
    stay(300);
  } else {
    // Home Assistant says something every 20 seconds. After a minute without a word the network may be gone without a word, too.
    woken[2]++;
    if (!joined)
      nap = ++alone > 3 ? 300 : 60;
    stay(joined ? 5000 : 15000);
  }
  const long all = seconds(CLOCK_BOOTTIME), awake = seconds(CLOCK_MONOTONIC);
  // Every other timer of the program stands still in the sleep, so that Home Assistant would hear of the battery once an hour.
  static long told = all;
  if (all - told >= 300) {
    told = all;
    read_again();
    fresh_at = (now + 2000) | 1;
    stay(3500);
  }
  char text[160];
  const int size = std::snprintf(text, sizeof(text), "up=%ld\nasleep=%ld\nbutton=%lu\nnetwork=%lu\ntime=%lu\nfailed=%u\n", all, all - awake, woken[0],
                                 woken[1], woken[2], static_cast<unsigned>(tries));
  const int fd = open(path("AIRCARD_SLEPT", "/tmp/sleep"), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
  if (fd >= 0) {
    if (write(fd, text, static_cast<size_t>(size)) < 0) {
    }
    close(fd);
  }
}

}  // namespace esphome::aircard
#endif
#endif
