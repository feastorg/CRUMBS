# CHANGELOG

All notable changes to CRUMBS are documented in this file.

---

## [Unreleased]

### Added

- `bench/footprint/`: one tool for CRUMBS's flash and RAM cost, built with PlatformIO on pinned platforms for an ATmega328P and an ESP32. It measures a minimal CRUMBS peripheral against a bare-`Wire` peripheral doing the same work (1,354 B flash and 164 B RAM on an ATmega328P at 0.18.0), and the leaner pair measured since v0.12.5, which tracks what each version added. It replaces `tests/footprint/`, and its first record is `bench/records/2026-12-18/footprint-f95e81f/`.
- Documentation: two figures. `interop-layers` in the README shows what two boards must agree on, layer by layer, and which layers CRUMBS fixes. `error-stages` in `architecture.md`, under the new "Where mistakes are caught" section, shows where each kind of mistake is caught, from compile time to never, with the CRC escapes `bench/analysis/` measured.
- `bench/analysis/`: two deterministic desk analyses. `crc_truncation.py` measures what passes the controller's checks when a reply is cut short (about 1 in 256 after the header, with `0xFF` or `0x00` fill) or bit-damaged. `ack_model.py` is a bounded model of `crumbs_controller_send_confirmed()`, listing the assumptions under which its outcome is sound and the three ways it is not.
- `bench/`: a harness that measures CRUMBS on a real bus (scan reliability, query and read failures by stage, the CRC counter, and confirmed SETs swept over payload length with exact 95 % intervals), from a Linux controller or, in `bench/nano_controller/`, an Arduino. Runs are recorded under `bench/records/`. It is not part of the PlatformIO or Python packages.
- `CITATION.cff`, with the Zenodo concept DOI `10.5281/zenodo.25214252`, which resolves to the latest archived release, and a DOI badge in the README. `release.yml` checks its version against the tag. (#158)

### Changed

- Documentation: `protocol.md` states when a confirmed SET's outcome describes that SET (no other sender of the opcode, no restart back to the baseline record, fewer than 256 frames counted between the reads) and what happens outside those conditions, and no longer says a reply cut short with `0xFF` always fails the CRC; `crumbs.h` says not advanced is taken as the frame not arriving, not that it never arrived. Both follow `bench/analysis/`.
- Documentation: `platform-setup.md` says ESP32 is built in CI but not yet run on hardware, where it called it a tested core; the roadmap's 1,000 msg/s target says it applies to small unconfirmed SETs, gives the bounds the default query delay sets on queries and confirmed SETs, and says its footprint target is CRUMBS's own share.
- Documentation: three diagrams are now TikZ figures built to SVG, in place of mermaid, so they can also go into print: the confirmed-SET sequence and the family contract in `architecture.md`, and the acknowledgement classification in `protocol.md`. Each is drawn from the code it shows (`crumbs_controller_send_confirmed()`, `crumbs_ops.h`, `crumbs_ack_classify()`).
- Documentation and examples name no downstream project: `platform-setup.md` replaces its measured-buses section with a pointer to `bench/`, and describes the buses behind its figures electrically; `protocol.md`, the mixed-bus check's README, `CONTRIBUTING.md`, the Python README and the roadmap drop the project names; `simple_linux_controller` and `advanced_controller` say peripheral, not slice.
- `mixed_bus_lab_validation` expects its CRUMBS devices at `0x13`, `0x14` and `0x15`, where `0x0A` was the first. (#156)
- Documentation: `protocol.md` names the library release of each protocol version, 0.16.0 for protocol 1.1 and 0.18.0 for protocol 1.2, in the opening paragraph and beside the reserved opcodes. (#157)
- Documentation: the Wiring advice for a Pi controller and the LHWIT family README say that 5 V AVR peripherals on a Pi want a level shifter; the LHWIT README had said its bus runs at 3.3 V. The 2026-10-07 figures in `protocol.md` and `platform-setup.md` describe the bus they were measured on. (#155)

## [0.18.0] - 2026-12-14

### Added

- Opcode `0x00` is reserved, **protocol 1.2**: `CRUMBS_CMD_GET_VERSION`. It had been the version reply by convention, which `crumbs_controller_send_confirmed()` already relied on. The firmware still answers it with `crumbs_build_version_reply()`, since the module version is its own; the wire bytes are unchanged, so peripherals and controllers built before this work as before. (#153)
- `crumbs_version_decode(reply, *out)` parses the version reply into a `crumbs_version_info_t`, the inverse of `crumbs_build_version_reply()`: `-1` for `NULL`, `CRUMBS_RX_REPLY_MISMATCH` for another opcode or a payload under `CRUMBS_VERSION_PAYLOAD_LEN` (5) bytes. `crumbs_controller_send_confirmed()` uses it, and the families_usage `controller_discovery` example uses it in place of `lhwit_parse_version()`, which is removed. (#153)
- Python binding: `GET_VERSION`, which `decode_version` and `Controller.get_version` use. (#153)

### Changed

- **A family header that declares opcode `0x00` no longer compiles.** `CRUMBS_DEFINE_FAMILY` refuses it, with "every opcode must be 0x01-0xFF and not 0xFD or 0xFE" (the message for `0xFD`, `0xFE` and an opcode above `0xFF` changes to match); answer `0x00` from `on_request` or a reply handler instead, as the LHWIT family and the BREAD card firmware already do. `tests/compile_fail/opcode_get_version.c` checks it. (#153)
- `protocol.md` makes the version reply a "must" where it was a "should", lists `0x00` with `0xFD` and `0xFE` as reserved, and the opcode map draws `0x00` as reserved by the protocol. Three examples did not give the version reply: `hello_peripheral` answered every read with its counter under opcode `0x00`, `simple_peripheral` answered every read with its fixed `0x42` frame, and `mock_peripheral` answered `0x00` with its GET_INFO string. All three now answer `0x00` with `crumbs_build_version_reply()`; `hello_peripheral` returns the counter under `0x80`, which `hello_controller` now requests. (#153)
- The PlatformIO examples' `esp32dev` envs pin `platform = espressif32@8.0.0` (Arduino-ESP32 core 3). On core 3 the `Servo` library does not build (`ledcSetup` was removed), so the lhwit servo peripheral's `esp32dev` env uses `ESP32Servo`, and drives GPIO 18 and 19, since GPIO 9 and 10 belong to the ESP32 module's flash. The AVR envs keep `Servo` on D9 and D10. (#134)
- Documentation: `protocol.md` draws the frame and a GET on the bus as figures built from TikZ sources in `docs/figures/src/` by `scripts/build_figures.sh`, in place of the ASCII art. CI's `figures` job checks that every source has a committed SVG and compiles. (#132)
- Documentation: `create-a-family.md` shows a worked `therm` SET_ALARM frame, byte by byte. `scripts/generate_therm_frame.py` writes its TikZ source from a new `tests/golden_vectors/vectors.json` encode case that `gen_vectors.c` packs with the family's own payload codec, and CI's `figures` job fails if the source and the vectors disagree. (#139)
- Documentation: `protocol.md` draws where the clock stretch starts when a transfer addresses a peripheral whose receive callback is still running: after the address ACK on the ATmega328P core, before it on the megaAVR core, and around all of receive processing for a megaAVR repeated-start read. (#139)
- Documentation: `protocol.md` draws the GET_ACK reply and the version reply byte by byte, in place of the GET_ACK text line and the version reply's offset table. (#139)
- Documentation: `protocol.md` draws the I²C address map, with the reserved bands, the bands to avoid and the examples' defaults, and the opcode map of a type, in place of the opcode table. (#139)
- Documentation: `architecture.md` draws its layers as a Mermaid diagram in place of the ASCII one, with the core calling the HAL through the function pointers it is given and the Arduino HAL's bus callbacks calling back into it. (#139)
- Documentation: `architecture.md` draws the Python binding's `Controller.query` retry rules, which failures retry and which raise, and the binding's README links to it. (#139)
- Documentation: `CONTRIBUTING.md` draws the release order: the version bump, the tag, `release.yml` and the PyPI approval on one path, and the PlatformIO publish, merge, checks and consumer pin bumps on the other. (#139)
- Documentation: the LHWIT family README draws its bus: the controller with its pull-ups, the four peripherals with their addresses and `type_id`s, and the servos' separate 5 V supply. (#139)
- Documentation: `architecture.md` draws what happens when `CRUMBS_MAX_HANDLERS` is defined in the sketch only: the library's 183-byte context over the sketch's 103-byte object on an ATmega328P, with registering a reply handler writing past its end. (#139)
- Documentation: `architecture.md` draws the receive and reply paths, a generated getter, `crumbs_controller_send_confirmed()` and the family contract as Mermaid diagrams, and `protocol.md` draws the GET_ACK classification as a decision tree. The "After the SET" table now calls a changed counter with another opcode a mismatch, as `crumbs_ack_classify()` returns. (#135)

## [0.17.0] - 2026-10-26

### Added

- `crumbs_has_handler(ctx, opcode)` reports whether a SET handler is registered for an opcode, so a peripheral's `on_message` can refuse an opcode with no handler from its registrations instead of keeping a separate list. (#124)

### Changed

- Documentation: `protocol.md` now says where a transfer that arrives during receive processing is stretched: after its address is acknowledged on the ATmega328P core, before it on the megaAVR core (Nano Every), where after a repeated start the receive callback runs entirely inside the read's stretch. It also says that a transfer sent straight after a write, such as `send_confirmed`'s SET_REPLY staging write, waits for that write's processing, and counts receive processing in the SMBus stretch budget. `architecture.md` links to it. (#125)

## [0.16.2] - 2026-10-19

### Changed

- Relicensed from AGPL-3.0-or-later to MPL-2.0 (`LICENSE`, `library.json`, `library.properties`, `pyproject.toml`), together with linux-wire and bread-crumbs-contracts (feastorg/linux-wire#8). MPL-2.0 is file-level copyleft: changes to CRUMBS's own files stay open, and firmware that links CRUMBS can carry any licence. Versions released before this change remain under AGPL-3.0-or-later.

## [0.16.1] - 2026-10-19

### Changed

- The Python binding's `send_confirmed` now raises `ReplyMismatch` with a message that names the cause against a device built before GET_ACK — "device reports CRUMBS version N, below `ACK_MIN_VERSION` 1600: it has no GET_ACK support" — rather than one that read as though a `0xFD` reply had been expected; `ReplyMismatch` gained an optional `detail`. `bindings/python/README.md` now also records that `read_ack` against such a device raises `FrameError`, not only `ReplyMismatch`, since real pre-0.16.0 firmware returns `0xFF` bytes. (#117)

## [0.16.0] - 2026-10-18

### Added

- SET acknowledgement, **protocol 1.1** (#98). A SET was fire-and-forget: a frame lost on the bus (a Raspberry Pi 4 retry merged into the failed write), dropped by firmware, or refused by design (a tripped latch) read as success to the controller. Now:
  - A peripheral counts every command frame it decodes (SET_REPLY excluded) and records the last one's opcode and status: applied, refused with a one-byte reason, or rejected (no `on_message` and no handler for the opcode, or a failed type check). A frame that does not decode is not counted.
  - The library answers the reserved query `CRUMBS_CMD_GET_ACK` (`0xFD`), staged with SET_REPLY like any GET, with `[counter][opcode][status][reason]`; a reply handler for `0xFD` is never called. The counter is one byte and wraps.
  - `crumbs_refuse(ctx, reason)`: from `on_message` or a SET handler, report the command refused. Outside a dispatch it returns `-1` and changes nothing.
  - Controller: `crumbs_controller_read_ack()` (staged and read again on any failure, `CRUMBS_ACK_READ_ATTEMPTS` times), `crumbs_ack_decode()`, `crumbs_ack_classify()` (applied, refused, rejected or not advanced) and `crumbs_controller_send_confirmed()`, which checks the version reply, reads a baseline, sends, reads again and re-sends a frame whose acknowledgement is unchanged from the baseline, up to a bound. A failed acknowledgement read is returned, never answered with a re-send, so a frame is not applied twice on a read error. New code `CRUMBS_RX_ACK_MISMATCH` (`-9`) for a counter that advanced on another opcode.
  - A SET is re-sent only when all four bytes equal the baseline and the status is not "none". A peripheral that restarted reads all zero with status none, which is also a fresh baseline and what a wrapped counter can come back to, so that, or the same counter with another record, is `CRUMBS_RX_ACK_UNKNOWN` (`-10`) with no re-send. The first SET to a peripheral that has counted nothing since it started is therefore never re-sent.
  - `crumbs_ack_decode()` accepts only a record a peripheral can hold (status `1`–`3`, or `0` with the other bytes zero) and returns `CRUMBS_RX_REPLY_MISMATCH` otherwise, so an older peripheral that echoes the requested opcode with a payload of its own is not read as an acknowledgement unless its bytes happen to form one. `crumbs_controller_send_confirmed()` reads the opcode `0x00` version reply first and, below `CRUMBS_ACK_MIN_VERSION`, sends nothing and returns `CRUMBS_RX_REPLY_MISMATCH`, so such an echo is not re-sent to the bound; the Python binding raises `ReplyMismatch`.
  - Peripherals built before this release do not answer `0xFD`; `CRUMBS_ACK_MIN_VERSION` (`1600`) is what a controller compares the opcode `0x00` version reply against before relying on it. Nothing else on the wire changed, so older controllers and peripherals work as before.
  - The Python binding mirrors it: `Controller.read_ack`, `Controller.send_confirmed` (returns a `SetOutcome` and the last `Ack`), `decode_ack`, `classify`, `AckMismatch`, `AckUnknown` and the status constants. `tests/golden_vectors/vectors.json` gains `ack` (the reply a C peripheral builds after each of a sequence of frames), `ack_decode` and `ack_classify` cases, which the binding is tested against.
- Python binding: `Controller.get_version(address, *, type_id=TYPE_ID_ANY)` queries opcode `0x00` and returns a `Version` (`crumbs_version`, `major`, `minor`, `patch`), parsed as `crumbs_build_version_reply()` builds it; `decode_version` is the parse alone. A reply with another opcode or a payload under five bytes raises `ReplyMismatch`. (#88)

### Changed

- **A family header that declares opcode `0xFD` no longer compiles.** `CRUMBS_DEFINE_FAMILY` refuses it, now that it is reserved for GET_ACK, with "every opcode must be 0x00-0xFF and not 0xFD or 0xFE"; renumber that opcode. A family that declared it would otherwise lose its `0xFD` reply handler silently, since the library answers that query itself. (#98)
- `crumbs_context_t` grows by the five-byte acknowledgement record: 183 B on ATmega328P and 324 B on Cortex-M0 at the default table size (was 178 and 320), unchanged on x86-64 (alignment padding). The minimal Uno peripheral in `tests/footprint/` is 148 B of flash and 5 B of RAM larger. (#98)

### Fixed

- The PlatformIO package ships `src/`, `examples/`, the two manifests, `README.md`, `LICENSE` and `CHANGELOG.md`, and nothing else. 0.15.0's `export.exclude` list had switched off PlatformIO's own exclusions and the `.gitignore` filters, so its package carried `docs/` and `tests/` (161 files against 0.14.0's 112); `library.json` now names what ships with `export.include`. `scripts/check_pio_package.sh` packs a `git archive` export and fails unless the tarball holds exactly those files; the `platformio` CI job runs it. 0.15.0 stays on the registry as published. (#93)

## [0.15.0] - 2026-10-04

### Added

- A pure-Python controller binding, `crumbs-i2c` on PyPI (import `crumbs_i2c`, Python 3.11+, no dependencies), in `bindings/python`:
  - The frame: `encode`, `decode`, `frame_length` and `crc8`, following `crumbs_core.c` exactly.
  - `Controller` over any bus with `write` and `read`, and `LinuxBus` for `/dev/i2c-N` through the `I2C_SLAVE` ioctl, as the Linux HAL does. One lock covers each exchange, so a controller may be shared between threads:
    - `send` writes a SET, and is never retried.
    - `query` sends SET_REPLY with the wildcard type, waits `CRUMBS_DEFAULT_QUERY_DELAY_US`, reads 31 bytes, trims them to the declared frame and checks the reply's opcode and type, as `crumbs_controller_read_expect()` does. `type_id` and `opcode` are keyword-only.
    - `scan` read-probes without writing; it skips an address with no device or no frame, and raises any other bus error.
  - Retried GETs: the whole GET is repeated, up to three times in all, for a corrupt reply (the Raspberry Pi controller's clock-stretching failures, feastorg/Slice_DCMT#3), for the same device's reply to another opcode (a lost SET_REPLY), and for a device that did not answer. Another device type raises `ReplyMismatch` at once.
  - Errors: protocol errors share the base `CrumbsError` (`FrameError`, `ReplyMismatch`), and bus errors are `OSError`.
  - Golden vectors: `tests/golden_vectors/gen_vectors.c` writes `vectors.json` from the C core (CRC, encode, decode and frame-length cases, including corrupt, short, long and padded frames). gcc and clang write the same file. CI regenerates the file and fails on any difference, then tests the binding against it on Python 3.11 and 3.13.
  - Versioning: the package's version is the library's, and a test checks it.
- `library.json` excludes the Python binding and its vectors from the PlatformIO package.
- The release workflow checks that the tag names the version in `library.json`, `library.properties`, `pyproject.toml`, `CMakeLists.txt` and `crumbs_version.h`, then publishes `crumbs-i2c` to PyPI through Trusted Publishing from the `pypi` environment, and installs it back from PyPI to check it.

## [0.14.0] - 2026-09-14

### Added

- `CRUMBS_DEFINE_PAYLOAD(name, wire_bytes, FIELDS)` in `crumbs_ops.h`: one X-macro field list per payload layout generates the struct, the wire size, and `pack`/`unpack` functions for both sides, so a layout is stated once instead of as an append sequence on the controller and hand-written offsets on the peripheral. The build fails if the list does not sum to the declared length or exceeds 27 bytes. `unpack` checks the length once and reads at constant offsets, so it compiles to the size of a careful hand-written unpack. (#36)
- `CRUMBS_DEFINE_FAMILY(PREFIX, type_id, OPS)`: declares a family's type and opcodes once and fails the build for a type outside `0x01`–`0xFF`, an opcode above `0xFF` or equal to `0xFE`, or two opcodes with one value (which `crumbs_register_handler()` would otherwise resolve by silently overwriting). `CRUMBS_STATIC_ASSERT` is public alongside. `tests/compile_fail/` holds one source per check; CTest builds each and requires the compiler to fail with that check's message. (#32)

- Host tests for the Arduino HAL: `tests/test_arduino_hal.cpp` compiles `crumbs_i2c_arduino.cpp` against a scripted `Arduino.h` and `Wire.h` in `tests/fake_arduino/` and drives the `onReceive`/`onRequest` handlers the HAL registers, as the controller's traffic would. It checks the peripheral path (dispatch, CRC rejection, draining a full 32-byte Wire buffer, the 31-byte frame, SET_REPLY selection, the empty and untouched reply cases, callback-after-init order) and every documented return code of the controller functions, including the read poll loop's deadline and the STOP-versus-repeated-start write phase. Needs a C++ compiler; skipped without one. (#25)
- Host tests for the Linux HAL: `tests/test_linux_hal.c` runs `crumbs_i2c_linux.c` against `tests/fake_linux_wire.c`, a scripted stand-in for the nine linux-wire calls it makes, and checks every documented return code, the padded and short-count read loops, both scan probes, error-logging restoration, and the write-then-read transaction shapes (STOP between phases versus one combined transfer). Runs in the Linux HAL lane. (#25)

### Fixed

- `crumbs_arduino.h` said callbacks could be installed before or after `crumbs_arduino_init_peripheral()`; `crumbs_init()`, which it calls, clears them and the declared type, so `crumbs_set_callbacks()`, the handler registrations and `crumbs_set_type_id()` must come after (as every example does). The header now says so, and `test_arduino_hal` pins it.
- Configuring `examples/core_usage/linux/simple_controller` or `mixed_bus_probe` from its own directory (the default in-tree mode) failed with a duplicate-target error, because the root subbuild also defined the example; the other three Linux examples configured but built every test and root example alongside. The in-tree branch now turns the root's tests and examples off, so the subbuild contributes the library only, and the standalone binaries carry the same names as the root build's (`crumbs_mock_controller`, `crumbs_controller_discovery`, `crumbs_controller_manual`). CI builds all five in-tree. (#70)

### Changed

- The LHWIT family headers declare their type and opcodes with `CRUMBS_DEFINE_FAMILY` and every payload layout with `CRUMBS_DEFINE_PAYLOAD`; the peripherals unpack and pack through the generated codec, and the controller wrappers take a pointer to the payload struct (`led_send_blink(dev, &v)` instead of `led_send_blink(dev, idx, enable, period_ms)`). `servo_pos_result_t` and `servo_speed_result_t` hold `pos0`/`pos1` and `speed0`/`speed1` instead of two-element arrays. The LED blink table and the calculator history entry, which the codec cannot express, have hand-written `pack`/`unpack` pairs in the same shape; the calculator peripheral packs its history through it instead of copying the struct onto the bus. `tests/test_lhwit_roundtrip.c` sends every operation through the family's own codec in both directions. The unused `display_build_*`, `display_parse_get_value()` and `calc_query_hist_entry()` helpers are removed. The bytes on the wire are unchanged for every opcode. `docs/create-a-family.md` is rewritten to this shape. (#36)
- `CRUMBS_DEFINE_SEND_OP` returns `-1` when its `pack_stmt` returns non-zero instead of sending whatever was packed, so `pack_stmt` must be an `int`-valued expression (every `crumbs_msg_add_*` and generated `_pack` is); a `NULL` payload pointer no longer goes out as an empty frame.
- `crumbs_ops.h` requires C11 or C++11 (`#error` otherwise) for its static assertions; the other headers are unchanged. The documented floor was already C11, but a `.c` file that included `crumbs_ops.h` under an older `-std=` compiled before.
- The `platformio` CI job rewrites each project's `lib_deps` to the checkout before building, so it tests the tree rather than the last published release. The projects themselves still pin the registry.
- The LHWIT peripherals and the handlers-usage mock peripheral declare their type with `crumbs_set_type_id()`, and every getter in the `*_ops.h` headers reads with `crumbs_controller_read_expect()` instead of comparing the reply's type and opcode by hand; a mismatch now returns `CRUMBS_RX_REPLY_MISMATCH` (`-7`) instead of `-1`. `library.json` lists the mixed-bus sketches and the four LHWIT projects as examples. (#35)

## [0.13.0] - 2026-09-14

### Added

- `crumbs_set_type_id()` and `crumbs_context_t.type_id`: a peripheral can declare its device type, after which `crumbs_peripheral_handle_receive()` drops frames carrying any other non-zero `type_id` before dispatch and returns `CRUMBS_RX_TYPE_MISMATCH` (`-8`). Default is undeclared, so existing targets behave exactly as before. The LHWIT example peripherals will declare their types once the release carrying this API is on the PlatformIO registry, since their `platformio.ini` pins the published version. (#37)
- `CRUMBS_TYPE_ID_ANY` (`0x00`): `type_id 0x00` in a frame is now defined as a wildcard that the type check never rejects. The library's own SET_REPLY frames and the scan probe already sent it. (#46)
- `crumbs_controller_read_expect()`: `crumbs_controller_read()` plus a check that the reply's `(type_id, opcode)` is the pair that was requested, returning `CRUMBS_RX_REPLY_MISMATCH` (`-7`) with `out_msg` still filled otherwise (protocol-level `CRUMBS_RX_*` codes occupy `-7` and below, disjoint from transport and helper codes, so they are unambiguous through a getter). `expect_type_id == CRUMBS_TYPE_ID_ANY` skips the type half; the opcode is always checked (`0x00` is the version-info opcode, not a wildcard). The check previously existed only inside `CRUMBS_DEFINE_GET_OP` and, by hand, in every shipping getter. (#35)

- CRC-8 known-answer vectors: the suite now calls `crumbs_crc8()` directly and pins it to published CRC-8/SMBUS check values, including `crc8("123456789") == 0xF4`. Previously no test called it at all, so encode/decode self-consistency would have passed identically with any deterministic one-byte checksum, and a regenerated `crc8_nibble.c` with different parameters would have gone unnoticed. Regeneration of the pycrc-derived source is now gated in CI. (#21)

### Fixed

- `crumbs_linux_close()` left the handle zeroed, so `bus.fd` was `0` and a second close shut the process's stdin; every HAL "bus open" guard also accepted the closed handle. The handle now reads `fd == -1` after close, as `crumbs_linux.h` always promised. (#69)
- `simple_linux_controller` assigned `argv[1]` to the device path before testing it for the `scan` keyword, so the scan mode the example advertises could never be reached. (#57)
- `crumbs_linux_scan()` non-strict mode never touched the bus (linux-wire's `lw_write` returns 0 for a zero-length request before writing), so it reported every address in the range as present. It now issues an address-only SMBus Quick Write through `lw_probe()`. Both modes now also report addresses owned by a kernel driver as present instead of skipping them, and expected failures are not logged during the sweep. (#65)

### Changed

- Documentation: every example README is rewritten to one shape — what it shows, its partner, addresses, the exact serial commands and printed lines, the build command — from the sketches rather than from memory, so the invented transcripts, the `SCAN`/`request=` gaps, the `SENSOR_COUNT` and Linux tool miscounts and the old ops-API call samples are gone; `examples/README.md` is the catalog and learning order and `docs/examples.md` is deleted. `README.md` is rewritten around two compiling quick-start snippets and the doc map; `docs/index.md` is the map. `advanced_controller`'s banner now shows integer examples, `request=` and `scan strict`, and three stale source comments are corrected. (#34, #52, #55)
- Documentation: `docs/create-a-family.md` is rewritten around `crumbs_ops.h` (466 → 239 lines): a `therm` family whose header, generated wrappers, peripheral and controller snippets all compile verbatim and were run end-to-end on a fake bus, with the parse-function signature shown, `crumbs_set_type_id()` and `crumbs_controller_read_expect()` in the flow, and the hand-written form for what the macros do not cover. The LHWIT family's home is now `examples/families_usage/lhwit_family/README.md` plus one README per device, each written from the code: real pins (the display's own header comment had the wrong ones), the servo's two channels and its speed unit, the calculator's unsigned results and `0xFFFFFFFF` on divide-by-zero, no `GET_SWEEP`, the mandatory `<type> <idx|@addr>` selector in the controllers, and no transcript that the code does not print. `docs/lhwit-family.md` is deleted. (#28, #50, #53, #54)
- Documentation: `docs/platform-setup.md` is rewritten (647 → 161 lines) with commands that run: CRUMBS is installed into the Arduino IDE as a folder (it is not in the Library Manager), PlatformIO uses `cameronbrooks11/CRUMBS` (not `feastorg/`), linux-wire must be *installed* (a build tree is not a prefix; the only prebuilt tarball is x86_64), and the Linux binaries are in `build-linux/`, not `build/`. `docs/platformio.md` is folded into it. `CONTRIBUTING.md` is rewritten (587 → 123 lines) around the checks that actually run — the doc gates, the CI job table, Conventional Commits, the release order — and absorbs the character-usage and Doxygen style guides, which are deleted. The last master/slave wording is gone, apart from the kernel's own "slave mode" name in the roadmap and a `/master/` branch URL. Em-dashes in code comments and test strings are replaced so the ASCII rule holds. (#31, #48, #49, #51)
- Documentation: `docs/api-reference.md` is now an index of every public symbol (one line each, grouped by task) and CI fails if a symbol is missing from it (`scripts/check_api_index.py`, reading the Doxygen XML); the header comments are the reference. Header comments that had drifted are corrected: the `CRUMBS_MAX_HANDLERS` memory figures (they counted one table where there are two), `crumbs_unregister_handler` / register return codes with tables compiled out, the handler `data` pointer (never `NULL`), the SET_REPLY receiver contract, `crumbs_encode_message` and `crc8` ownership, the two HAL `timeout_us` meanings, `crumbs_arduino_wire_write` and the Linux read return codes, and `nanosleep` vs `usleep`. Remaining master/slave wording in `src/` is gone. (#41, #42, #43, #44, #31)
- Documentation: `docs/protocol.md` now declares **CRUMBS protocol 1.0** (the frame has been unchanged since library 0.7, SET_REPLY since 0.10.0) and is rewritten as the normative wire document, including the I2C address avoid-list, when the peripheral builds its reply (clock stretching), the Raspberry Pi controller's known failure to honour stretching, and the SMBus stretch limits. `docs/architecture.md` is rewritten from the code: dispatch order, handler tables, measured context sizes and library footprint, HAL differences. `docs/archive/` is removed (its still-true rationale lives in architecture.md). The `[0.10.3]` "Success Metrics" block below is dropped: none of its figures had a measurement behind them. (#24, #30, #33, #45, #47)
- CI now gates what previously relied on review: Doxygen fails on an undocumented public symbol, `scripts/check_api_index.py` fails if a public symbol is missing from `docs/api-reference.md`, and Markdown relative links and anchors are checked. The build matrix gained ASan/UBSan, a no-handler-table configuration, and compilation of the Arduino sketches; the scanner tests now model foreign I2C devices so the CRC path is exercised rather than assumed. `TODO.md` is retired and `docs/roadmap.md` is the single home for deferred work. (#40, #56, #60)
- The Linux HAL requires **linux-wire 0.1.3 or newer** (`lw_probe`, `lw_set_target`); `find_package(linux_wire 0.1.3 ...)` enforces it at configure time, the installed `crumbsConfig.cmake` carries the same minimum through `find_dependency`, and both the CI and release workflows pin the 0.1.3 release tarball. `crumbs_linux_scan()` returns `-2` in non-strict mode if the adapter cannot perform an SMBus Quick Write, instead of reporting an empty bus. The seven `lw_set_slave` calls are now `lw_set_target`. (#65)
- `crumbs_arduino_scan()` `strict` mode now performs a one-byte read (present if the target ACKs a read), matching `crumbs_linux_scan()`; it previously wrote a `0x00` data byte, the opposite of the Linux HAL and the one variant that put data on the bus. Non-strict is unchanged (address-only ACK). There is no replacement for the old data-byte write; if the intent was to stimulate a reply, use `crumbs_controller_scan_for_crumbs()` in non-strict mode instead. Neither HAL scanner reads or validates a CRUMBS frame; the API reference now says so and points at the core scanner. (#22, #23)
- Examples now default to I2C address `0x10` instead of `0x08`/`0x0A` (`hello_*`, `basic_*`, the PlatformIO `simple_*` pair, the `mock_*` handler examples and the Linux `simple_controller`), and the mixed-bus controllers probe `0x10`-`0x12`. The old defaults sit inside the SMBus reserved block `0x08`-`0x0C` (Host, Smart Battery, Alert Response), and `basic_controller`/`basic_peripheral` shipped on different addresses so could not talk to each other as flashed. `mixed_bus_lab_validation` keeps `0x0A`/`0x14`/`0x15` until the lab hardware is reflashed. (#27, #34)
- `CRUMBS_DEFINE_GET_OP` getters now call `crumbs_controller_read_expect()`; on a reply identity mismatch they return `CRUMBS_RX_REPLY_MISMATCH` (`-7`) instead of `-1`. Callers that only test for non-zero are unaffected. (#35)

## [0.12.5] - 2026-07-13

### Fixed

- Fixed host read paths passing the raw read size to the exact-length decoder
  (#15). Linux i2c-dev reads return the requested byte count with `0xFF` bus
  padding after the frame, so `crumbs_controller_read()`,
  `crumbs_linux_read_message()`, and the CRUMBS scanners rejected every valid
  reply (`-1`, trailing bytes) since the v0.12.4 strictness fix. All host read
  helpers now trim to the header-declared frame length before decoding; the
  `crumbs_decode_message()` exact-length contract itself is unchanged.

### Added

- Added `crumbs_frame_length()` for computing the header-declared frame length
  of a padded read, for callers that hand raw reads to the decoder themselves.
- Added padded-read regression coverage (`tests/test_padded_read.c`) using the
  bench-captured reply from issue #15, exercising the trim helper,
  `crumbs_controller_read()`, and the typed scanner against Linux-style padded
  and all-`0xFF` reads.

## [0.12.4] - 2026-06-10

### Fixed

- Hardened message helper APIs so NULL message/output pointers and invalid byte buffers fail cleanly instead of risking undefined behavior.
- Made `crumbs_decode_message()` enforce the documented exact frame length contract; trailing bytes now return `-1` and clear `last_crc_ok`.
- Installed `crumbs_linux.h` only when `CRUMBS_ENABLE_LINUX_HAL=ON`, keeping core-only CMake installs free of Linux HAL headers without matching implementation/dependencies.

### Added

- Added regression coverage for message helper invalid-argument handling and decode trailing-byte rejection.
- Added a minimal Dependabot configuration for GitHub Actions updates.

### Changed

- CI and release workflows now verify the pinned `linux-wire` release artifact checksum before extraction.
- CI dependency installation no longer relies on an unpinned `@latest` apt-cache action.

## [0.12.3] - 2026-06-10

### Fixed

- Added validation for `crumbs_device_t` handles in generated ops macros and example family ops wrappers so invalid bound devices fail cleanly instead of dereferencing NULL fields.
- Renamed `CRUMBS_DEFINE_*` macro parameters internally to avoid accidental preprocessor substitution of struct fields such as `_r.type_id` and `_r.opcode`.

### Added

- Added `ops_validation_test` coverage for generated ops macros and representative hand-written ops wrappers.

## [0.12.2] - 2026-04-20

### Fixed

- Added `crumbs::crumbs` alias target immediately after `add_library(crumbs ...)` so that consumers using `add_subdirectory` can reference `crumbs::crumbs` consistently, matching the namespaced target provided by the installed package config.

### Added

- **Raw I2C helper APIs** (`src/crumbs.h`, `src/core/crumbs_i2c_helpers.c`)
  - `crumbs_i2c_dev_write`, `crumbs_i2c_dev_read`, `crumbs_i2c_dev_write_then_read`
  - register helpers: `read_reg_ex` / `write_reg_ex`, plus `u8` and `u16be` wrappers
  - standardized `CRUMBS_I2C_DEV_E_*` return codes
- **Candidate-address CRUMBS scanner**
  - `crumbs_controller_scan_for_crumbs_candidates(...)` for mixed-bus safe probing without broad sweeps
- **HAL combined transfer support**
  - `crumbs_linux_write_then_read(...)`
  - `crumbs_arduino_write_then_read(...)`
- **Mixed-bus validation examples**
  - Linux: `examples/core_usage/linux/mixed_bus_probe/`
  - Arduino: `examples/core_usage/arduino/mixed_bus_controller/`
  - includes CRUMBS candidate scanning + non-CRUMBS sensor register I/O flow
- **Coverage for new helpers**
  - `tests/test_i2c_helpers.c`
- **Core Arduino example consistency**
  - added simple `LED_BUILTIN` heartbeat across core Arduino examples
  - standardized `config.h` usage in core Arduino examples
- **ESP32 CI build validation**
  - `[env:esp32dev]` coverage added across PlatformIO examples and CI workflow steps
- `docs/platform-setup.md` ESP32 PlatformIO snippet with I2C pin guidance

### Fixed

- Linux mixed-bus controller parser and CLI path issues for `read-ex`/`write-ex` handling
- Linux HAL portability by defining `_DEFAULT_SOURCE` for `usleep()` under `-std=c11`
- handlers_usage mock controller examples updated to `crumbs_device_t` APIs and query helpers (Linux + PlatformIO), resolving CI compile failures
- `LED_BUILTIN` fallback for ESP32 examples (`#ifndef LED_BUILTIN ... #define LED_BUILTIN 2`)
- API reference scan behavior documentation corrections

### Changed

- **Mixed-bus Arduino controller flow** (`examples/core_usage/arduino/mixed_bus_controller/`)
  - startup validation pass + periodic status pass (default 5s)
  - CRUMBS query reply printout for discovered devices
  - BMP/BME chip-id + raw sample byte printout per configured sensor
- **Core docs and examples updated for mixed-bus usage**
  - explicit min/max topology guidance
  - unique address guidance for CRUMBS peripherals
  - candidate-address scanning pattern documented
- **License posture aligned to AGPL**
  - repository license is GNU AGPL v3
  - metadata/docs references updated to AGPL-3.0-or-later
- **Repository line ending policy added**
  - `.gitattributes` now enforces LF for text and CRLF for Windows scripts to reduce cross-platform churn
- **Code quality**
  - read-helper bounds checks use explicit `size_t` casts in `crumbs_message_helpers.h` to avoid conversion/sign-compare warning noise
- Post-0.11.0 version/docs sweep:
  - stale version references corrected across examples/docs
  - README badge/layout cleanup and `.gitignore` log pattern expansion

---

## [0.11.0] - Family Receiver API

### Added

- **`crumbs_controller_read()`** (`src/crumbs.h`, `src/core/crumbs_core.c`)
  - Symmetric counterpart to `crumbs_controller_send()`
  - Reads a single CRUMBS frame from a peripheral using any `crumbs_i2c_read_fn`
  - Returns `-1` for reads shorter than the minimum valid frame (4 bytes)

- **`crumbs_delay_fn` typedef** (`src/crumbs_i2c.h`)
  - `void (*crumbs_delay_fn)(uint32_t us)` — platform-agnostic microsecond delay callback
  - Used by `_get_*` wrapper functions to insert the required settle time between write and read

- **`CRUMBS_DEFAULT_QUERY_DELAY_US`** (`src/crumbs_i2c.h`)
  - Default 10 ms delay constant for the SET_REPLY two-step query pattern

- **Platform delay implementations**
  - `crumbs_linux_delay_us(uint32_t us)` (`src/crumbs_linux.h`, `src/hal/linux/crumbs_i2c_linux.c`) — wraps `usleep()`
  - `crumbs_arduino_delay_us(uint32_t us)` (`src/crumbs_arduino.h`) — wraps `delayMicroseconds()`, static inline

- **Result structs and `_get_*` functions for all four lhwit_family ops headers**
  - `led_ops.h`: `led_state_result_t`, `led_blink_result_t`, `led_get_state()`, `led_get_blink()`
  - `servo_ops.h`: `servo_pos_result_t`, `servo_speed_result_t`, `servo_get_pos()`, `servo_get_speed()`
  - `calculator_ops.h`: `calc_result_t`, `calc_hist_meta_t`, `calc_hist_entry_t`, `calc_get_result()`, `calc_get_hist_meta()`, `calc_get_hist_entry()`
  - `display_ops.h`: `display_value_result_t`, `display_query_value()`, `display_get_value()`
  - All `_get_*` functions follow the unified pattern: `query → delay → crumbs_controller_read → parse`

- **Receiver API for `mock_ops.h`** (`examples/handlers_usage/mock_ops.h`)
  - `mock_echo_result_t`, `mock_status_result_t`, `mock_info_result_t`
  - `mock_get_echo()`, `mock_get_status()`, `mock_get_info()` static inline wrappers

- **`docs/create-a-family.md`** — new guide for authoring custom CRUMBS families
  - Eight-step walkthrough using a toy thermometer peripheral as a running example
  - Covers: type ID selection, ops header structure, SET/SET_REPLY op pairs, result structs, `_get_*` pattern, Linux and Arduino usage, helper reference tables, and a completeness checklist

- **`src/crumbs_ops.h`** — new helper macro header for family ops-header authors
  - `CRUMBS_DEFINE_GET_OP(family, name, type_id, opcode, result_t, parse_fn)` — generates the `_query_*` (internal) + `_get_*` (public) function pair for a standard 1:1 opcode→result GET
  - `CRUMBS_DEFINE_SEND_OP(family, name, type_id, opcode, param_decl, pack_stmt)` — generates a `_send_*` wrapper for a single-parameter SET
  - `CRUMBS_DEFINE_SEND_OP_0(family, name, type_id, opcode)` — zero-parameter variant (e.g. `display_send_clear`)
  - Multi-parameter SETs and parameterized GET queries must still be written as normal `static inline` functions; the lhwit_family headers serve as reference implementations

- **`crumbs_register_reply_handler()`** (`src/crumbs.h`, `src/core/crumbs_core.c`)
  - New per-opcode reply dispatch for peripheral GET ops — symmetric counterpart to `crumbs_register_handler()` for SET ops
  - New typedef `crumbs_reply_fn`: `void (*)(crumbs_context_t*, crumbs_message_t*, void*)` — same shape as `crumbs_handler_fn` but for reply builders
  - `crumbs_peripheral_build_reply()` updated to check the reply handler table first; falls through to `on_request` callback if no matching handler is registered (fully backward-compatible)
  - Reply handler table added to `crumbs_context_s` using the same `CRUMBS_MAX_HANDLERS`-sized parallel arrays as the SET handler table
  - `crumbs_init()` updated to zero `reply_handler_count`
  - `test_reply_handler.c` added: 12 tests covering registration, dispatch, fall-through, priority, overwrite, unregister, table-full, and user_data forwarding

### Added (continued)

- **`CMakePresets.json`** — three configure/build/test presets for the root project
  - `default`: Debug build, `build/`, tests + examples on, Linux HAL off
  - `release`: Release build, `build-release/`, same flags
  - `linux`: Debug build with `CRUMBS_ENABLE_LINUX_HAL=ON`, `build-linux/`
  - Enables `cmake --preset default` / `cmake --build --preset default` / `ctest --preset default` without specifying `-B` or `-C`

### Changed (continued)

- **`lhwit_family` peripheral examples converted to `crumbs_register_reply_handler()`**
  - `led/src/main.cpp`: `on_request` switch replaced with three static reply handler functions (`reply_handler_version`, `reply_handler_get_state`, `reply_handler_get_blink`) registered individually
  - `servo/src/main.cpp`: same pattern — three handlers (`reply_handler_version`, `reply_handler_get_pos`, `reply_handler_get_speed`)
  - `display/src/main.cpp`: two handlers (`reply_handler_version`, `reply_handler_get_value`); `Serial` debug output moved into the handler functions
  - `calculator/src/main.cpp`: three common GETs registered individually (`reply_handler_version`, `reply_handler_get_result`, `reply_handler_get_hist_meta`); the 12 `CALC_OP_GET_HIST_0..11` opcodes retained as an `on_request_hist` fallback to avoid exceeding `CRUMBS_MAX_HANDLERS` (4 SET + 15 GET = 19 > default limit of 16); inline comment explains the trade-off and illustrates the mixed-model pattern

### Fixed

- **`display/src/main.cpp` `on_request` default case** — missing `crumbs_msg_init` fallback added
  - Previously the `default:` branch only printed to Serial, leaving the reply struct uninitialised on any unknown opcode
  - Now calls `crumbs_msg_init(reply, DISPLAY_TYPE_ID, ctx->requested_opcode)` before logging, consistent with the led, servo, and calculator peripherals

- **Reply identity validation in all `_get_*` wrappers**
  - All 11 `_get_*` functions (across `led_ops.h`, `servo_ops.h`, `calculator_ops.h`, `display_ops.h`, `mock_ops.h`) now verify that `reply.type_id` and `reply.opcode` match the expected values before parsing
  - Returns `-1` immediately on any mismatch, preventing silent data corruption when a valid CRUMBS frame arrives from the wrong device type or address
  - For `calc_get_hist_entry`, the identity check precedes the `data_len < 16` check
  - Zero runtime cost on the happy path; two comparisons per GET on any error path

### Changed

- **`docs/create-a-family.md` updated to use `crumbs_device_t` and document macro usage**
  - All function signatures in Steps 3, 4, 6 converted from individual `(ctx, addr, write_fn, read_fn, delay_fn, io)` parameters to `const crumbs_device_t *dev`
  - New Step 7 showing `CRUMBS_DEFINE_GET_OP` / `CRUMBS_DEFINE_SEND_OP` applied to the thermometer running example; documents what the macros cover and what must still be written by hand

- **`docs/create-a-family.md` peripheral dispatch section added**
  - New "Peripheral implementation" section with SET handler table pattern, GET `on_request` pattern, and `default:` safe-fallback guidance
  - "Choosing the right mechanism" table clarifying when to use `crumbs_register_handler`, `on_request`, and `on_message`
  - SET/GET dispatch asymmetry acknowledged explicitly; `crumbs_register_reply_handler` noted as planned future fix
  - Checklist updated with three peripheral-side items

- **`hello_peripheral.ino` comment added** explaining that `on_message` is used for brevity only; points to `examples/families_usage/` for the handler-table pattern
  - Linux (Step 8) and Arduino (Step 9) usage examples updated to construct a `crumbs_device_t` and pass `&dev`
  - Identity check (`reply.type_id` + `reply.opcode`) added to the Step 6 `_get_*` example
  - `_query_*` functions marked `@internal` in Step 4; `@internal` rationale added to section intro
  - Checklist updated to include identity check and macro usage items

- **Example controllers updated to use `_get_*` wrappers** (`examples/families_usage/`)
  - `controller_manual/main.c`: replaced all manual `query + crumbs_linux_read_message` blocks with `_get_*` calls; removed now-unused `crumbs_message_t reply` declarations; added `get_blink` and `get_speed` commands
  - `controller_discovery/main.c`: same replacements; scan-phase version reads left unchanged

- **Two new unit tests added** (`tests/test_reply_flow.c`)
  - `test_controller_read_ok`: verifies `crumbs_controller_read` decodes a valid frame
  - `test_controller_read_short`: verifies `-1` is returned for undersized reads

- **`display_ops.h` aligned with all other lhwit_family ops headers** (`examples/families_usage/lhwit_family/display_ops.h`)
  - Added `display_send_set_number()`, `display_send_set_segments()`, `display_send_set_brightness()`, and `display_send_clear()` — direct-send wrappers matching the `led_send_*()` / `servo_send_*()` pattern used by every other ops header
  - The existing `display_build_*` functions are retained but the section header now documents them as low-level message builders for callers that need to inspect or modify a message before sending manually; `display_send_*` is the preferred interface for all standard usage
  - `controller_manual/main.c` and `controller_discovery/main.c` updated to call `display_send_*` directly; now-unused `crumbs_message_t msg` declaration removed from `cmd_display` in both files
  - `lhwit_family/README.md` usage example updated to the single-call `display_send_*` pattern

- **Removed `address` field from `crumbs_message_t`** (`src/crumbs_message.h`, `src/core/crumbs_core.c`)
  - The field was never serialized, never read by any example or handler, and carried no information not already available via `ctx->address` in every callback
  - `crumbs_peripheral_handle_receive` no longer writes `msg.address = ctx->address`
  - `test_handle_receive_sets_address` removed from `tests/test_peripheral_flow.c` (tested a write with no corresponding read)

- **`crumbs_linux_read_message` marked deprecated** (`src/crumbs_linux.h`)
  - Prefer `crumbs_controller_read(ctx, addr, &msg, crumbs_linux_read, io)` for
    portable code; `crumbs_linux_read_message` is retained for compatibility
  - Added explanatory comment at the one surviving call site in
    `controller_discovery/main.c` (raw bus scan before device handles exist)

- **`crumbs_context_size()` guard added to `hello_peripheral`**
  (`examples/core_usage/arduino/hello_peripheral/hello_peripheral.ino`)
  - Catches silent `CRUMBS_MAX_HANDLERS` mismatch between sketch and library
  - Halts with `FATAL: CRUMBS_MAX_HANDLERS mismatch!` on Serial if sizes diverge;
    zero cost on correctly configured projects

- **`crumbs_device_t` bound-device handle** (`src/crumbs.h`)
  - New POD struct `crumbs_device_t { ctx, addr, write_fn, read_fn, delay_fn, io }` that bundles all per-device transport state into one value
  - All five ops headers updated: every wrapper function now accepts `const crumbs_device_t *dev` instead of the previous explicit `(ctx, addr, write_fn, [read_fn, delay_fn,] io)` parameter list
    - `led_ops.h` — 3 send, 2 query (internal), 2 get
    - `servo_ops.h` — 3 send, 2 query (internal), 2 get
    - `calculator_ops.h` — 4 send, 3 query (internal), 3 get
    - `display_ops.h` — 4 send, 1 query (internal), 1 get (build/parse helpers unchanged)
    - `mock_ops.h` — 3 send, 3 query (internal), 3 get
  - Call sites reduced from 4–7 arguments to 1–3 (e.g. `led_send_set_all(dev, mask)`)

- **Example controllers redesigned around `crumbs_device_t`** (`examples/families_usage/`)
  - `device_info_t` now embeds `crumbs_device_t dev`; populated once at startup (manual) or once compat passes (discovery)
  - `resolve_device()` helper replaces the ~30-line `@addr`/index parsing block previously duplicated inside every `cmd_*` function (8 copies eliminated)
  - `find_device()` and `check_device_compat()` removed; their logic is unified in `resolve_device()`
  - All `cmd_*` signatures reduced to `(const crumbs_device_t *dev, const char *rest)`
  - Dispatch in `main()` calls `resolve_device` then passes `&d->dev` to the appropriate `cmd_*`

---

## [0.10.3] - Examples Improvements

### Added

- **Phase 1: Minimal Hello Examples**
  - `hello_peripheral` (33 lines) - Absolute minimal peripheral example
  - `hello_controller` (52 lines) - Minimal controller with send/request pattern
  - Enables 15-minute time-to-first-success for new users (down from 45+ minutes)
  - Both examples compile to <15% flash, <30% RAM on Arduino Nano

- **Phase 2: Basic Examples with Multi-Command Pattern**
  - `basic_peripheral` (72 lines) - Multi-command with state management (store/clear/query)
  - `basic_controller` (118 lines) - Key command interface (s/c/v/d) with two-step SET_REPLY pattern
  - 52% line reduction from previous simple_peripheral (149→72 lines)
  - Clean output with no F() macros or CRC spam

### Changed

- **Phase 2: Renamed Examples for Clarity**
  - `simple_controller` → `advanced_controller` with "Level 3: Production Patterns" marker
  - Kept `simple_peripheral` as diagnostics example (CRC monitoring)

- **Phase 3: Reduced Verbosity in Tier 2/3 Examples**
  - Removed F() macro spam across all handlers_usage examples
  - Removed per-operation Serial output from mock_controller/mock_peripheral
  - Removed arithmetic logging from calculator peripheral (kept div-by-zero error)
  - Removed LED state logging from led peripheral
  - ~50% reduction in Serial output while preserving all functionality

### Documentation

- **Phase 4: Clear Learning Progression**
  - Updated `examples/README.md` with Quick Start referencing hello examples
  - Added prerequisites to Tier 2 (handlers_usage) and Tier 3 (families_usage) READMEs
  - Fixed tier comparison tables (Tier 1: core_usage, Tier 2: handlers_usage, Tier 3: families_usage)
  - Updated `docs/getting-started.md` with examples progression as first Next Step
  - All documentation now reflects 4-level learning path: Hello → Basic → Diagnostics → Advanced

## [0.10.2] - Version Reply Helper

### Added

- **Version Reply Helper Function** (`crumbs_build_version_reply()`)
  - New helper in `crumbs_message_helpers.h` for building standard opcode 0x00 replies
  - Reduces boilerplate from 6 lines to 1 line in `on_request` callbacks
  - Enforces consistent version reply format: `[CRUMBS_VERSION:u16][major:u8][minor:u8][patch:u8]`
  - Includes comprehensive Doxygen documentation with usage examples

### Changed

- **All LHWIT Peripherals Updated**
  - Calculator, LED, Servo, and Display peripherals now use `crumbs_build_version_reply()`
  - Consistent version reporting across all reference implementations

### Documentation

- **developer-guide.md**: Added section on local development with PlatformIO symlinks
  - Documents `symlink://../../../../` pattern for testing local library changes
  - Explains relative path calculation and clean build workflow

---

## [0.10.1] - Linux Scan Improvements & Multi-Device Support

### Added

- **Linux Scan Wrappers with Error Suppression**
  - `crumbs_linux_scan_for_crumbs_with_types()`: Platform wrapper that suppresses expected I/O errors during scan
  - `crumbs_linux_scan_for_crumbs()`: Convenience wrapper (addresses only, no types)
  - Wrappers automatically call `lw_set_error_logging()` to eliminate scan noise
  - Clean abstraction: users no longer need to include `linux_wire.h` directly
  - Documentation in `crumbs_linux.h` explains automatic error suppression

### Changed

- **Multi-Device Architecture in LHWIT Controllers**
  - Both Manual and Discovery controllers now support multiple devices of the same type
  - Device selection pattern: `<type> <idx|@addr> <cmd> [args]`
    - Index-based: `led 0 set 255 128 0` (first LED found)
    - Address-based: `led @0x20 set 255 128 0` (LED at specific address)
  - Config format updated: `device_config_t[] = {{type_id, addr}, ...}`
  - Controllers maintain device arrays indexed by order discovered or configured

- **Peripheral Initialization Order Fix**
  - Fixed servo peripheral: `crumbs_arduino_init_peripheral()` now called BEFORE `crumbs_set_callbacks()`
  - Root cause: `crumbs_arduino_init_peripheral()` internally calls `crumbs_init()`, which was wiping callbacks
  - Pattern documented: always initialize peripheral context first, then set callbacks

- **Redundant Initialization Cleanup**
  - Removed redundant `crumbs_init()` calls in controllers
  - `crumbs_linux_init_controller()` already calls `crumbs_init()` internally
  - Applied to Manual Controller, Discovery Controller, and all Linux examples

### Examples

- **LHWIT Controllers Updated**
  - `controller_manual/`: Multi-device config with device selection by index or address
  - `controller_discovery/`: Uses new Linux scan wrapper, supports multiple devices
  - Both demonstrate robust device interaction with improved error handling

- **All Linux Examples Updated**
  - `core_usage/linux/simple_controller/`: Uses `crumbs_linux_scan_for_crumbs_with_types()`
  - `handlers_usage/linux/mock_controller/`: Uses `crumbs_linux_scan_for_crumbs_with_types()`
  - No longer include `linux_wire.h` directly

- **LHWIT Peripherals Fixed**
  - `servo/`: Fixed initialization order bug that prevented detection during scan
  - Verified: Both LED and Servo now detected correctly in hardware testing

### Documentation

- **controller_discovery/README.md**: Updated to reflect new Linux wrapper usage and multi-device support

---

## [0.10.0] - SET_REPLY Mechanism

### Added

- **SET_REPLY Command (0xFE)**: Library-handled opcode for reply staging
  - `CRUMBS_CMD_SET_REPLY` constant defined in `crumbs.h`
  - Library auto-intercepts 0xFE and stores target opcode
  - NOT dispatched to user handlers or `on_message` callbacks
  - Wire format: `[type_id][0xFE][0x01][target_opcode][CRC8]`

- **Requested Opcode Field** (`ctx->requested_opcode`)
  - New `uint8_t requested_opcode` field in `crumbs_context_s` (+1 byte)
  - Initialized to 0 in `crumbs_init()` (by convention: device info)
  - User's `on_request` callback switches on this value

- **Scan with Types** (`crumbs_controller_scan_for_crumbs_with_types()`)
  - Same as `crumbs_controller_scan_for_crumbs()` but returns `type_id` array
  - Enables device type discovery in a single scan
  - Optional `types` parameter (may be NULL)

- **New Tests**
  - `tests/test_set_reply.c`: Unit tests for SET_REPLY mechanism (8 tests)
  - `tests/test_reply_flow.c`: Integration tests for query flow (6 tests)
  - Added `scan_with_types` tests to `test_scan_fake.c`

- **Documentation**
  - `docs/versioning.md`: New document for opcode 0x00 convention
  - `docs/protocol.md`: Added Reserved Opcodes section
  - `docs/developer-guide.md`: Added SET_REPLY Pattern section
  - `docs/handler-guide.md`: Updated `on_request` example with case 0x00
  - `docs/examples.md`: Reorganized to reflect three-tier learning path

### Examples

- **Three-Tier Reorganization**: Examples restructured into progressive learning path
  - `examples/core_usage/`: Basic protocol learning (Tier 1)
  - `examples/handlers_usage/`: Production callback patterns (Tier 2)
  - `examples/families_usage/`: Real device families (Tier 3, planned)

- **Mock Handler Examples** (Type ID 0x10): Demonstrating handler registration and SET_REPLY
  - PlatformIO: `mock_peripheral/`, `mock_controller/` (Nano + ESP32)
  - Linux: `mock_controller/`
  - Shared `mock_ops.h` header with SET operations (ECHO, SET_HEARTBEAT, TOGGLE) and GET operations (GET_ECHO, GET_STATUS, GET_INFO)

- **LHWIT Family** (Low Hardware Implementation Test): Four-device reference family demonstrating interaction patterns
  - Peripherals (PlatformIO, Arduino Nano): Calculator (Type 0x03), LED Array (Type 0x01), Servo Controller (Type 0x02), Display (Type 0x04)
  - Controllers (Linux): Discovery Controller (scan-based), Manual Controller (config-based)
  - Canonical operation headers: `calculator_ops.h`, `led_ops.h`, `servo_ops.h`, `display_ops.h`, `lhwit_ops.h`
  - Comprehensive guide: `docs/lhwit-family.md` (hardware setup, wiring, testing procedures)
  - Demonstrates function-style (Calculator), state-query (LED), position-control (Servo), and display-control (Display) patterns

### Memory Impact

- +1 byte per `crumbs_context_t` (for `requested_opcode` field)

---

## [0.9.5] - Foundation Revision

### Added

- **Version Header** (`src/crumbs_version.h`): Runtime version query and conditional compilation
  - `CRUMBS_VERSION_MAJOR`, `CRUMBS_VERSION_MINOR`, `CRUMBS_VERSION_PATCH`
  - `CRUMBS_VERSION_STRING` - String representation ("0.9.5")
  - `CRUMBS_VERSION` - Integer version (905 = major*10000 + minor*100 + patch)

- **Platform Timing API**: Foundation for multi-frame timeout detection (v0.11.0)
  - `crumbs_platform_millis_fn` typedef in `crumbs_i2c.h`
  - `crumbs_arduino_millis()` - Arduino millisecond timer
  - `crumbs_linux_millis()` - Linux CLOCK_MONOTONIC millisecond timer
  - `CRUMBS_ELAPSED_MS(start, now)` - Wraparound-safe elapsed time calculation
  - `CRUMBS_TIMEOUT_EXPIRED(start, now, timeout_ms)` - Wraparound-safe timeout check

- **Platform Timing Documentation**: See `docs/developer-guide.md` for usage examples

### Changed

- **BREAKING**: Renamed `crumbs_msg.h` → `crumbs_message_helpers.h` for clarity
  - Eliminates confusion with `crumbs_message.h` (structure definition)
  - All includes and documentation updated

- **BREAKING**: Renamed `command_type` field → `opcode` in `crumbs_message_t`
  - Semantically correct terminology for protocol operations
  - Updated all references across codebase, examples, tests, and documentation

---

## [0.9.4] - Message Builder/Reader Helpers

### Added

- **Message Builder/Reader API** (`src/crumbs_message_helpers.h`): Zero-overhead inline helpers for structured payload construction and reading
  - `crumbs_msg_init(msg, type_id, opcode)`: Initialize a message with header fields
  - `crumbs_msg_add_u8/u16/u32()`: Append unsigned integers (little-endian)
  - `crumbs_msg_add_i8/i16/i32()`: Append signed integers (little-endian)
  - `crumbs_msg_add_float()`: Append 32-bit float (native byte order)
  - `crumbs_msg_add_bytes()`: Append raw byte arrays
  - `crumbs_msg_read_u8/u16/u32()`: Read unsigned integers from payload
  - `crumbs_msg_read_i8/i16/i32()`: Read signed integers from payload
  - `crumbs_msg_read_float()`: Read 32-bit float from payload
  - `crumbs_msg_read_bytes()`: Read raw byte arrays from payload
  - All functions return 0 on success, -1 on bounds overflow
  - Header-only design: `static inline` functions for zero call overhead

- **Contract Header Pattern**: Demonstrated in `examples/handlers_usage/mock_ops.h`
  - Shared header defining TYPE_ID, opcodes, and helper functions
  - Controller and peripheral both include the same contract
  - Demonstrates the "copy and customize" pattern for device families

- **Configurable Handler Table Size** (`CRUMBS_MAX_HANDLERS`):
  - Compile-time option to control handler dispatch table size
  - Default: 16 (good balance of RAM vs handler capacity)
  - Set lower values (e.g., 4 or 8) to reduce RAM on constrained devices
  - Set to 0 to disable handler dispatch entirely
  - Uses O(n) linear search (fast for typical handler counts)

### Documentation

- New documentation: `docs/message-helpers.md` — comprehensive guide to crumbs_message_helpers.h
- Updated `docs/api-reference.md` with message helper API
- Updated `docs/index.md` to reflect variable-length payload (was outdated)

### Notes

- This layer composes with the existing handler dispatch system (0.8.x)
- No breaking changes — all existing code continues to work
- Float encoding uses native byte order; document this if crossing architectures

## [0.8.x] - Command Handler Dispatch System v0

### Added

- **Command Handler Dispatch System**: Per-command-type handler registration for structured message processing
  - `crumbs_handler_fn` typedef: `void (*)(crumbs_context_t*, const crumbs_message_t* message, void* user_data)`
  - `crumbs_register_handler(ctx, opcode, fn, user_data)`: Register handler for a command type
  - `crumbs_unregister_handler(ctx, opcode)`: Clear handler for a command type
  - Handlers are invoked after `on_message` callback (if both are set)
  - O(n) dispatch via configurable handler table (default 16 entries)
- **Handler Examples**: See `examples/handlers_usage/` for mock device examples

## [0.7.x] - Variable-Length Payload

### Breaking Changes

This release introduces a **breaking change** to the CRUMBS wire format and C API.
All code using CRUMBS must be updated.

#### Wire Format

| Old Format (31 bytes fixed) | New Format (4–31 bytes variable) |
| --------------------------- | -------------------------------- |
| type_id (1)                 | type_id (1)                      |
| opcode (1)                  | opcode (1)                       |
| data (28) — 7 × float32     | data_len (1) — 0–27              |
| crc8 (1)                    | data (0–27) — raw bytes          |
|                             | crc8 (1)                         |

#### API Changes

| Old Constant/Field         | New Constant/Field                      |
| -------------------------- | --------------------------------------- |
| `CRUMBS_DATA_LENGTH` (7)   | `CRUMBS_MAX_PAYLOAD` (27)               |
| `CRUMBS_MESSAGE_SIZE` (31) | `CRUMBS_MESSAGE_MAX_SIZE` (31)          |
| `float data[7]`            | `uint8_t data_len` + `uint8_t data[27]` |

#### Migration Guide

1. **Update message construction:**

   ```c
   // Old
   msg.data[0] = 1.0f;
   msg.data[1] = 2.0f;

   // New — raw bytes; encode floats manually
   float val = 1.0f;
   msg.data_len = sizeof(float);
   memcpy(msg.data, &val, sizeof(float));
   ```

2. **Update message reading:**

   ```c
   // Old
   float val = msg.data[0];

   // New — decode from bytes
   float val;
   if (msg.data_len >= sizeof(float)) {
       memcpy(&val, msg.data, sizeof(float));
   }
   ```

3. **Update buffer size constants:**

   ```c
   // Old
   uint8_t buf[CRUMBS_MESSAGE_SIZE];

   // New
   uint8_t buf[CRUMBS_MESSAGE_MAX_SIZE];
   ```

4. **Note encoder return value:**
   - `crumbs_encode_message()` now returns the actual encoded length (4 + data_len), not a fixed size.

### Added

- Variable-length payload support (0–27 bytes per message)
- `data_len` field in `crumbs_message_t` for explicit payload size
- Raw byte payloads — application defines interpretation

### Changed

- Wire format now includes explicit `data_len` field
- CRC computed over header + actual payload bytes only
- Encoder returns variable length based on payload size
- All examples and documentation updated for byte API

### Removed

- Fixed float-based payload (`float data[7]`)
- `CRUMBS_DATA_LENGTH` and `CRUMBS_MESSAGE_SIZE` constants

---

## [0.6.x] - C API Rewrite & Platform Expansion (~November 2025)

Complete reboot of the library as a proper C99 project. The Arduino-sketch
prototype was replaced with a structured cross-platform library.

### Added

- **C99 library structure** with CMake build system, `src/core/`, `src/crc/`,
  `src/hal/arduino/`, `src/hal/linux/` source layout
- **Custom CRC8 nibble algorithm** (`src/crc/crc8_nibble.c/.h`) — replaces
  the AceCRC C++ dependency; `scripts/generate_crc8.py` regenerates the
  lookup tables from scratch
- **Linux HAL** (`src/hal/linux/crumbs_i2c_linux.c`) via `linux-wire`,
  enabling native Linux I²C without Arduino runtime
- **CRUMBS-aware I²C scanner** (`crumbs_controller_scan_for_crumbs()`)
  for device discovery on the bus
- **CMake install / `find_package(crumbs)`** support for out-of-tree projects
  (`cmake/crumbsConfig.cmake.in`, `GNUInstallDirs`)
- **PlatformIO** `library.json` and example project structure; registry
  publish and CI guidance
- **GitHub Actions CI** workflow: CMake build + CTest on Ubuntu and
  native-C example step; Doxygen doc-check step
- **CTest suite** bootstrapped: `test_encode_decode`, `test_scan_fake`,
  `test_crc_failure`
- `basic_peripheral_noncrumbs` sketch for compatibility testing with
  non-CRUMBS I²C devices

### Changed

- Rewritten from C++ Arduino sketches to C99 throughout; removed AceCRC
  and ACE namespace layers
- Examples split into `arduino/` and `linux/` subtrees under
  `examples/core_usage/`
- Source tree cleaned of legacy `src_old/` and `_reference/` directories
- `library.properties` updated to remove AceCRC dependency entry

---

## [Pre-release] — Arduino Prototype (2024-10 to 2025-11)

Not versioned. CRUMBS lived as a pair of Arduino sketches demonstrating
a minimal I²C message protocol before the C library existed.

### 2025-09 to 2025-11: Docs, planning, CRC research

- First documentation pass (index, getting-started, API reference)
- Architecture diagrams and revision planning added
- CRC-8 support researched and added to the Arduino sketch (untested due to
  hardware unavailable at the time)
- Float endianness serialization helpers (`memcpy`-based) added to examples

### 2024-10 to 2025-03: Initial prototype

- Fixed-width 32-byte CRUMBS frame: `[type_id:u8][opcode:u8][data:28 bytes][crc:u8]`
  — `data` was 7 × `float32` (little-endian via `memcpy`)
- Controller and peripheral Arduino sketch pair for the Nano; basic
  send/receive with an `on_message` callback
- CBOR serialization evaluated and removed — too heavy for Nano RAM
- Message trimmed from early experiments to 32-byte default I²C buffer size
- Terminology updated: `master`/`slave` → `controller`/`peripheral` (Mar 2025)
- TWI clock speed moved from a magic number to a `#define`

### Notes

- 5 V Arduino Nanos had I²C level-compatibility issues with 3.3 V I²C devices
  encountered in early hardware testing
- `on_message` callback pattern established here; carried forward unchanged
  into the C rewrite
