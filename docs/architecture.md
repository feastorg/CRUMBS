# Architecture

CRUMBS is a small C library that puts framed, CRC-checked messages on an I²C
bus between one controller and any number of peripherals. It owns framing,
validation and dispatch; the meaning of a message belongs to a *family* header
that both sides compile against. The wire format is in [protocol.md](protocol.md).

It is built to fit an ATmega328P beside real application code (no heap, one
static context, a 31-byte frame sized to the AVR `Wire` buffer), and its core
is plain C11 with no platform includes, so it is tested on the host and
compiled unchanged for Arduino and Linux. Deferred and rejected directions are
in [roadmap.md](roadmap.md).

## Layers

```mermaid
flowchart TB
    APP["application and<br/>family header:<br/>what each<br/>message means"]
    OPS["crumbs_ops.h:<br/>family identity,<br/>payload codecs,<br/>generated<br/>wrappers"]
    CORE["core: crumbs.h and<br/>crumbs_message_helpers.h<br/>encode, decode, dispatch,<br/>scan; plain C11"]
    subgraph HAL["HAL"]
        ARD["crumbs_arduino.h<br/>controller and peripheral"]
        LNX["crumbs_linux.h<br/>controller only"]
    end
    WIRE["Wire"]
    LW["linux-wire,<br/>i2c-dev"]

    APP --> OPS
    APP --> CORE
    OPS --> CORE
    CORE -- "through the write, read<br/>and delay function<br/>pointers it is given" --> HAL
    ARD -. "peripheral: the bus<br/>callbacks call receive<br/>and reply" .-> CORE
    ARD --> WIRE
    LNX --> LW
```

*Each arrow is a call. The core reaches the bus only through function pointers.*

| Layer | Files | Depends on |
| --- | --- | --- |
| Core | `src/core/crumbs_core.c`, `src/core/crumbs_i2c_helpers.c`, `src/crc/*`, headers `crumbs.h`, `crumbs_message.h`, `crumbs_message_helpers.h`, `crumbs_crc.h`, `crumbs_i2c.h`, `crumbs_ops.h`, `crumbs_version.h` | C11 only |
| Arduino HAL | `crumbs_arduino.h`, `src/hal/arduino/crumbs_i2c_arduino.cpp` | `Arduino.h`, `Wire.h` |
| Linux HAL | `crumbs_linux.h`, `src/hal/linux/crumbs_i2c_linux.c` | linux-wire ≥ 0.1.3 |

The core never calls a platform function. Bus access reaches it as function
pointers (`crumbs_i2c_write_fn`, `crumbs_i2c_read_fn`, `crumbs_delay_fn`, …
in `crumbs_i2c.h`) that the HAL supplies and the application passes in — or
bundles once in a `crumbs_device_t`. The Linux HAL is controller-only; the
Arduino HAL provides both roles. Both HAL source files are compiled by every
Arduino build; the Linux file reduces to stubs off Linux.

## Roles and contexts

A `crumbs_context_t` is initialised for exactly one role and the role gates
every entry point: the receive and reply functions refuse a controller context,
the send and read functions refuse a peripheral one. The struct is the same
for both; a controller uses only the role and the CRC statistics in it. On Arduino the HAL
keeps a single static pointer to the context it serves, so one sketch drives
one bus in one role.

### Peripheral: receiving

`crumbs_peripheral_handle_receive()` runs, in this order, and stops at the
first failure:

1. Decode the frame: structure, then CRC. Structural failures return `-1`; a
   CRC mismatch returns `-2` and increments the CRC error counter.
2. Type check: if the peripheral has declared a type and the frame carries a
   different non-zero type, return `CRUMBS_RX_TYPE_MISMATCH`.
3. SET_REPLY intercept: opcode `0xFE` stores `data[0]` as the requested opcode
   and returns `0` without reaching user code.
4. `on_message`, if set.
5. The first SET handler registered for the opcode, if any.

Steps 4 and 5 both run for an ordinary frame; `on_message` sees every
non-`0xFE` frame, a handler sees only its opcode.

