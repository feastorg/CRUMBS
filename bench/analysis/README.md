# Analysis

Two desk analyses of CRUMBS's error handling, which need no bus: what the
controller's checks let through when a reply is cut short or damaged, and when
a confirmed SET's outcome can be trusted. They complement the bench, which
measures how often those things happen on a real bus.

Each is a standalone, deterministic Python script, standard library only, that
reads this repository and writes its report next to itself:

```bash
python3 -I crc_truncation.py   # about 2 min; writes crc_truncation.md and .csv
python3 -I ack_model.py        # under 1 min; writes ack_model.md
```

Re-running them on the same commit gives byte-identical reports. Each report
names the files and lines it modelled, and `crc_truncation.py` first checks its
CRC and decoder against `tests/golden_vectors/vectors.json` and the captured
padded read in `tests/test_padded_read.c`.

## Truncated and damaged replies (`crc_truncation.py`)

It models a 31-byte Linux controller read and the checks a buffer must pass
(`crumbs_controller_read()`, then the caller's identity and length checks), for
every payload length and every cut point, with the rest of the read filled with
`0xFF` (the target stopped driving) or `0x00` (a line stuck low).

- **A reply cut short after its header passes about 1 in 256 times** when the
  reply's content varies (0.392 % over 37.8 million cut replies, with `0xFF`
  fill), and most of those passes arrive as a different, valid message.
- **For a fixed reply the outcome is fixed:** a given frame cut at a given byte
  always passes or never does, so asking again does not help.
- **A cut inside the header with `0xFF` fill never passes:** the length byte
  reads `0xFF`, over the 27-byte limit.
- **A line stuck low reads as a valid empty frame** (`00 00 00 00`), so a scan
  reports it as a device of type `0x00`.
- **Bit errors that leave the length byte alone:** every single-bit error and
  every burst of up to 8 bits is caught at every length. Two-bit errors are all
  caught in frames of up to 15 bytes; in a 31-byte frame 113 of the 28,680
  two-bit errors outside the length byte pass. CRC-8/SMBUS's polynomial is
  (x+1) times a primitive degree-7 factor of period 127, so two flips 127 bits
  apart cancel. Counted over all 248 bits, as the polynomial alone predicts,
  that is 121 of 30,628; the analysis leaves out the 8 length bits, because a
  flip there moves where the receiver looks for the CRC.
- **Errors in the length byte** fall outside the CRC's guarantees: about 0.1 %
  of single flips there pass, and two specific bursts on a 4-byte frame always
  do.

## Confirmed-SET outcomes (`ack_model.py`)

A bounded, exhaustive model of `crumbs_controller_send_confirmed()` against a
peripheral's acknowledgement record. The environment can drop the command or
an acknowledgement read, restart the peripheral, send it frames from elsewhere
(the same opcode or another), or wrap its counter. Up to three such events per
confirmed SET, with `max_sends` 1 and 2: 901,992 runs. It reproduces every
outcome `tests/test_ack.c` pins.

The outcome is sound, and "not advanced" means the frame was not decoded,
when, between the baseline read and the last read after sending:

1. nothing else sends the peripheral a command with the same opcode (another
   controller, another thread, or this controller's own non-strict scan probe);
2. the peripheral does not restart into a record equal to the baseline;
3. fewer than 256 command frames are counted;
4. recording a frame and building the acknowledgement reply cannot
   interleave (true on AVR);
5. a handler that starts runs to completion.

"Applied" means the handler returned without refusing, not that the effect
happened. Within those assumptions the model found no false, duplicated or
wrongly attributed outcome. Outside them:

- **Another sender's frame with the same opcode** is taken for ours: a false
  "applied", or another frame's status reported as ours. One event is enough.
- **A restart that counts the record back to the baseline** reads as "not
  advanced" although the frame arrived; with `max_sends` above 1 the SET is
  then applied twice. One restart is enough when the baseline was the second
  identical SET since boot.
- **A counter that wraps** after 256 frames counted elsewhere does the same.

The other "cannot tell" cases (unknown, mismatch, a failed read) are returned
as such, and nothing is sent again.
