#pragma once
enum { CHARGER = 0x6a, GAUGE = 0x55 };
enum { STATUS = 0x00, CONTROL = 0x01, VOLTAGE = 0x02, CURRENT = 0x04, SPECIAL = 0x05, SAFETY = 0x06, MONITOR = 0x10 };  // the charger's registers
// CONTROL: takes at most 800 mA from the cable, and bit 3 ends the charge when the battery is full (AT&T leaves that off, 0x80, and
// so holds a full battery at full voltage). Bit 2 stops charging. MONITOR: bit 1, cable power is good.
enum { RUN = 0x88, STOP = 0x04, PLUGGED = 0x02 };
enum { UNKNOWN = -100000 };
struct keeper {
  int watch_only, blind, lost, over, hot, chilled, too_full, burning, empty, set_up, away;
  const char *why;
};
void keeper_round(struct keeper *k);
int degrees(int mv);
// What it needs from the AirCard; the test brings its own.
int chip_get(int chip, int reg, int size);
int chip_put(int chip, int reg, int value);
int sensor(void);
void charge_pin(int on);
void cable(int on);
void tell(const char *text);
void switch_off(const char *why);
