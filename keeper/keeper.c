// keeper: looks after the AirCard's battery, in place of AT&T's swiapp.
//
// The charger is a Fairchild FAN5405 at 0x6a, the gauge a TI BQ27425 at 0x55, both on /dev/i2c-0. The charger only follows
// these settings while somebody restarts its 32 second timer. Without that it goes back to its own careful ones (3.54 V),
// so a keeper that has stopped cannot overcharge the battery. The values are those AT&T's
// software was seen to write, but for one bit (RUN in keeper.h).
//
// Every 5 seconds: read both, decide, put right what is not as wanted, restart the timer, tell others in /tmp/battery.
//   keeper            does the work
//   keeper watch      only looks and tells, writes nothing to the charger
//   keeper show       prints the charger's registers once
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#include "keeper.h"

// The thermistor's voltage, of 1800 mV, in tenths of a degree: every fifth line of AT&T's table, straight lines in between.
int degrees(int mv) {
  static const int T[][2] = {{-300, 1642}, {-200, 1544}, {-100, 1414}, {0, 1260}, {50, 1179}, {100, 1097}, {150, 1016}, {200, 939},
    {250, 866}, {300, 798}, {350, 736}, {400, 681}, {450, 631}, {500, 587}, {550, 548}, {600, 514}, {650, 485}};
  enum { N = sizeof T / sizeof *T };
  if (mv > 1720 || mv < 150) return UNKNOWN;  // not connected, or a short
  if (mv >= T[0][1]) return T[0][0];
  for (int i = 1; i < N; i++) if (mv >= T[i][1]) return T[i - 1][0] + (T[i - 1][1] - mv) * (T[i][0] - T[i - 1][0]) / (T[i - 1][1] - T[i][1]);
  return T[N - 1][0];
}

