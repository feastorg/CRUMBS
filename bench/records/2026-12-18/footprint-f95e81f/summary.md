# Footprint at CRUMBS f95e81f

Sources: `bench/footprint/projects/`; every build's figures in `results.tsv`,
full output in `logs/`.

## CRUMBS's cost over a bare-Wire peripheral doing the same work

`c_crumbs_matched*` minus `b_wire_matched`: both receive a frame into a buffer
and answer a read; CRUMBS adds decoding, the CRC, dispatch and the reply frame.

| Board | `CRUMBS_MAX_HANDLERS` | Flash (B) | RAM (B) |
|---|---:|---:|---:|
| ATmega328P (Nano) | 0 | 956 | 2 |
| ATmega328P (Nano) | 16 (default) | 1,354 | 164 |
| ESP32 | 0 | 1,260 | 8 |
| ESP32 | 16 (default) | 1,532 | 304 |

With no handler table the matched sketch's handler registration fails, so the
0 row is library code and context only.

## History pair

`c_crumbs*` minus `b_wire`: a baseline that discards what it receives and
answers one byte. The same pair has been measured since v0.12.5, so its
deltas show what each version added.

| Board | `CRUMBS_MAX_HANDLERS` | Flash (B) | RAM (B) |
|---|---:|---:|---:|
| ATmega328P (Nano) | 0 | 1,070 | 40 |
| ATmega328P (Nano) | 8 | 1,240 | 122 |
| ATmega328P (Nano) | 16 (default) | 1,242 | 202 |
| ESP32 | 0 | 1,276 | 48 |
| ESP32 | 8 | 1,408 | 192 |
| ESP32 | 16 (default) | 1,408 | 336 |

Whole sketches and the controls:

| Board | Sketch | Flash (B) | RAM (B) |
|---|---|---:|---:|
| nanoatmega328new | `a_bare` | 444 of 30,720 | 9 of 2,048 |
| nanoatmega328new | `b_wire_matched` | 2,066 of 30,720 | 232 of 2,048 |
| nanoatmega328new | `c_crumbs_matched` | 3,420 of 30,720 | 396 of 2,048 |
| nanoatmega328new | `b_wire` | 2,024 of 30,720 | 195 of 2,048 |
| nanoatmega328new | `c_crumbs` | 3,266 of 30,720 | 397 of 2,048 |
| esp32dev | `a_bare` | 256,785 of 1,310,720 | 22,804 of 327,680 |
| esp32dev | `b_wire_matched` | 290,301 of 1,310,720 | 24,384 of 327,680 |
| esp32dev | `c_crumbs_matched` | 291,833 of 1,310,720 | 24,688 of 327,680 |
| esp32dev | `b_wire` | 290,233 of 1,310,720 | 24,352 of 327,680 |
| esp32dev | `c_crumbs` | 291,641 of 1,310,720 | 24,688 of 327,680 |

Toolchains:

- `nanoatmega328new`: PLATFORM: Atmel AVR (5.3.0) > Arduino Nano ATmega328 (New Bootloader); framework-arduino-avr @ 5.4.0; toolchain-atmelavr @ 1.70300.191015 (7.3.0)
- `esp32dev`: PLATFORM: Espressif 32 (9.0.0) > Espressif ESP32 Dev Module; framework-arduinoespressif32 @ 4.40000.0 (4.0.0); framework-arduinoespressif32-esp32-libs @ 4.0.0; toolchain-riscv32-esp @ 15.2.0+20251204; toolchain-xtensa-esp-elf @ 15.2.0+20251204
