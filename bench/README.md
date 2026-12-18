# Bench

Measurements of CRUMBS on real I²C buses: how reliably a controller finds
its peripherals, how often a query or a reply fails and at which stage, what
the CRC counter catches, and whether a frame of each length arrives. The
harness runs one bus condition per invocation and writes a record of it
under `records/`.

| File | Role |
| --- | --- |
| `crumbs_bench.c` | The harness, run from a Linux controller: phases 1 to 4 below. |
| `CMakeLists.txt` | Builds it against an installed CRUMBS (`find_package(crumbs)`). |
| `env-header.sh` | Records the environment: machine facts measured, physical facts supplied by the operator. |
| `run-composition.sh` | Records one bus condition and appends a row to `records/manifest.tsv`. |
| `nano_controller/` | The same phases with an Arduino as the controller. |
| `footprint/` | Flash and RAM of a minimal CRUMBS peripheral against a bare-`Wire` one, on ATmega328P and ESP32, with PlatformIO. |
| `analysis/` | Desk analyses, no bus: what passes the checks when a reply is cut short or damaged, and when a confirmed SET's outcome can be trusted. |

## What it measures

**Phase 1: scan reliability.** The protocol-aware candidate scan, repeated
(`SCAN_REPS`, default 100), with each address's hit rate and the number of
scans that found every candidate. Commits `4695a30` and `de165fc` made a
missing device informational in `mixed_bus_lab_validation`; this phase
measures how often the scan misses one.

