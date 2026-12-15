# Platform Setup

How to get CRUMBS compiling and a first pair of devices talking on each
platform. Peripherals run on Arduino (AVR and ESP32 are the tested cores); a
controller runs on Arduino or on Linux over `i2c-dev`.

## Arduino IDE

CRUMBS is not in the Library Manager index. Install it as a folder:

```sh
git clone https://github.com/feastorg/CRUMBS.git ~/Arduino/libraries/CRUMBS
```

or **Sketch → Include Library → Add .ZIP Library…** with a release archive.
Restart the IDE; the sketches appear under **File → Examples → CRUMBS**.

Start with `hello_peripheral` on one board and `hello_controller` on another,
wired as in [Wiring](#wiring). Both default to address `0x10`
(`config.h` in each sketch); the controller's serial monitor at 115200 baud
shows the exchange.

With `arduino-cli`, in the form CI uses for the mixed-bus sketches:

```sh
arduino-cli compile --fqbn arduino:avr:nano --library "$PWD" examples/core_usage/arduino/hello_peripheral
```

To change `CRUMBS_MAX_HANDLERS` for an IDE sketch you must rebuild the library
with the same value; a `#define` in the sketch is not enough (see
[architecture.md](architecture.md#handler-tables)). PlatformIO makes this
easy; the IDE does not.

## PlatformIO

Depend on the registry package:

```ini
[env:nanoatmega328new]
platform = atmelavr
board = nanoatmega328new
framework = arduino
lib_deps = cameronbrooks11/CRUMBS@^0.18.0
build_flags = -DCRUMBS_MAX_HANDLERS=8   ; optional; applies to library and sketch alike
```

The registry owner is `cameronbrooks11` (the publishing account), not the
GitHub organisation. To build against a working copy instead, point
`lib_deps` at it: `lib_deps = symlink:///path/to/CRUMBS`.

The shipped projects under `examples/*/platformio/` and
`examples/families_usage/lhwit_family/` build for `nanoatmega328new`
(default), `nanoatmega328old` and `esp32dev`:

```sh
pio run -d examples/core_usage/platformio/simple_peripheral -e nanoatmega328new -t upload
pio run -d examples/core_usage/platformio/simple_controller -e nanoatmega328new -t upload
pio device monitor            # monitor_speed = 115200 is set in the project
```

Their `platformio.ini` pins the registry version, so they build the published
library, not the checkout they sit in.

## Linux

A controller written in Python builds nothing: `pip install crumbs-i2c`
installs the binding, pure Python 3.11 or newer with no dependencies, which
opens `/dev/i2c-N` itself. Its API is in
[bindings/python/README.md](../bindings/python/README.md). Set up the bus as
in [The I²C bus](#the-ic-bus); the subsections before it are the C path.

The Linux HAL is controller-only and needs
[linux-wire](https://github.com/feastorg/linux-wire) **0.1.3 or newer**.

### linux-wire

Build from source on any architecture (the only prebuilt tarball is x86_64):

```sh
git clone --branch v0.1.3 https://github.com/feastorg/linux-wire.git
cmake -S linux-wire -B linux-wire/build -DCMAKE_BUILD_TYPE=Release
cmake --build linux-wire/build
sudo cmake --install linux-wire/build                  # to /usr/local
```

Use `--prefix <dir>` on the install to keep it local; a linux-wire *build*
tree is not a usable prefix (it exports nothing until installed). linux-wire's
own `cmake --preset` flow needs `ninja-build`; the lines above work with the
default Makefiles generator.

### Build CRUMBS

```sh
cmake --preset linux                                   # add -DCMAKE_PREFIX_PATH=<prefix> if not /usr/local
cmake --build --preset linux
ctest --test-dir build-linux
```

The presets need CMake 3.21; the project itself needs 3.13, so on older CMake:

```sh
cmake -S . -B build-linux -DCRUMBS_ENABLE_LINUX_HAL=ON
cmake --build build-linux
```

Either way the six Linux example programs are in `build-linux/`. Without
`CRUMBS_ENABLE_LINUX_HAL=ON` (the `default` preset) the library and tests
build but no examples do.

### Use CRUMBS from your own CMake project

```sh
cmake --install build-linux --prefix ~/crumbs-install
```

```cmake
find_package(crumbs CONFIG REQUIRED)        # CMAKE_PREFIX_PATH=~/crumbs-install
target_link_libraries(app PRIVATE crumbs::crumbs)
```

Headers install to `include/crumbs/`; include them as `<crumbs.h>` and
`<crumbs_linux.h>`. The installed package pulls linux-wire in through
`find_dependency`, so the same prefix path (or a system install) must
contain it.

### The I²C bus

On a Raspberry Pi enable the interface (`raspi-config` → Interface Options →
I2C) and use `/dev/i2c-1`. Elsewhere load `i2c-dev` (`sudo modprobe i2c-dev`)
and find the bus with `i2cdetect -l`. Add your user to the `i2c` group rather
than running as root.

On a Raspberry Pi 4 controller, set the bus rate and pin the core clock in
`config.txt`, then reboot:

```ini
dtparam=i2c_arm_baudrate=50000
core_freq_min=500
```

The Pi 4 divides the I²C clock from the VPU core clock, which firmware scales
between 200 and 500 MHz; without `core_freq_min=500` the configured rate is a
ceiling, not the rate. On the [direct bus](#the-direct-bus) (2026-10-07: Pi
4, kernel 6.18, `i2c-bcm2835`, two ATmega328P peripherals on CRUMBS 0.12.5),
50 kHz with no pin measured about 20 kHz on 255-byte reads at idle and
49.7 kHz under load. With the pin, 50 kHz was the only rate that bus ran clean;
66 kHz and up corrupted replies or lost SETs
([protocol.md](protocol.md#when-the-reply-is-built)).
`CRUMBS_DEFAULT_TWI_FREQ` sets the AVR's own TWI clock and has no effect when
the Pi is the controller, which drives SCL.

`i2cdetect -y 1` shows what ACKs; a CRUMBS peripheral shows up like any other
device. Then:

```sh
build-linux/crumbs_simple_linux_controller /dev/i2c-1 0x10      # send a test frame, read the reply
build-linux/crumbs_simple_linux_controller scan                 # CRUMBS devices on /dev/i2c-1
build-linux/crumbs_simple_linux_controller scan strict          # read-only probe
```

Non-strict scanning writes an all-zero frame to addresses that do not answer
a read; do not run it on a bus with an EEPROM at an unknown address
([protocol.md](protocol.md#discovery)).

## Wiring

SDA to SDA, SCL to SCL, and a common ground; one pair of pull-ups per bus,
or per side of a level shifter.
Default `Wire` pins: Uno and Nano A4 (SDA) / A5 (SCL); Mega 20 / 21; ESP32
GPIO 21 / 22; Raspberry Pi GPIO 2 / 3 (header pins 3 / 5).

- Arduino-only buses: 4.7 kΩ from SDA and SCL to the boards' logic voltage.
  The AVR `Wire` core turns on the chip's internal pull-ups, but those are
  tens of kΩ and only adequate for two boards on a few centimetres of wire.
- A Raspberry Pi controller: the Pi already pulls both lines to 3.3 V through
  its onboard 1.8 kΩ resistors, which is enough for a 3.3 V bus; never pull
  its pins to 5 V. With 5 V AVR peripherals wired straight to the Pi's
  pins (`Wire` turns on their internal pull-ups, to 5 V), the
  [direct bus](#the-direct-bus) idled at 3.8–3.9 V, above the Pi's 3.3 V
  supply; what pulls it that high was not established. Between a 3.3 V
  controller and 5 V peripherals, put a level shifter, as on the
  [shifted bus](#the-shifted-bus): its 5 V side may carry pull-ups to 5 V.
- Every device on one bus must sit at a distinct address. The examples use
  `0x10`; the LHWIT family uses `0x10`–`0x40` in steps of `0x10`; the address
  avoid-list is in [protocol.md](protocol.md#ic-address).

## Measured buses

Two Raspberry Pi buses appear in these docs and in the BREAD Slices' bench
records. Each runs a Raspberry Pi 4 controller at 50 kHz with the core clock
pinned (`core_freq_min=500`, [The I²C bus](#the-ic-bus)). Every Pi
measurement in these docs is from the direct bus. The Slice_RLHT and
Slice_DCMT bench records from October and November 2026 were taken on the
shifted bus, and their December records on the direct bus. The harness that
measures a bus like these, and its records, are in
[`bench/`](../bench/README.md).

### The direct bus

```mermaid
flowchart TB
    PI["Raspberry Pi 4<br/>controller, its<br/>1.8 kΩ pull-ups<br/>to 3.3 V"]
    BUS["SDA, SCL, GND<br/>on the Pi's pins,<br/>no level shifter;<br/>measured idle<br/>3.8–3.9 V<br/>(2026-12-07)"]
    NANO["3 BREAD Slices<br/>(ATmega328P<br/>Nanos) at 5 V,<br/>internal pull-ups<br/>to 5 V"]
    EZO["2 Atlas EZO<br/>circuits on<br/>isolated carriers,<br/>pull-ups unknown"]
    BME["BME280 breakout<br/>powered from<br/>the Pi's 5 V,<br/>pull-ups unknown"]
    PI --- BUS
    BUS --- NANO
    BUS --- EZO
    BUS --- BME
```

*Every device on the Pi's own SDA and SCL, at whatever level the pull-ups
settle.*

- The Pi runs `i2c-bcm2835`. No level shifter. Three BREAD Slices on
  ATmega328P Nanos (a Slice_RLHT and two Slice_DCMT), two Atlas
  Scientific EZO circuits on electrically isolated carriers, and a BME280
  breakout powered from the Pi's 5 V all connect straight to the Pi's SDA and
  SCL (header pins 3 and 5).
- Pull-ups: the Pi's onboard 1.8 kΩ to 3.3 V; the AVR `Wire` core's internal
  pull-ups, 20–50 kΩ to each peripheral's 5 V; and whatever the EZO carriers
  and the BME280 board carry, which is not known.
- Idle level, measured 2026-12-07 with a multimeter from each line to GND at
  the Pi's header pins while the controller polled every 2.5 s: SDA and SCL
  at 3.8–3.9 V, above the Pi's 3.3 V supply. Which device pulls the bus that
  high was not established.
- The 2026-10-07 clock-rate sweep and interrupt-masking test
  ([protocol.md](protocol.md#when-the-reply-is-built),
  [The I²C bus](#the-ic-bus)) were measured on this bus, with two ATmega328P
  peripherals under test. Which other devices were on the bus that day is
  not recorded.
- [mixed_bus_lab_validation](../examples/core_usage/linux/mixed_bus_lab_validation/README.md)
  is the pass/fail check for this bus.

### The shifted bus

The Pi joins an x004 Loaf backplane of BREAD Slices through a four-channel
BSS138 level shifter, so by design the bus's Slice side is at 5 V; its idle
level was not measured. The wiring, pin by pin, its drawing and the shifter
board's pull-ups are on the Loaf's
[Controller wiring](https://github.com/feastorg/Loaf_x004/blob/main/docs/controller-wiring/index.md)
page; the bus levels and the Slices' pull-ups are in BREAD's
[Slice Interface 1](https://github.com/feastorg/bread-infra/blob/main/spec/slice/slice-interface-1.md#logic-levels-and-pull-ups).

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Controller sends, peripheral silent | Same address in both sketches; SDA/SCL not swapped; common ground; pull-ups present. `i2cdetect` (Linux) or `crumbs_arduino_scan` sees the peripheral? |
| `crumbs_controller_read` returns `-1` | Nothing decodable came back: the address did not answer, or the peripheral had nothing staged for the requested opcode — see [protocol.md](protocol.md#the-read). |
| `-2` (CRC) on reads from a Pi, or SETs that do not take | Bytes lost around the peripheral's clock stretch: a bad reply is correct up to some byte, then `0xFF`s. On a Pi 4 run the bus at 50 kHz with the core clock pinned ([The I²C bus](#the-ic-bus)); keep handlers short and interrupts unmasked on the peripheral; see [protocol.md](protocol.md#when-the-reply-is-built). |
| `CRUMBS_MAX_HANDLERS mismatch` at boot | The value was set in the sketch, not as a build flag for the library too. |
| `Could not find a package configuration file provided by "linux_wire"` at configure | Install linux-wire ≥ 0.1.3 (a build tree is not enough) or pass its install prefix in `CMAKE_PREFIX_PATH`. |
| `crumbs_linux_scan` returns `-2` | The adapter cannot do an SMBus Quick Write; use strict mode. |
| `lw_open_bus: open: Permission denied` | Add yourself to the `i2c` group and log in again. |