#ifndef KEEPER_TEST
static int bus = -1;
struct message { uint16_t address, flags, size; uint8_t *bytes; };
static int transfer(struct message *m, uint32_t n) {
  struct { struct message *m; uint32_t n; } all = {m, n};
  if (bus < 0) bus = open("/dev/i2c-0", O_RDWR | O_CLOEXEC);
  return bus >= 0 && ioctl(bus, 0x0707 /* I2C_RDWR */, &all) == (int) n;  // in one go: nobody else's message fits between
}
int chip_get(int chip, int reg, int size) {
  uint8_t r = (uint8_t) reg, v[2] = {0, 0};
  struct message m[2] = {{(uint16_t) chip, 0, 1, &r}, {(uint16_t) chip, 1, (uint16_t) size, v}};
  return transfer(m, 2) ? v[0] | v[1] << 8 : -1;
}
int chip_put(int chip, int reg, int value) {
  uint8_t b[2] = {(uint8_t) reg, (uint8_t) value};
  struct message m = {(uint16_t) chip, 0, 2, b};
  return transfer(&m, 1);
}
static int file_get(const char *name, char *text, int size) {
  const int f = open(name, O_RDONLY | O_CLOEXEC);
  if (f < 0) return 0;
  const ssize_t n = read(f, text, (size_t) size - 1); close(f);
  text[n > 0 ? n : 0] = 0; return n > 0;
}
int sensor(void) {  // the battery's thermistor, in tenths of a degree
  char t[64], name[64]; int v;
  if (file_get("/sys/devices/platform/msm_ssbi.0/pm8018-core/pm8xxx-adc/mpp_05", t, sizeof t)) return sscanf(t, "Result:%d", &v) == 1 ? v : UNKNOWN;
  // Our own kernel gives the voltage.
  static int place = -1;
  for (int i = 0; place < 0 && i < 32; i++) {
    snprintf(name, sizeof name, "/sys/bus/iio/devices/iio:device0/in_voltage%d_label", i);
    if (file_get(name, t, sizeof t) && !strncmp(t, "battery", 7)) place = i;
  }
  snprintf(name, sizeof name, "/sys/bus/iio/devices/iio:device0/in_voltage%d_input", place);
  return place >= 0 && file_get(name, t, sizeof t) && sscanf(t, "%d", &v) == 1 ? degrees(v) : UNKNOWN;
}
static void file_put(const char *name, const char *text) {
  const int f = open(name, O_WRONLY | O_CLOEXEC);
  if (f < 0) return;
  if (write(f, text, strlen(text)) < 0) {}
  close(f);
}
void charge_pin(int on) {
  char folder[48] = "/sys/class/gpio", t[64], name[64];
  // Our own kernel has the pins of each chip in a folder of its own.
  for (int i = 0; i < 8; i++) {
    snprintf(name, sizeof name, "/sys/class/gpio/chip%d/label", i);
    if (file_get(name, t, sizeof t) && !strncmp(t, "800000.pinctrl", 14)) { snprintf(folder, sizeof folder, "/sys/class/gpio/chip%d", i); break; }
  }
  snprintf(name, sizeof name, "%s/gpio4/direction", folder);  // "high" and "low" make it an output and set it at once
  if (access(name, F_OK) != 0) { char door[64]; snprintf(door, sizeof door, "%s/export", folder); file_put(door, "4"); }
  file_put(name, on ? "high" : "low");
}
void cable(int on) {  // our own kernel only: the USB part takes 11 mA, also with nothing plugged in
  static const char UDC[] = "/sys/kernel/config/usb_gadget/a/UDC", PART[] = "12500000.usb";
  char t[64];
  if (access(UDC, F_OK) != 0 || (file_get(UDC, t, sizeof t) && t[0] > ' ') == on) return;
  if (on) { file_put("/sys/bus/platform/drivers/msm_hsusb/bind", PART); file_put(UDC, "ci_hdrc.0\n"); }
  else { file_put(UDC, "\n"); file_put("/sys/bus/platform/drivers/msm_hsusb/unbind", PART); }
}
void tell(const char *text) {
  const int f = open("/tmp/battery.new", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
  if (f < 0) return;
  const ssize_t n = (ssize_t) strlen(text); const int good = write(f, text, (size_t) n) == n; close(f);
  if (good) rename("/tmp/battery.new", "/tmp/battery");
}
void switch_off(const char *why) { fprintf(stderr, "switching off: %s\n", why); sync(); if (system("/sbin/poweroff") != 0) {} }
#endif

static const int WANTED[][2] = {{SAFETY, 0x70}, {VOLTAGE, 0x8a}, {SPECIAL, 0x00}, {CURRENT, 0x38}};  // at most 1450 mA and 4.20 V; 4.18 V; 850 mA

void keeper_round(struct keeper *k) {
  const int percent = chip_get(GAUGE, 0x1c, 2), mv = chip_get(GAUGE, 0x04, 2), raw = chip_get(GAUGE, 0x10, 2), inside = chip_get(GAUGE, 0x1e, 2);
  const int ma = raw < 0 ? UNKNOWN : (int16_t) raw, skin = sensor();
  const int status = chip_get(CHARGER, STATUS, 1), monitor = chip_get(CHARGER, MONITOR, 1);
  const int gauge_good = mv >= 2000 && mv <= 5000 && percent >= 0 && percent <= 100;
  // Two thermometers: the warmer one counts for "too warm", the colder one for "too cold".
  const int chip_degrees = inside > 2000 && inside < 4000 ? inside - 2731 : UNKNOWN;
  const int skin_good = skin != UNKNOWN && skin > -400 && skin < 1200;
  int warm = UNKNOWN, cold = UNKNOWN;
  if (skin_good) { warm = skin + 26; cold = skin; }
  if (chip_degrees != UNKNOWN) { if (warm == UNKNOWN || chip_degrees > warm) warm = chip_degrees; if (cold == UNKNOWN || chip_degrees < cold) cold = chip_degrees; }
  const int power = monitor >= 0 && (monitor & PLUGGED);

  // One odd reading changes nothing; three in a row (15 seconds) do. Too warm or cold acts at once.
  k->blind = skin_good ? 0 : k->blind + 1;
  k->lost = gauge_good ? 0 : k->lost + 1;
  k->over = mv > 4250 && mv <= 5000 ? k->over + 1 : 0;
  const char *why = k->why;
  if (warm != UNKNOWN && warm >= (k->hot ? 430 : 450)) { k->hot = 1; } else if (warm != UNKNOWN) k->hot = 0;
  if (cold != UNKNOWN && cold <= (k->chilled ? 30 : 10)) { k->chilled = 1; } else if (cold != UNKNOWN) k->chilled = 0;
  if (k->over >= 3) k->too_full = 1; else if (gauge_good && mv < 4150) k->too_full = 0;
  why = k->hot ? "too warm" : k->chilled ? "too cold" : k->too_full ? "voltage too high" : k->blind >= 3 ? "no temperature" : "";
  const int allowed = !*why; k->why = why;
  const int alone = allowed && k->lost >= 3;  // no gauge: the chip charges on its own careful settings, so an empty battery can recover

  if (!k->watch_only && status >= 0 && !alone) {
    charge_pin(allowed);
    if (allowed) {
      // After the cable goes in, and after 32 s without us, the chip is back at its own settings. The ceiling has to come first.
      // Reading CURRENT gives bit 7 as 1, whatever was written.
      int differs = 0;
      for (unsigned i = 0; i < sizeof WANTED / sizeof *WANTED; i++) {
        const int is = chip_get(CHARGER, WANTED[i][0], 1); const int mask = WANTED[i][0] == CURRENT ? 0x7f : WANTED[i][0] == SPECIAL ? 0x20 : 0xff;
        if (is >= 0 && (is & mask) != (WANTED[i][1] & mask)) differs = 1;
      }
      if (differs) { for (unsigned i = 0; i < sizeof WANTED / sizeof *WANTED; i++) chip_put(CHARGER, WANTED[i][0], WANTED[i][1]); k->set_up++; }
    }
    const int want = allowed ? RUN : RUN | STOP, is = chip_get(CHARGER, CONTROL, 1);
    if (is >= 0 && is != want) chip_put(CHARGER, CONTROL, want);
    chip_put(CHARGER, STATUS, 0xc0);  // restarts the 32 second timer
  }

  // No cable for three rounds in a row: USB is of no use. With cable power it is there again within one round.
  k->away = power || monitor < 0 ? 0 : k->away + 1;
  if (!k->watch_only && (power || k->away >= 3)) cable(power);

  // Last resorts, each after three or six rounds in a row.
  k->burning = warm != UNKNOWN && warm >= 600 ? k->burning + 1 : 0;
  k->empty = !power && mv >= 2000 && mv < 3400 ? k->empty + 1 : 0;
  const int state = status < 0 ? -1 : status >> 4 & 3;
  const char *const doing = !power ? "battery" : !allowed ? "paused" : alone ? "careful" : state == 1 ? "charging" : state == 2 ? "full" : state == 3 ? "fault" : "ready";
  char text[320]; int n = 0;
  if (gauge_good) n += snprintf(text + n, sizeof text - n, "percent=%d\nmv=%d\nma=%d\n", percent, mv, ma == UNKNOWN ? 0 : ma);
  if (warm != UNKNOWN) n += snprintf(text + n, sizeof text - n, "temperature=%d.%d\n", warm / 10, abs(warm % 10));
  snprintf(text + n, sizeof text - n, "power=%d\nstate=%s\nwhy=%s\nfault=%d\nsetups=%d\n", power ? 1 : 0, doing, why, status < 0 ? -1 : status & 7, k->set_up);
  tell(text);
  if (!k->watch_only && k->burning == 3) switch_off("the battery is at 60 degrees");
  if (!k->watch_only && k->empty == 6) switch_off("the battery is empty");
}

#ifndef KEEPER_TEST
static volatile sig_atomic_t stop;
static void ask_stop(int s) { (void) s; stop = 1; }
int main(int c, char **v) {
  if (c > 1 && !strcmp(v[1], "show")) {
    const int all[] = {STATUS, CONTROL, VOLTAGE, 0x03, CURRENT, SPECIAL, SAFETY, MONITOR};
    for (unsigned i = 0; i < sizeof all / sizeof *all; i++) printf("%02x=%02x ", all[i], chip_get(CHARGER, all[i], 1) & 0xff);
    printf("now %d mA\n", (int16_t) chip_get(GAUGE, 0x10, 2)); return 0;
  }
  struct keeper k = {.why = "", .watch_only = c > 1 && !strcmp(v[1], "watch")};
  signal(SIGTERM, ask_stop); signal(SIGINT, ask_stop); signal(SIGHUP, SIG_IGN);
  if (nice(-15) < 0) {}
  // In deep sleep this clock goes on, so that the battery is looked at as soon as the AirCard wakes up. AT&T's kernel may not know it.
  const struct timespec none = {0, 0}; struct timespec next;
  const clockid_t clock = clock_nanosleep(CLOCK_BOOTTIME, 0, &none, 0) == 0 && clock_gettime(CLOCK_BOOTTIME, &next) == 0 ? CLOCK_BOOTTIME : CLOCK_MONOTONIC;
  clock_gettime(clock, &next);
  while (!stop) {
    keeper_round(&k);
    next.tv_sec += 5;
    struct timespec now; clock_gettime(clock, &now);
    if (now.tv_sec > next.tv_sec) next = now;  // it stood still for a while: no catching up
    while (!stop && clock_nanosleep(clock, TIMER_ABSTIME, &next, 0) != 0) {}
  }
  return 0;  // the charger goes back to its own settings by itself within 32 seconds
}
#endif
