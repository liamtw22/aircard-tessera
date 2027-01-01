#ifdef USE_HOST
#include "aircard.h"
#ifdef USE_OUTPUT
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <string>
#include <sys/mount.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <thread>
#include <unistd.h>

// The LED hangs on a current sink of the power chip: register 0x051, bit 0 lights it and bits 4 to 2 are its strength.
// The modem's own processor writes that register too: on every 5 seconds, off half a second and a second later, whatever the
// settings of AT&T's software say. Nothing found turns that off, so this puts the wanted value back as soon as the
// modem has written. It learns when the modem writes and looks closely only around those moments.
//
// Only 0x051 is ever written here. A neighbour, 0x055, holds the power: switching it turned the AirCard off.
namespace esphome::aircard {

using Clock = std::chrono::steady_clock;
using std::chrono::milliseconds;
static const char *const LED = "0x051";
static constexpr int SINK = 0xA0, SINK_BITS = 0xE0, FULL = 7 << 2, LIT = 1;  // other strengths look the same
static constexpr milliseconds PERIOD{5000}, BLINK{500}, EARLY{60}, LATE{100};
static std::atomic<int> led_wanted{SINK};

static bool put(const std::string &file, const char *text) {
  const int fd = open(file.c_str(), O_WRONLY | O_TRUNC | O_CLOEXEC);
  if (fd < 0)
    return false;
  const ssize_t size = std::strlen(text);
  const bool good = write(fd, text, size) == size;
  close(fd);
  return good;
}

static int get(const std::string &file) {
  char text[24]{};
  const int fd = open(file.c_str(), O_RDONLY | O_CLOEXEC);
  if (fd < 0)
    return -1;
  const ssize_t size = read(fd, text, sizeof(text) - 1);
  close(fd);
  return size > 0 ? static_cast<int>(std::strtol(text, nullptr, 16)) : -1;
}

static void hold_led() {
  const char *moved = std::getenv("AIRCARD_LED");
  const std::string folder = moved != nullptr ? moved : "/sys/kernel/debug/pm8018-dbg";
  const std::string addr = folder + "/addr", data = folder + "/data";
  if (moved == nullptr && access(addr.c_str(), F_OK) != 0)
    mount("none", "/sys/kernel/debug", "debugfs", 0, nullptr);
  const int led = static_cast<int>(std::strtol(LED, nullptr, 16));
  setpriority(PRIO_PROCESS, static_cast<id_t>(syscall(SYS_gettid)), -10);  // ahead of the drawing, for its few moments
  int mine = -1, failed = 0;
  bool known = false;  // when the modem writes
  auto lit = Clock::now(), heard = lit;
  Clock::time_point out{};  // its last write that put the LED out
  while (true) {
    // The address is set and read back before every look and every write, so a value never lands in another register.
    const int value = put(addr, LED) && get(addr) == led ? get(data) : -1;
    if (value < 0 || (value & SINK_BITS) != SINK) {
      failed = std::min(failed + 1, 100);
      std::this_thread::sleep_for(milliseconds(failed < 20 ? 20 : 5000));
      continue;
    }
    failed = 0;
    const auto now = Clock::now();
    if (mine >= 0 && value != mine) {  // the modem's hand
      // It lights the LED once in a round and puts it out twice, half a second and a second later. The first tells where
      // in the round this is, and so does the third, half a second after the second: while the LED is on here the first
      // does not show, having the same value.
      if (value & LIT) {
        lit = now;
        known = true;
      } else {
        if (now - out >= BLINK - LATE && now - out <= BLINK + LATE) {
          lit = now - 2 * BLINK;
          known = true;
        }
        out = now;
      }
      heard = now;
    }
    const int want = led_wanted;
    if (value != want) {
      char text[8];
      std::snprintf(text, sizeof(text), "0x%02X", want);
      if (get(addr) == led)
        put(data, text);
    }
    mine = want;
    const auto quiet = now - heard;
    if (quiet > 3 * PERIOD)
      known = false;
    if (!known) {
      std::this_thread::sleep_for(milliseconds(quiet > 6 * PERIOD ? 50 : 10));
      continue;
    }
    const auto phase = std::chrono::duration_cast<milliseconds>(now - lit) % PERIOD;
    const auto near = [phase](milliseconds at) { return phase >= at - EARLY && phase <= at + LATE; };
    if (near(BLINK) || near(2 * BLINK) || near(PERIOD) || phase <= LATE) {
      std::this_thread::sleep_for(milliseconds(2));
      continue;
    }
    const auto next = (phase < BLINK ? BLINK : phase < 2 * BLINK ? 2 * BLINK : PERIOD) - EARLY - phase;
    std::this_thread::sleep_for(std::min<milliseconds>(next, milliseconds(100)));
  }
}

void Led::setup() { std::thread(hold_led).detach(); }

void Led::write_state(bool on) { led_wanted = on ? SINK | FULL | LIT : SINK; }

}  // namespace esphome::aircard
#endif
#endif
