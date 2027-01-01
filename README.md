# Tessera for the AirCard 770S

Turns an AT&T/Netgear AirCard 770S hotspot into a touch panel for Home Assistant: 320 x 240 screen, battery, Wi-Fi. It runs
[Tessera](https://github.com/MaxGramser/homeassistant_espscreen) by Max Gramser, built as a Linux program for the AirCard, with new versions installed from Home Assistant.

Not made or endorsed by AT&T, Netgear, Sierra Wireless or the Tessera project. It replaces the hotspot's own screen program, web page and hotspot. Only one unit has been
converted so far. Nothing here unlocks a device: you need your own AirCard with root ADB.

## Updates

Four times a day GitHub looks for a new version of Tessera's screen program and the ESPHome it asks for. If there is one, it is built, tested with the AirCard's own program, signed and
published here. AirCards look every hour, and Home Assistant shows **AirCard Update**. Nothing installs itself.

After a click the AirCard downloads the package over HTTPS, checks the signature and the checksum, stores it beside the running copy and gives it one trial. If the new version does not reach
Home Assistant and the updates within ten minutes, crashes, or the power is cut, the copy before comes back by itself, and Home Assistant says so. A third copy, installed over USB, is the last resort.
The start scripts, which decide all this, never change over Wi-Fi.

## Parts

| Part | File |
|---|---|
| Screen, touch, backlight, power key, LED, battery, mobile radio, updates | `components/aircard/` |
| Board for Tessera | `board/aircard770s.yaml` |
| Look (Material 3 colors, no outlines) | `material.py`; `build.py --stock-look` leaves it out |
| Side rail with a page's icon each, and the cards that open beside it | `rail.py`, `components/aircard/rail.cpp` |
| Start, Wi-Fi and update scripts on the AirCard | `device/` |
| HTTPS download and signature check | `fetch/` |
| Build, package, sign | `scripts/`, `build.py`, `pack.sh` |
| Tests | `tests/run.sh` |
| Exact copies of the flash and its page format | `tools/nand/` |

## Build it yourself

On Linux with Python 3.12: `scripts/prepare.sh`, then `scripts/build.sh VERSION NOTE URL PROJECT`, where VERSION is YYMMDDNN. The package lands in `out/`, and `tools/install.sh` puts it on an AirCard over USB.

Packages from here only accept updates signed with this project's key. For your own: fork it, make a key with `openssl genpkey -algorithm ed25519 -out my.key`, commit
`openssl pkey -in my.key -pubout -out keys/update.pem`, and store the content of `my.key` as the Actions secret `SIGN_KEY`.

## Good to know

- AT&T's `swiapp` has to stay. It is the battery's charge controller and it loads the Wi-Fi driver.
- The first 56 points of the screen are the side rail: up to six pages that are not hidden, by their icons. Tessera has the rest, four rows of two tiles. A hidden page still opens from a tile or a card.
- `swiapp` has a screen timeout of its own. It starts with `swiapp` and when the cable goes in or out, and a minute later the light is out and the touch panel asleep
  (`pwr_save` of the TSC2007). `Backlight::loop()` sets both right again.
- The power button switches the screen off and on. While it is off a touch does nothing, so it stays off in a pocket; a screen that dimmed by itself lights at a touch. Held for 1.5 seconds it asks, held for 5.5 the screen goes dark, and the AirCard switches off when it is let go.
- Settings: the gear on the home page's sky, or the first button of the rail held. Theme is Auto (light by day, dark after sunset, by `sun.sun` in Home Assistant), Light or Dark. The rows
  come from Tessera's own page, `preferences()` in `rail.py` and `BOOT_BOARD_SETTINGS` in the board file.
- Rotation (Settings, Display) has all four quarters. Standing up, the rail is a bar at the foot and the pages keep their tiles. A quarter turn starts the program again,
  since Tessera measures the glass only then. The AirCard has no motion sensor, so it does not turn by itself.
- The LED is off, on or blinking, and off to begin with.
- The modem's own processor blinks the LED every five seconds. `led.cpp` puts the wanted value back within milliseconds. It writes register 0x051 of the
  power chip and no other: writing its neighbour 0x055 switched the AirCard off.
- On an AirCard with its own Linux in place of AT&T's system there is a button **Repair mode** (off in Home Assistant at first). It stops in the boot loader, where `fastboot` on a computer can repair the system. `fastboot reboot` or taking the battery out ends it. Several AirCards can have names of their own there.
- An alert lights a dark screen. Half a minute after it ended, the screen is dark again if nobody touched it.
- Settings are written to a new file that then takes the old one's place, so a crash or an empty battery no longer costs the touch calibration and Home Assistant's key.
- With its own Linux the AirCard goes to **deep sleep** on the battery whenever the screen is dark; Wi-Fi and the button wake it. The screen then goes dark altogether instead of dimming. The switch is in Home Assistant.
- The bootloader's sections `mibib`, `sbl2` and `aboot` must never be touched. Everything else can be repaired over USB with fastboot.
- The clock is wrong until Home Assistant connects, so updates are only found after that.

## License

AGPL-3.0, like Tessera, whose copyright notice is in `NOTICE`. The source of every published version is this repository plus the Tessera release named in that version's `versions.txt`.
