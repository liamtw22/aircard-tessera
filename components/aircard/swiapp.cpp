#ifdef USE_HOST
#include "aircard.h"
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <map>
#include <mutex>
#include <poll.h>
#include <thread>
#include <unistd.h>

// What AT&T's swiapp, the charge controller, and the modem report. "dx battery" prints lines such as
// " [BatPercentInt] - 99" and " [BatStatus] - Charging". This runs on a thread of its own: at boot swiapp may not
// answer yet, and the screen must not wait for it. BatPercentInt is the gauge's percentage. BatPercent is the one for
// AT&T's screen, which still says 100 when the gauge is lower.
//
// Where our own keeper looks after the battery there is no swiapp, and "dx" stays silent. The keeper leaves lines such as
// "percent=55" in /tmp/battery every 5 seconds; they are turned into the same names here.
namespace esphome::aircard {

static constexpr const char *KEEPER = "pidof keeper >/dev/null 2>&1 && [ -s /tmp/battery ] && { cat /tmp/battery; cat /sys/devices/platform/msm_otg/chg_type 2>/dev/null; }";
static constexpr const char *GROUPS = "for g in battery board wwan; do timeout -t 5 dx $g </dev/null; done 2>/dev/null; "
                                      "echo \" [DeviceTemperature] - $(timeout -t 5 dx general.DeviceTemperature </dev/null 2>/dev/null)\"";
static std::mutex lock;
static std::map<std::string, std::string> values;  // under the lock; empty while swiapp does not answer
static std::string sim, reason;                    // under the lock
static std::atomic<int> radio{-1}, radio_wanted{-1};
static std::atomic<bool> again{false};

void read_again() { again = true; }

static void run(const char *command, void (*line_of)(const char *, void *), void *to) {
  FILE *f = popen(command, "r");
  if (f == nullptr)
    return;
  char line[200];
  while (std::fgets(line, sizeof(line), f) != nullptr) {
    line[std::strcspn(line, "\r\n")] = 0;
    line_of(line, to);
  }
  pclose(f);
}

/// One command to the modem and its whole answer, or "" when it does not answer within the time.
static std::string modem(const char *command, int seconds) {
  const char *set = std::getenv("AIRCARD_MODEM");
  const int fd = open(set != nullptr ? set : "/dev/smd11", O_RDWR | O_NONBLOCK | O_NOCTTY | O_CLOEXEC);
  if (fd < 0)
    return "";
  std::string answer;
  char part[128];
  while (read(fd, part, sizeof(part)) > 0) {
  }
  const std::string text = std::string(command) + "\r";
  bool done = write(fd, text.data(), text.size()) != static_cast<ssize_t>(text.size());
  const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(seconds);
  while (!done && std::chrono::steady_clock::now() < end) {
    pollfd ready{fd, POLLIN, 0};
    poll(&ready, 1, 200);
    const ssize_t size = read(fd, part, sizeof(part));
    if (size > 0)
      answer.append(part, size);
    else
      std::this_thread::sleep_for(std::chrono::milliseconds(50));
    done = answer.find("\nOK") != std::string::npos || answer.find("ERROR") != std::string::npos;
  }
  close(fd);
  return done ? answer : "";
}

static void ask_modem() {
  const std::string on = modem("AT+CFUN?", 3), card = modem("AT+CPIN?", 3);
  const size_t at = on.find("+CFUN: ");
  radio = at == std::string::npos ? -1 : on[at + 7] == '1';
  std::lock_guard<std::mutex> hold(lock);
  sim = card.find("READY") != std::string::npos          ? "Ready"
        : card.find("not inserted") != std::string::npos ? "No card"
        : card.find("SIM PIN") != std::string::npos      ? "Needs its PIN"
        : card.find("SIM PUK") != std::string::npos      ? "Blocked"
        : card.find("PH-NET") != std::string::npos       ? "Locked to AT&T"
        : card.empty()                                   ? ""
                                                         : "Problem";
}

static void read_reason() {
  std::string found;
  run("dmesg 2>/dev/null", [](const char *line, void *to) {
    if (const char *at = std::strstr(line, "PMIC Restart Reason: "))
      *static_cast<std::string *>(to) = at + 21;
  }, &found);
  static const char *const WORDS[][2] = {{"KPD", "Power button"}, {"CBL", "Charger plugged in"}, {"CHG", "USB plugged in"},
                                         {"SMPL", "Power was cut"}, {"RTC", "Clock"}, {"Hard Reset", "Restart"}};
  for (const auto &word : WORDS) {
    if (found.find(word[0]) != std::string::npos)
      found = word[1];
  }
  std::lock_guard<std::mutex> hold(lock);
  reason = found;
}

/// What the keeper says, under the names of "dx battery". False without a keeper.
static bool ask_keeper(std::map<std::string, std::string> &now) {
  std::map<std::string, std::string> said;
  run(KEEPER, [](const char *line, void *to) {
    const char *is = std::strchr(line, '=');
    (*static_cast<std::map<std::string, std::string> *>(to))[is != nullptr ? std::string(line, is) : "cable"] = is != nullptr ? is + 1 : line;
  }, &said);
  if (said.count("percent") == 0)
    return false;
  const std::string why = said["why"];
  const bool heat = why == "too warm" || why == "too cold", power = said["power"] == "1";
  now = {{"BatPercentInt", said["percent"]}, {"BatVoltage", said["mv"]}, {"BatAvgCurr", said["ma"]}, {"BatTemp", said["temperature"]},
         {"BatStatus", said["state"] == "charging" || said["state"] == "careful" ? "Charging" : "Not charging"},
         {"BatFault", said["state"] == "fault" ? "Fault" : "NoErrors"}, {"BatState", why.empty() || heat ? "Normal" : why},
         {"BatTempState", heat ? why : "Normal"}, {"BatChgSrc", power ? "USB" : "None"},
         {"UsbChgType", said["cable"].find("DCP") != std::string::npos ? "Wall" : said["cable"].find("SDP") != std::string::npos ? "Port" : ""}};
  return true;
}

static void read_all() {
  read_reason();
  for (int round = 0;; round++) {
    std::map<std::string, std::string> now;
    if (!ask_keeper(now)) run(GROUPS, [](const char *line, void *to) {
      const char *name = std::strstr(line, " ["), *end = std::strstr(line, "] - ");
      if (name != nullptr && end != nullptr && end[4] != 0 && std::strncmp(end + 4, "Error", 5) != 0)
        (*static_cast<std::map<std::string, std::string> *>(to))[std::string(name + 2, end)] = end + 4;
    }, &now);
    const auto percent = now.find("BatPercentInt");
    const int level = percent == now.end() ? -1 : std::atoi(percent->second.c_str());
    const bool good = percent != now.end() && level >= 0 && level <= 100;
    if (!good)
      now.clear();
    {
      std::lock_guard<std::mutex> hold(lock);
      values.swap(now);
    }
    if (round % 10 == 0 || radio < 0)
      ask_modem();
    for (int n = good ? 30 : 5; n > 0 && !again.exchange(false); n--) {
      const int wanted = radio_wanted.exchange(-1);
      if (wanted >= 0) {
        if (radio != wanted)
          modem(wanted ? "AT+CFUN=1" : "AT+CFUN=4", 10);
        ask_modem();
      }
      std::this_thread::sleep_for(std::chrono::seconds(1));
    }
  }
}

static void start() {
  static bool started = false;
  if (!started) {
    started = true;
    std::thread(read_all).detach();
  }
}

std::string reading(const char *name) {
  start();
  std::lock_guard<std::mutex> hold(lock);
  const auto found = values.find(name);
  return found == values.end() ? "" : found->second;
}

float number(const char *name) {
  const std::string text = reading(name);
  char *end = nullptr;
  const float value = std::strtof(text.c_str(), &end);
  return end == text.c_str() ? NAN : value;
}

float battery_level() { return number("BatPercentInt"); }

int battery_charging() {
  const std::string status = reading("BatStatus");
  return status.empty() ? -1 : status.rfind("Charging", 0) == 0;
}

int battery_problem() {
  const std::string fault = reading("BatFault"), state = reading("BatState"), heat = reading("BatTempState");
  return fault.empty() ? -1 : fault != "NoErrors" || state != "Normal" || heat != "Normal";
}

std::string power_source() {
  const std::string from = reading("BatChgSrc"), kind = reading("UsbChgType");
  if (from != "USB")
    return from == "None" ? "Battery" : from;
  return kind == "Port" ? "Computer" : kind == "Wall" ? "Charger" : "USB";
}

std::string battery_line() {
  const float level = battery_level();
  if (std::isnan(level))
    return "Not known";
  const std::string from = power_source();
  return std::to_string(static_cast<int>(level)) + "%" +
         (battery_charging() == 1 ? ", charging" : from.empty() || from == "Battery" ? "" : ", plugged in");
}

std::string sim_card() {
  start();
  std::lock_guard<std::mutex> hold(lock);
  return sim;
}

std::string restart_reason() {
  start();
  std::lock_guard<std::mutex> hold(lock);
  return reason;
}

int mobile_radio() {
  start();
  return radio;
}

void mobile_radio(bool on) {
  start();
  radio_wanted = on;
}

float free_memory() {
  float total = 0;
  if (FILE *f = std::fopen("/proc/meminfo", "r")) {
    char name[32];
    long size;
    while (std::fscanf(f, "%31s %ld%*[^\n]", name, &size) == 2) {
      if (std::strcmp(name, "MemFree:") == 0 || std::strcmp(name, "Buffers:") == 0 || std::strcmp(name, "Cached:") == 0)
        total += size;
    }
    std::fclose(f);
  }
  return total > 0 ? total / 1024.0f : NAN;
}

void start_again() {
  for (int i = 3; i < 1024; i++)  // the sockets and the input of this run
    close(i);
  char name[] = "tessera";
  char *const words[] = {name, nullptr};
  execv("/proc/self/exe", words);
  std::_Exit(0);  // boot.sh starts it then
}

void power_off() {
  const char *set = std::getenv("AIRCARD_POWEROFF");
  if (std::system(set != nullptr ? set : "/sbin/poweroff") != 0) {
  }
}

bool can_repair() {
  if (std::getenv("AIRCARD_REPAIR") != nullptr)
    return true;
  char line[1024] = "";
  if (FILE *f = std::fopen("/proc/cmdline", "r")) {
    if (std::fgets(line, sizeof(line), f) == nullptr)
      line[0] = 0;
    std::fclose(f);
  }
  return std::strstr(line, "aircard=installed") != nullptr && access("/sbin/restart", X_OK) == 0;
}

void repair_mode() {
  if (!can_repair())
    return;
  const char *set = std::getenv("AIRCARD_REPAIR");
  if (std::system(set != nullptr ? set : "/sbin/restart repair") != 0) {
  }
}

}  // namespace esphome::aircard
#endif