Every frame that gets past step 1, except SET_REPLY, is counted for the
acknowledgement ([GET_ACK](protocol.md#get_ack-0xfd-the-set-acknowledgement)):
a frame stopped at step 2 is recorded as rejected for its type; otherwise it is
recorded as applied while steps 4 and 5 run, as refused if either calls
`crumbs_refuse()`, and as rejected if neither exists. The counter moves after
the status is written. The record is five bytes in the context.

```mermaid
flowchart TD
    S(["a write arrives:<br/>receive callback"]) --> B{{"frame<br/>decodes?"}}
    B -- no --> X1["return -1<br/>(-2 if the CRC<br/>is wrong)"]
    B -- yes --> C{{"type<br/>accepted?"}}
    C -- no --> X3["return<br/>CRUMBS_RX_TYPE_MISMATCH<br/>record: rejected,<br/>unless 0xFE"]
    C -- yes --> D{{"opcode<br/>is 0xFE?"}}
    D -- "yes: SET_REPLY" --> X4["store data[0]<br/>as the requested<br/>opcode; return 0"]
    D -- no --> E["record: applied,<br/>for now"]
    E --> F["run on_message<br/>and the handler"]
    F --> H{{"either<br/>exists?"}}
    H -- no --> I["record:<br/>rejected"]
    H -- yes --> J["stays applied;<br/>refused if<br/>crumbs_refuse()<br/>was called"]
    I --> K["counter + 1;<br/>return 0"]
    J --> K
```

*`crumbs_peripheral_handle_receive()`. "Record" is the acknowledgement
described above. A SET_REPLY with no payload stores nothing.*

### Peripheral: replying

`crumbs_peripheral_build_reply()` is called by the HAL when the controller
reads:

0. The acknowledgement, if the requested opcode is `0xFD` (GET_ACK); built by
   the library, so nothing below runs.
1. The reply handler registered for the requested opcode, if any.
2. Otherwise `on_request`, if set.
3. Otherwise nothing is written (`out_len = 0`; the AVR `Wire` core then
   sends a single `0x00` on its own).

Whatever the handler leaves in the reply message is encoded — including an
untouched, all-zero message, which goes out as the 4-byte frame `00 00 00 00`.

```mermaid
flowchart TD
    S(["a read arrives:<br/>request callback"]) --> B{{"requested<br/>opcode?"}}
    B -- "0xFD: GET_ACK" --> R1["library writes<br/>the ACK record"]
    B -- other --> C{{"reply handler<br/>registered?"}}
    C -- yes --> R2["handler fills<br/>the reply"]
    C -- no --> D{{"on_request<br/>set?"}}
    D -- yes --> R3["on_request<br/>fills the reply"]
    D -- no --> R4["nothing to send:<br/>out_len = 0"]
    R1 --> E["encode the<br/>reply frame,<br/>4 + data_len<br/>bytes"]
    R2 --> E
    R3 --> E
```

*`crumbs_peripheral_build_reply()`. The requested opcode is whatever the last SET_REPLY stored, `0x00` after
initialisation.*

On AVR both entry points run inside the TWI interrupt: reception once the
controller's write ends, reply construction while the controller's read is held
off by clock stretching. A transfer that addresses the peripheral while reception
is still running is stretched too; where that stretch starts differs by core
([protocol.md](protocol.md#when-the-reply-is-built)).

Keep handlers short and avoid anything that waits on another interrupt.

### Controller

`crumbs_controller_send()` encodes and calls the write function; its return is
the HAL's, passed through. `crumbs_controller_read()` reads 31 bytes, trims to
the header-declared length and decodes; `crumbs_controller_read_expect()` adds
the reply-identity check. The generated `_get_` wrappers chain SET_REPLY →
`delay_fn(CRUMBS_DEFAULT_QUERY_DELAY_US)` → read-expect → parse.
`crumbs_controller_read_ack()` is that chain for GET_ACK, retried up to
`CRUMBS_ACK_READ_ATTEMPTS` times; `crumbs_controller_send_confirmed()` checks
the opcode `0x00` version reply against `CRUMBS_ACK_MIN_VERSION`, reads it,
sends, reads it again, and re-sends only while all four acknowledgement
bytes equal the baseline and the status is not none, up to its bound.

```mermaid
sequenceDiagram
    participant App as Application
    participant Ops as led_get_state()
    participant Core as CRUMBS core
    participant HAL
    participant P as Peripheral
    App->>Ops: call
    Note over Ops,P: 1. Write: stage the opcode
    Ops->>Core: send SET_REPLY<br/>type 0x00, data[0] = opcode
    Core->>HAL: write_fn: 5 bytes
    HAL->>P: I2C write
    Note over P: receive callback:<br/>store the opcode
    Ops->>HAL: delay_fn: wait
    Note over Ops,P: 2. Read: fetch the reply
    Ops->>Core: read_expect(type, opcode)
    Core->>HAL: read_fn: 31 bytes
    HAL->>P: I2C read
    Note over P: request callback:<br/>build the reply<br/>(AVR: SCL held low)
    P-->>HAL: reply frame,<br/>then 0xFF padding
    HAL-->>Core: 31 bytes
    Note over Core: trim, decode,<br/>check opcode and type
    Core-->>Ops: the reply
    Ops->>Ops: parse_fn: unpack
    Ops-->>App: the result,<br/>or the first error
```

*A getter generated by `CRUMBS_DEFINE_GET_OP`, here the LED family's
`led_get_state()`. The wait is `CRUMBS_DEFAULT_QUERY_DELAY_US`. A failing step returns at once; nothing is
retried.*

![crumbs_controller_send_confirmed() as a sequence between the controller and the peripheral, time running down. Step 1: GET 0x00, the version; below CRUMBS_ACK_MIN_VERSION or under 5 bytes it returns CRUMBS_RX_REPLY_MISMATCH with nothing sent. Step 2: GET 0xFD, the ACK record, read as the baseline; if the read fails it returns its code with nothing sent. Then a loop of up to max_sends: step 3 sends the SET, its write result ignored, and the peripheral counts the frame (counter, opcode, status, reason); step 4 reads GET 0xFD again as after, and a failed read returns its code and never sends again; step 5 calls crumbs_ack_classify(before, after, opcode): not advanced, the frame was lost, sends again; applied, refused, rejected, mismatch or unknown is returned. If every send is lost it returns CRUMBS_SET_NOT_ADVANCED. Each GET writes a SET_REPLY frame, waits CRUMBS_DEFAULT_QUERY_DELAY_US and reads; steps 1, 2 and 4 make up to CRUMBS_ACK_READ_ATTEMPTS attempts, each staging again.](figures/confirmed-set.svg)

*`crumbs_controller_send_confirmed()`. "Too old" is a version below
`CRUMBS_ACK_MIN_VERSION`; "too short" is a payload under 5 bytes. If the
version reply or the baseline cannot be read, it returns that read's code with
nothing sent. The classification is
[GET_ACK](protocol.md#get_ack-0xfd-the-set-acknowledgement)'s.*

A generated C getter (`CRUMBS_DEFINE_GET_OP`) tries once. The Python
binding's `Controller.query` repeats the
whole GET when asking again can fix it; its reasons are in the
[binding's README](../bindings/python/README.md#what-it-does).

```mermaid
flowchart TD
    S(["Controller.query()"]) --> W["write SET_REPLY,<br/>wait 10 ms,<br/>read 31 bytes"]
    W --> R{{"what came<br/>back?"}}
    R -- "the reply asked for" --> OK["return it"]
    R -- "corrupt:<br/>FrameError" --> T{{"three attempts<br/>made?"}}
    R -- "same device,<br/>another opcode:<br/>ReplyMismatch" --> T
    R -- "no answer:<br/>ENXIO, EREMOTEIO,<br/>EIO, ETIMEDOUT,<br/>EAGAIN" --> T
    R -- "another type_id:<br/>ReplyMismatch" --> X["raise it<br/>at once"]
    R -- "any other<br/>OSError" --> X
    T -- no --> W
    T -- yes --> L["raise the<br/>last error"]
```

*`Controller.query()` in `crumbs_i2c`. Three is the default `query_attempts`;
"another type_id" applies only when `type_id=` names one.*

## The family contract

A family is one header shared by controller and peripheral firmware:

- a `type_id` and its opcodes, declared once with `CRUMBS_DEFINE_FAMILY`;
- one field list per payload layout, from which `CRUMBS_DEFINE_PAYLOAD`
  generates the struct, the wire size, and the `pack` and `unpack` both
  sides call;
- for the controller, one function per operation, generated with
  `CRUMBS_DEFINE_SEND_OP` / `CRUMBS_DEFINE_SEND_OP_0` / `CRUMBS_DEFINE_GET_OP`
  over a `crumbs_device_t` that binds context, address and bus functions.

![One family header, for example led_ops.h, holds three macros: CRUMBS_DEFINE_FAMILY (type ID and opcode list), CRUMBS_DEFINE_PAYLOAD (struct, field order, pack and unpack) and CRUMBS_DEFINE_SEND_OP, _SEND_OP_0 and _GET_OP (controller functions). The payload and controller functions are compiled into the controller firmware (Arduino or Linux C), which calls the generated send and get functions; the family and payload definitions are compiled into the peripheral firmware, which registers a handler per opcode and unpacks requests and packs replies. At run time the two exchange I2C frames: type_id, opcode, packed payload, CRC. Checked when either side compiles: the type ID is 0x01 to 0xFF; every opcode is 0x01 to 0xFF, not a reserved one, and distinct from the others; each payload's fields add up to its declared length, at most 27 bytes. Not checked: code that indexes data[] by hand instead of the codec, and two sides built from different revisions of the header, which the version reply (opcode 0x00) is for.](figures/family-contract.svg)

*One header, compiled into both sides. What the compiler checks is below.*

What the compiler enforces: the type is `0x01`–`0xFF`; every opcode is
`0x01`–`0xFF`, not `0xFD` or `0xFE`, and distinct from the others (a duplicate would
otherwise make one `crumbs_register_handler` call silently replace another);
each payload's field list sums to the length declared beside it and fits in
27 bytes; and two sides that go through the generated codec read and write
the same bytes. What it does not: which code paths go through the codec — a
handler that indexes `data[]` by hand compiles just as well — and agreement
between sides built from different revisions of the header, which is what
the opcode `0x00` version reply is for. By design a controller build
understands one family's vocabulary. It can still share
the physical bus with devices that are not CRUMBS at all — the `crumbs_i2c_dev_*`
helpers exist for talking raw registers to those, and the mixed-bus examples
run CRUMBS peripherals beside Bosch and Atlas Scientific sensors.
[create-a-family.md](create-a-family.md) walks through building one;
`examples/families_usage/lhwit_family/` is the reference.

## Where mistakes are caught

![Where CRUMBS catches each kind of mistake, in five stages from earlier and cheaper to fix to never. 1, compile time, crumbs_ops.h: type ID 0x01 to 0xFF; opcode in range, not reserved (0x00, 0xFD, 0xFE), no duplicates; payload fields add up to the declared length, at most 27 bytes; tests/compile_fail/ requires each case to fail with its message. 2, conformance, the test suites: C encoder and decoder against golden vectors; the Python binding against the same vectors, written by the C code; malformed and padded frames and the acknowledgement cases; this catches the two codecs drifting apart. 3, first contact, identity: the version reply (0x00) with the CRUMBS version and the module's own; read_expect() checks the reply's type and opcode are the ones asked for; a confirmed SET is refused below CRUMBS_ACK_MIN_VERSION. 4, every frame, run time: length at most 27 bytes; CRC-8 over the frame; a peripheral with a declared type rejects other types; no handler for the opcode, rejected; the handler refuses, refused; GET_ACK reports which of these happened. 5, never caught by CRUMBS: a field that keeps its width and changes its meaning; a handler that reads data[] by hand, not through the codec; CRC escapes, about 1 in 256 replies cut short after the header, two flips 127 bits apart in frames of 16 bytes or more, and some length-byte errors.](figures/error-stages.svg)

*The CRC escapes are measured in [bench/analysis](../bench/analysis/README.md).
What reaches stage 5 is the family's to document and the application's to
check.*

## Handler tables

Each peripheral context has two tables, SET handlers and reply handlers, of
`CRUMBS_MAX_HANDLERS` entries each (default 16), searched linearly. The
original design indexed a 256-entry table directly; on an ATmega328P that put
two 512-byte arrays in RAM for a device with four commands. A linear search
over 16 entries is noise beside the transaction that delivered the frame: the
smallest CRUMBS frame plus its address byte is 45 bit-times, 450 µs at 100 kHz.

Registering an opcode twice replaces the handler in place; registering with a
`NULL` function removes it. `CRUMBS_MAX_HANDLERS=0` compiles both tables out,
leaving `on_message` and `on_request` as the only dispatch.

**`CRUMBS_MAX_HANDLERS` sizes the context, so it must be identical in every
translation unit.** Arduino and PlatformIO compile the library separately from
the sketch; a `#define` in the sketch changes only the sketch's idea of the
struct, and the library then writes past the end of it. Set it with a build
flag (`build_flags = -DCRUMBS_MAX_HANDLERS=8`) and, on startup, check
`crumbs_context_size() == sizeof(crumbs_context_t)`, as `hello_peripheral` does.

![Two layouts of crumbs_context_t on one byte scale. The library, built with the default CRUMBS_MAX_HANDLERS of 16, is 183 bytes: fixed fields at 0 to 20, the SET handler table at 21 to 101, the reply handler table at 102 to 182. The sketch, with #define CRUMBS_MAX_HANDLERS 8, allocates 103 bytes: fixed fields at 0 to 20, SET handlers at 21 to 61, reply handlers at 62 to 102. Bytes 103 to 182 are not the context. With 8, the library's SET table and its reply count at byte 102 still fit in the sketch's 103 bytes, but registering a reply handler writes from byte 103 on, into whatever was placed after the context. With 7 or fewer the object ends before byte 102, so crumbs_init() already writes past it.](figures/max-handlers-mismatch.svg)

*`CRUMBS_MAX_HANDLERS` defined in the sketch only, on an ATmega328P (`offsetof` and `sizeof` under avr-gcc 7.3.0-atmel3.6.1-arduino7 with `-DCRUMBS_MAX_HANDLERS=16` and `=8`). The startup check catches it: `crumbs_context_size()` returns 183 and the sketch's `sizeof(crumbs_context_t)` is 103.*

## Memory

No allocation anywhere; every buffer is the caller's or on the stack.

`sizeof(crumbs_context_t)` by handler-table size, measured with each target's
compiler (ATmega328P: avr-gcc 7.3.0-atmel3.6.1-arduino7; Cortex-M0:
arm-none-eabi-gcc 14.2.1; x86-64: gcc 14.2.0):

| `CRUMBS_MAX_HANDLERS` | ATmega328P | Cortex-M0 | x86-64 |
| --- | --- | --- | --- |
| 16 (default) | 183 B | 324 B | 608 B |
| 8 | 103 B | 180 B | 336 B |
| 0 | 21 B | 32 B | 56 B |

`crumbs_message_t` is 31 bytes everywhere; `crumbs_device_t` is 11 bytes on
AVR. The receive and reply paths each keep one 31-byte frame and one message
on the stack.

Whole-program cost on an ATmega328P (Arduino Nano with PlatformIO, Atmel AVR
platform 5.3.0; an Uno built with `arduino-cli`, arduino:avr 1.8.8, gives the
same bytes; sketches and record in [`bench/footprint/`](../bench/footprint/README.md)):
the minimal CRUMBS peripheral — init plus one reply handler, no Serial — is
3420 B flash / 396 B RAM, against 2066 B / 232 B for the bare-`Wire` sketch of
the same shape. The library therefore costs about 1.35 KB of flash and 164 B of RAM
at the default table size, 148 B of flash and 5 B of RAM of it the SET
acknowledgement; with the tables compiled out the same sketch is
3022 B / 234 B (its handler registration then fails, so that figure is library
code and context only). The CRC is 112 B of flash and, on AVR, 16 B of RAM —
the 16-entry nibble table generated by pycrc is `const` without `PROGMEM`, so
avr-gcc copies it to RAM — chosen over the bit-serial and 256-entry variants
the generator can also produce.

## HAL contract

A HAL provides the bus functions the core's typedefs describe plus role
initialisation. What the two shipped HALs actually do differs in ways a
portable application should know:

| | Arduino | Linux |
| --- | --- | --- |
| Roles | controller and peripheral | controller only |
| Read of *n* bytes | `Wire.requestFrom`; `Wire` clamps *n* to `BUFFER_LENGTH` | `read()` on the i2c-dev fd via linux-wire |
| Repeated start (`write_then_read`) | `endTransmission(false)` + `requestFrom` | single `I2C_RDWR` ioctl |
| `timeout_us` | real poll deadline; `0` = return what is already buffered | stored by linux-wire, not enforced |
| Address scanner, strict | one-byte read | one-byte read; driver-owned address counts as present |
| Address scanner, non-strict | address-only write (`endTransmission`) | SMBus Quick Write via `lw_probe()`; `-2` if the adapter cannot |
| Scanner count | keeps counting past `max_found` | stops at `max_found` |
| Clock | `Wire.setClock(100 kHz)` on AVR only (`CRUMBS_DEFAULT_TWI_FREQ`) | adapter's |

Bytes beyond a reply frame read as `0xFF` on both; the core trims before
decoding.

## Discovery

The two probes are in [protocol.md](protocol.md#discovery). A controller that
knows its family's addresses should use
`crumbs_controller_scan_for_crumbs_candidates()` rather than a range sweep: a
full-range scan touches every device on the bus.

## Debug output

`CRUMBS_DEBUG` enables `CRUMBS_DBG()` in the core, routed through
`CRUMBS_DEBUG_PRINT(fmt, ...)`, which the application defines. On Arduino,
defining `CRUMBS_DEBUG` *without* `CRUMBS_DEBUG_PRINT` instead turns on the
HAL's own `Serial` tracing; defining both leaves only the core path. Neither
opens `Serial`.
