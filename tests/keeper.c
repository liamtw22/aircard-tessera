// Runs keeper's decisions against a made-up charger that behaves like the FAN5405: own settings after power-up, after the cable goes in
// and after 32 seconds without a word. Any write that could harm a battery ends the test.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../keeper/keeper.h"
static int reg[0x11], quiet, plugged = 1, gauge = 1, mv = 3900, percent = 60, ma = 600, inside = 250, skin = 230, writes, off, pin = -1, full, usb = 1;
static char said[400]; static const char *off_why = ""; static struct keeper k; static int bad, good;
static void own_settings(void) { reg[1] = 0x30; reg[2] = 0x0a; reg[4] = 0x89; reg[5] = 0x24; reg[6] = 0x40; }
int chip_get(int chip, int r, int size) {
  if (chip == GAUGE) { if (!gauge || size != 2) return -1; return r == 0x1c ? percent : r == 4 ? mv : r == 0x10 ? ma & 0xffff : r == 0x1e ? inside + 2731 : -1; }
  if (r == 0) return 0xc0 | (plugged && !(reg[1] & 4) ? full ? 0x20 : 0x10 : 0);
  if (r == 0x10) return plugged ? 0xc7 : 0xc0;
  return r == 4 ? reg[4] | 0x80 : reg[r];
}
static void wrong(const char *what, int r, int v) { printf("WRONG: %s (register %02x = %02x)\n", what, r, v); exit(1); }
int chip_put(int chip, int r, int v) {
  if (chip != CHARGER) wrong("only the charger may be written", r, v);
  writes++;
  switch (r) {
    case STATUS: if (v != 0xc0) wrong("only the timer", r, v); quiet = 0; return 1;
    case CONTROL: if ((v & 0xf3) != 0x80) wrong("other input limit", r, v); break;
    case VOLTAGE: if (v != 0x8a) wrong("other voltage", r, v); if (reg[6] != 0x70) wrong("voltage before the ceiling", r, v); break;
    case CURRENT: if (v != 0x38) wrong("other current", r, v); if (reg[6] != 0x70) wrong("current before the ceiling", r, v); break;
    case SPECIAL: if (v) wrong("special", r, v); break;
    case SAFETY: if (v != 0x70) wrong("other ceiling", r, v); break;
    default: wrong("unknown register", r, v);
  }
  reg[r] = v; return 1;
}
int sensor(void) { return skin; }
void charge_pin(int on) { pin = on; }
void cable(int on) { usb = on; }
void tell(const char *t) { snprintf(said, sizeof said, "%s", t); }
void switch_off(const char *why) { off++; off_why = why; }
static void rounds(int n) { while (n--) { if ((quiet += 5) > 32) own_settings(); keeper_round(&k); } }
static void check(const char *what, int ok) { printf("%s %s\n", ok ? "ok  " : "BAD ", what); ok ? good++ : bad++; if (!ok) printf("     %s\n", said); }
static void fresh(void) { memset(&k, 0, sizeof k); k.why = ""; plugged = 1; gauge = 1; mv = 3900; percent = 60; ma = 600; inside = 250; skin = 230; off = 0; full = 0; quiet = 0; usb = 1; own_settings(); }
static int charging(void) { return !(reg[1] & 4) && pin == 1 && reg[2] == 0x8a; }
static int state(const char *s) { char t[60]; snprintf(t, sizeof t, "state=%s\n", s); return strstr(said, t) != 0; }
int main(void) {
  fresh(); rounds(1); check("sets the charger up in the first round", charging() && reg[4] == 0x38 && reg[6] == 0x70 && reg[1] == 0x88 && state("charging"));
  rounds(20); check("sets it up once, not every round", k.set_up == 1 && charging());
  check("says what it sees", strstr(said, "percent=60\nmv=3900\nma=600\ntemperature=25.6\npower=1\n") != 0);
  plugged = 0; ma = -60; rounds(3); check("on battery", state("battery") && strstr(said, "ma=-60\n") && !off);
  plugged = 1; own_settings(); rounds(1); check("sets it up again when the cable comes back", charging() && k.set_up == 2);
  full = 1; rounds(2); check("says full", state("full")); full = 0;
  fresh(); rounds(1); skin = 424; rounds(1); check("stops at once at 45 degrees", !charging() && pin == 0 && state("paused") && strstr(said, "too warm"));
  skin = 410; rounds(3); check("waits for it to cool down", !charging()); skin = 400; rounds(1); check("goes on below 43 degrees", charging());
  fresh(); rounds(1); inside = 455; rounds(1); check("the gauge alone can say too warm", !charging());
  fresh(); rounds(1); skin = 8; rounds(1); check("stops in the cold", !charging() && strstr(said, "too cold")); skin = 25; rounds(3); check("waits for it to warm up", !charging()); skin = 35; rounds(1); check("goes on above 3 degrees", charging());
  fresh(); rounds(1); skin = UNKNOWN; rounds(2); check("two missing temperatures change nothing", charging()); rounds(1); check("three stop it", !charging() && strstr(said, "no temperature")); skin = 230; rounds(1); check("goes on when it is back", charging());
  fresh(); rounds(1); gauge = 0; rounds(2); check("the gauge may be silent twice", charging()); rounds(8); check("without a gauge the charger uses its own settings", reg[2] == 0x0a && state("careful")); gauge = 1; rounds(1); check("takes over again", charging());
  fresh(); rounds(1); mv = 4260; rounds(2); check("two high voltages change nothing", charging()); rounds(1); check("three stop it", !charging()); mv = 4200; rounds(2); check("stays off while the battery is full", !charging()); mv = 4100; rounds(1); check("goes on below 4.15 V", charging());
  fresh(); mv = 3300; rounds(20); check("does not switch off while plugged in", !off); plugged = 0; rounds(5); check("waits half a minute when empty", !off); rounds(1); check("switches off once when empty", off == 1 && strstr(off_why, "empty")); rounds(5); check("and only once", off == 1);
  fresh(); plugged = 0; mv = 3300; rounds(5); mv = 3500; rounds(1); mv = 3300; rounds(5); check("a short dip does not switch off", !off);
  fresh(); plugged = 0; gauge = 0; rounds(20); check("a silent gauge does not switch off", !off);
  fresh(); skin = 580; rounds(2); check("waits at 60 degrees", !off && !charging()); rounds(1); check("switches off at 60 degrees", off == 1 && strstr(off_why, "60"));
  fresh(); k.watch_only = 1; writes = 0; pin = -1; skin = 700; rounds(20); check("only watching writes nothing", !writes && pin == -1 && !off);
  fresh(); rounds(3); plugged = 0; rounds(2); check("USB stays for two rounds without the cable", usb); rounds(1); check("and is off after three", !usb); plugged = 1; rounds(1); check("USB is back with the cable", usb);
  fresh(); k.watch_only = 1; plugged = 0; rounds(5); check("only watching leaves USB alone", usb);
  check("the thermistor's table", degrees(866) == 250 && degrees(939) == 200 && degrees(900) > 220 && degrees(900) < 230 && degrees(631) == 450 && degrees(1260) == 0 && degrees(1300) < 0);
  check("a loose or shorted thermistor is no temperature", degrees(1790) == UNKNOWN && degrees(0) == UNKNOWN);
  printf("%d ok, %d bad\n", good, bad); return bad != 0;
}
