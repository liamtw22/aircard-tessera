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
#include <sched.h>
#include <string>
#include <sys/mount.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <thread>
#include <unistd.h>

// The LED hangs on a current sink of the power chip: register 0x051, bit 0 lights it and bits 4 to 2 are its strength.
// The modem's own processor writes that register too: on every 5 seconds, off half a second and a second later, whatever the
// settings of AT&T's software say. Undoing that after it happened left a flash of 0.5 to 2.5 ms in every round, which could be
// seen. So around the moments where the modem would change the light, the wanted value is written without a pause: no flash
// lasts longer than one write takes, about 0.02 ms and at most 0.2. Its other writes change no light and tell the rhythm.
//
// Only 0x051 is ever written here. A neighbour, 0x055, holds the power: switching it turned the AirCard off.
namespace esphome::aircard {

using Clock = std::chrono::steady_clock;
using std::chrono::milliseconds;
static const char *const LED = "0x051";
static constexpr int REGISTER = 0x051, SINK = 0xA0, SINK_BITS = 0xE0, LIT = 1;
static constexpr int OFF = SINK, ON = SINK | 6 << 2 | LIT;  // the modem uses 7: another strength, which looks the same, shows its writes
static constexpr milliseconds PERIOD{5000}, BEFORE{6}, AFTER{8}, EARLY{15}, LATE{25}, LOOK{50};
struct Moment { milliseconds at; bool lit; };
static constexpr Moment MODEM[] = {{milliseconds{500}, false}, {milliseconds{1000}, false}, {PERIOD, true}};  // after it lit the LED
static std::atomic<int> led_wanted{OFF};

/// The power chip's debug files. The address is read back before a value is written, so none lands in another register.
class Register {
 public:
  Register() {
    const char *moved = std::getenv("AIRCARD_LED");
    const std::string folder = moved != nullptr ? moved : "/sys/kernel/debug/pm8018-dbg";
    this->addr_ = folder + "/addr";
    this->data_ = folder + "/data";
    if (moved == nullptr && access(this->addr_.c_str(), F_OK) != 0)
      mount("none", "/sys/kernel/debug", "debugfs", 0, nullptr);
  }
  bool ours() {
    if (get(this->addr_) == REGISTER)
      return true;
    const int fd = open(this->addr_.c_str(), O_WRONLY | O_TRUNC | O_CLOEXEC);
    if (fd < 0)
      return false;
    const bool good = ::write(fd, LED, std::strlen(LED)) > 0;
    close(fd);
    return good && get(this->addr_) == REGISTER;
  }
  /// -1 when it cannot be read or is not the LED's current sink.
  int look() {
    const int value = get(this->data_);
    return value >= 0 && (value & SINK_BITS) == SINK ? value : -1;
  }
  /// Call ours() before the first of a row.
  void put(int value) {
    if (this->out_ < 0)
      this->out_ = open(this->data_.c_str(), O_WRONLY | O_CLOEXEC);
    char text[8];
    const int size = std::snprintf(text, sizeof(text), "0x%02X\n", value);
    // The chip's file takes no position, a plain one in the tests needs it.
    if (pwrite(this->out_, text, size, 0) < 0 && ::write(this->out_, text, size) < 0) {
      close(this->out_);
      this->out_ = -1;
    }
  }

 private:
  static int get(const std::string &file) {
    char text[24]{};
    const int fd = open(file.c_str(), O_RDONLY | O_CLOEXEC);
    if (fd < 0)
      return -1;
    const ssize_t size = read(fd, text, sizeof(text) - 1);
    close(fd);
    return size > 0 ? static_cast<int>(std::strtol(text, nullptr, 16)) : -1;
  }
  std::string addr_, data_;
  int out_{-1};
};

/// Puts the wanted value there if it is not. Gives the value that somebody else had written since the last time, or 0.
static int settle(Register &chip, int &mine) {
  const int value = chip.look(), want = led_wanted;
  if (value < 0)
    return 0;
  const int other = mine >= 0 && value != mine ? value : 0;
  if (value != want && chip.ours())
    chip.put(want);
  mine = want;
  return other;
}

/// One round of the modem, from one lighting to the next. False when its rhythm was lost.
static bool follow(Register &chip, Clock::time_point &lit, int &mine, int &silent) {
  Clock::time_point heard{};
  for (const Moment &moment : MODEM) {
    const auto at = lit + moment.at;
    while (Clock::now() < at - EARLY) {
      if (settle(chip, mine))
        return false;
      std::this_thread::sleep_for(std::min<Clock::duration>(std::max<Clock::duration>(at - EARLY - Clock::now(), milliseconds(0)), LOOK));
    }
    if (settle(chip, mine))
      return false;
    if (moment.lit != static_cast<bool>(mine & LIT)) {  // would show
      std::this_thread::sleep_until(at - BEFORE);
      if (!chip.ours())
        return false;
      while (Clock::now() < at + AFTER)
        chip.put(mine = led_wanted);
      continue;
    }
    while (Clock::now() < at + LATE) {
      if (settle(chip, mine)) {
        if (heard == Clock::time_point{})
          heard = Clock::now() - moment.at;
        break;
      }
      std::this_thread::sleep_for(std::chrono::microseconds(500));
    }
  }
  silent = heard == Clock::time_point{} ? silent + 1 : 0;
  lit = (silent ? lit : heard) + PERIOD;
  return silent < 3;
}

/// On our own Linux the modem is stopped and the kernel has the LED (ac770s-led.c). False on AT&T's.
static bool kernel_led(int value) {
  const int fd = std::getenv("AIRCARD_LED") == nullptr ? open("/sys/class/leds/aircard/brightness", O_WRONLY | O_CLOEXEC) : -1;
  if (fd < 0)
    return false;
  const bool good = ::write(fd, value & LIT ? "1" : "0", 1) == 1;
  close(fd);
  return good;
}

static void hold_led() {
  if (kernel_led(led_wanted))
    return;
  Register chip;
  // Ahead of everything else, for its few moments: a flash must not wait for a picture to be drawn.
  sched_param first{};
  first.sched_priority = 2;
  if (syscall(SYS_sched_setscheduler, 0, SCHED_FIFO, &first) != 0)
    setpriority(PRIO_PROCESS, static_cast<id_t>(syscall(SYS_gettid)), -10);
  int mine = -1;  // what stands there as far as this knows
  auto searching = Clock::now();
  Clock::time_point out{};
  while (true) {
    if (!chip.ours() || chip.look() < 0) {
      std::this_thread::sleep_for(milliseconds(mine < 0 ? 20 : 1000));
      continue;
    }
    const int value = settle(chip, mine);
    const auto now = Clock::now();
    if (value != 0) {
      // It lights the LED once and puts it out twice: the first tells the rhythm, and so does a second "off" half a second after one.
      Clock::time_point lit{};
      if (value & LIT)
        lit = now;
      else if (now - out > milliseconds(450) && now - out < milliseconds(550))
        lit = now - milliseconds(1000);
      else
        out = now;
      if (lit != Clock::time_point{}) {
        int silent = 0;
        while (follow(chip, lit, mine, silent)) {
        }
        searching = Clock::now();
        out = {};
        continue;
      }
    }
    // A modem that writes nothing at all, for three rounds, is looked at less often.
    std::this_thread::sleep_for(now - searching > 3 * PERIOD ? LOOK : milliseconds(2));
  }
}

void Led::setup() { std::thread(hold_led).detach(); }

void Led::write_state(bool on) {
  led_wanted = on ? ON : OFF;
  kernel_led(led_wanted);
}

}  // namespace esphome::aircard
#endif
#endif
