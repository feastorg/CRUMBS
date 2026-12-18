# Footprint

What CRUMBS costs in flash and RAM: the same minimal peripheral built with
and without it, on an ATmega328P (Arduino Nano) and an ESP32, with
PlatformIO. Each project links this checkout of CRUMBS, and the platforms are
pinned (Atmel AVR 5.3.0, Espressif 32 9.0.0), so a re-run on the same commit
gives the same bytes.

```bash
bench/footprint/run.sh                  # needs PlatformIO
PIO="path/to/pio" bench/footprint/run.sh
```

It writes `bench/records/<UTC date>/footprint-<commit>/`: `results.tsv` (one
row per build), `summary.md` (each CRUMBS sketch minus its baseline, and the
toolchain versions) and `logs/`.

## The two pairs

| Project | What it is |
| --- | --- |
| `b_wire_matched` | A bare-`Wire` peripheral: receives a frame into a 32-byte buffer and answers a read with four bytes. |
| `c_crumbs_matched` | The same peripheral on CRUMBS: init and one reply handler (the version reply), no `Serial`. |
| `c_crumbs_matched_h0` | As above with `CRUMBS_MAX_HANDLERS=0`; its handler registration then fails, so this is library code and context only. |
| `b_wire` | A bare-`Wire` peripheral that discards what it receives and answers one byte. |
| `c_crumbs`, `c_crumbs_h8`, `c_crumbs_h0` | CRUMBS with catch-all callbacks, at 16, 8 and 0 handlers. |
| `a_bare` | An empty sketch: the board's own floor. |

**The matched pair is CRUMBS's cost**: both sketches do the same job, so the
difference is what CRUMBS adds (decoding, the CRC, dispatch, the reply frame,
the context). At the default 16 handlers on an ATmega328P that is 1,354 B of
flash and 164 B of RAM (record `2026-12-18/footprint-f95e81f`). The baselines
matter: against the leaner `b_wire`, which holds no receive buffer, the same
library measures 1,242 B and 202 B.

**The history pair** (`b_wire`, `c_crumbs*`) is the pair measured since
v0.12.5. Pointing the projects' `lib_deps` at a `git archive` of an older tag
gives that version's figures, so the differences between versions show what
each one added.