**Phase 2: query and read cycles.** `SET_REPLY` then a read, `CYCLES` times
per device (default 10,000), with write failures, read failures and replies
carrying another opcode counted apart, and the round-trip time. The stages
are kept apart because they fail at different points: a write NACK before
the target has the frame, a corrupted reply on the read, where a target
that stretches the clock meets a controller that may not honour it
([When the reply is built](../docs/protocol.md#when-the-reply-is-built)).

With the default query, opcode `0x00`, the reply is the device's version,
which never changes, so each reply that passes the CRC is also compared byte
for byte with the device's first good one. One that differs is counted as
`payload_mismatch`: corruption the CRC did not catch, such as a reply cut
short and padded with `0xFF` that happens to check. Every failure prints a
`FAIL` line with its cycle number, time and stage (`write`, `read`, `opcode`
or `payload`, with the bytes), so failures can be checked for clustering;
the intervals in phase 4 assume they are independent. A run with any
mismatch exits 3.

**Phase 3: the CRC counter.** `crumbs_get_crc_error_count()` over phase 2's
frames. Phase 1 probes addresses that may not be CRUMBS devices, so the
counter is reset between the phases. A zero is a result: it bounds the rate.

**Phase 4: confirmed SETs over payload length.** Off unless `--set-opcode`
is given (`SET_OPCODE`). For each device and each payload length from 0 to
27 bytes (frames of 4 to 31 bytes), it sends `--set-reps` SETs (default 200)
through `crumbs_controller_send_confirmed()`, one send each, and reads the
acknowledgement. A frame that comes back applied, refused or rejected
arrived intact; one that comes back not advanced did not. Each length gets
a `RESULT … phase=set` line with those counts, the not-arrived rate and its
Clopper–Pearson 95 % interval.

- **Pick an opcode the targets do not handle**, so nothing actuates. A
  peripheral with no handler for it and no `on_message` answers rejected;
  one whose `on_message` takes every frame answers applied, so check that it
  does nothing with the opcode. Firmware that refuses an unknown opcode
  itself puts the counts under refused. `0x70` is no opcode in the LHWIT
  examples. The reserved opcodes
  `0x00`, `0xFD` and `0xFE` are refused as `--set-opcode`.
- **Run it with actuators idle.** A peripheral with a command watchdog sees
  every frame as a live controller, unless its watchdog counts only
  actuating commands.
- **Each device's version is read once, before its sweep.** A device that
  does not answer, or answers below `CRUMBS_ACK_MIN_VERSION`, is skipped
  with a line saying which. A version or acknowledgement read answered with
  another opcode during the sweep is counted as `reply_mismatch`.
- **Re-sends are not counted.** The library does not report how many sends a
  confirmed SET took, so each frame is sent once; the not-arrived rate is
  what a re-send would have to recover.
- Peripherals need CRUMBS 0.16 or later, and so does the harness: built
  against an older CRUMBS, phase 4 is compiled out.
- `--delay-us` does not apply here: the library waits its own
  `CRUMBS_DEFAULT_QUERY_DELAY_US` before each read.

## Build

```bash
PREFIX=$HOME/.local/crumbs-bench
cmake -S path/to/linux-wire -B build-lw -DCMAKE_INSTALL_PREFIX=$PREFIX
cmake --build build-lw --parallel && cmake --install build-lw

cmake -S path/to/CRUMBS -B build-crumbs -DCMAKE_INSTALL_PREFIX=$PREFIX \
      -DCMAKE_PREFIX_PATH=$PREFIX -DCRUMBS_ENABLE_LINUX_HAL=ON
cmake --build build-crumbs --parallel && cmake --install build-crumbs

cmake -S path/to/CRUMBS/bench -B path/to/CRUMBS/bench/build -DCMAKE_PREFIX_PATH=$PREFIX
cmake --build path/to/CRUMBS/bench/build
```

## Run

One invocation per bus condition. The bus is changed by hand between
conditions, so there is no loop. Every physical fact goes in an environment
variable; one left unset prints as `UNRECORDED` in the record.

```bash
export PATH=$PATH:/usr/sbin        # env-header.sh needs i2cdetect
export BUS=1 BUS_KHZ=50 PULLUP_OHMS=10000 PULLUP_WHERE="level shifter, both sides" \
       CABLE_CM=25 CABLE_TYPE="4-conductor 24 AWG stranded, untwisted" \
       LEVEL_SHIFT="BSS138, 3.3 V to 5 V" \
       PERIPHERAL_FW="LHWIT examples, CRUMBS 0.18.0" \
       LINUX_WIRE_DIR=path/to/linux-wire

./run-composition.sh M1 "LHWIT Nanos 0x10 0x20 0x30 0x40"
# ... add an Atlas EZO-pH ...
./run-composition.sh M2 "LHWIT Nanos + EZO-pH 0x63"
```

`CANDIDATES` defaults to the LHWIT examples' addresses. Vary one factor at a
time and put it in the label: `M1-100k-25cm`, `M1-50k-200cm`.

The controller is a factor. On a Raspberry Pi, run the same conditions on the
hardware controller (`dtparam=i2c_arm=on`) and on `i2c-gpio`
(`dtoverlay=i2c-gpio`); each change of `config.txt` needs a reboot, so group
the runs by configuration. `env-header.sh` records which one ran, from the
adapter's kernel name and the `config.txt` lines naming `i2c` or
`core_freq`.

The length sweep is phase 4 at one condition:

```bash
SET_OPCODE=0x70 CYCLES=0 ./run-composition.sh LEN-50k-25cm "length sweep, LHWIT Nanos"
```

### A microcontroller as the controller

`nano_controller/` is a PlatformIO project that runs phases 1, 2 and 4 with
an Arduino driving the bus instead of a Linux host, so the controller's own
I²C hardware becomes the variable. It builds for a classic Nano
(`nanoatmega328new`, `nanoatmega328old`), a Nano Every (`nano_every`) and an
ESP32 (`esp32dev`), against CRUMBS `^0.18.0`.

Settings are build flags, with these defaults: `BENCH_BUS_HZ` 50000,
`BENCH_CANDIDATES` `0x10, 0x20, 0x30, 0x40`, `BENCH_SCAN_REPS` 100,
`BENCH_CYCLES` 1000, `BENCH_OPCODE` `0x00`, `BENCH_DELAY_US` 10000,
`BENCH_SET_OPCODE` `0x70` (`-1` turns phase 4 off), `BENCH_SET_REPS` 200,
and lengths `BENCH_SET_LEN_MIN`..`BENCH_SET_LEN_MAX` 0..27. Override one
with `PLATFORMIO_BUILD_FLAGS="-DBENCH_BUS_HZ=100000UL"`.

```bash
cd nano_controller
pio run -e nanoatmega328new -t upload
pio device monitor -b 115200 | tee ../records/<UTC date>/<label>/run.txt
# then type: go <label>
```

It prints the Linux harness's `RESULT` lines and ends in
`DONE label=<label> exit=<0|1|3>`, with the same exit codes. Round-trip times
are in microseconds (`rtt_*_us`), and phase 4 prints counts only: the
not-arrived rate and its interval are computed from the counts afterwards.
`env-header.sh` does not apply, so write the board, its build, the wiring
and the cable into the record by hand. Only one controller may drive the
bus: disconnect the Linux host or leave it idle.

## Records

`run-composition.sh` writes each run to `records/<UTC date>/<label>/` and
appends a row to `records/manifest.tsv`. The records are published with the
repository, so labels and `NOTES` carry the bus, not the lab: no host names,
people or locations.

Everything is `.txt`: the repository's `.gitignore` excludes `*.log`.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Clean run: no write failures, no read failures, no CRC errors, no lost SETs. |
| 3 | The run completed and something failed. Read the counts; it is a result. |
| 1 | No CRUMBS device answered. Check the bus first. |
| 2 | Bad invocation. |

## Not covered

- **A decoded bus trace**: a logic analyser or I²C sniffer captures raw
  bytes; nothing here decodes CRUMBS frames from them.
