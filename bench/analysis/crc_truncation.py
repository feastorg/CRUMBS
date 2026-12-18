#!/usr/bin/env python3
"""Desk analysis: how often a truncated or bit-damaged CRUMBS reply passes the
controller's read checks (Linux i2c-dev read path).

Stdlib only, deterministic (fixed seeds). Run as: python3 -I crc_truncation.py
Writes crc_truncation.csv and crc_truncation.md next to this script.
Reads (never writes) the CRUMBS checkout this script sits in (REPO).
"""
import csv
import json
import os
import random
import re
import sys
import time
from itertools import combinations

OUT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(OUT, "..", ".."))
SEED = 130
N_SAMPLES = 100_000          # random payloads per (L, k), truncation sweep
N_BIT_FRAMES = 1_000         # random frames per L for length-byte-touching errors
MAX_SIZE = 31                # CRUMBS_MESSAGE_MAX_SIZE, src/crumbs_message.h:29
MAX_PAYLOAD = 27             # CRUMBS_MAX_PAYLOAD, src/crumbs_message.h:26
HDR = 3

# ---------------------------------------------------------------- CRC-8 ----
# Literal port of src/crc/crc8_nibble.c:25-43 (16-entry table, two nibble
# steps per byte), init 0x00 (crc8_nibble.h:75), finalize identity
# (crc8_nibble.h:98), and crumbs_crc8()'s len==0 -> 0 (crumbs_crc.c:18-21).
NIBBLE_TABLE = [0x00, 0x07, 0x0e, 0x09, 0x1c, 0x1b, 0x12, 0x15,
                0x38, 0x3f, 0x36, 0x31, 0x24, 0x23, 0x2a, 0x2d]


def crc8_nibble(data):
    crc = 0x00
    for b in data:
        idx = ((crc >> 4) ^ (b >> 4)) & 0x0F
        crc = (NIBBLE_TABLE[idx] ^ (crc << 4)) & 0xFF
        idx = ((crc >> 4) ^ b) & 0x0F
        crc = (NIBBLE_TABLE[idx] ^ (crc << 4)) & 0xFF
    return crc


def crc8_bitwise(data):
    """Reference CRC-8/SMBUS (poly 0x07, init 0, no reflection, xorout 0)."""
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


BYTE_TABLE = [crc8_nibble([i]) for i in range(256)]   # one-byte step: T[crc ^ b]


def crc8(data):
    crc = 0
    for b in data:
        crc = BYTE_TABLE[crc ^ b]
    return crc


# ------------------------------------------------------- decode model ------
def decode_message(buf):
    """crumbs_decode_message(), src/core/crumbs_core.c:350-447.
    Returns (rc, (type_id, opcode, payload)) with rc 0, -1 (structural), -2 (CRC)."""
    n = len(buf)
    if n < 4:                                   # :362
        return -1, None
    dl = buf[2]
    if dl > MAX_PAYLOAD:                        # :375
        return -1, None
    exp = HDR + dl + 1
    if n < exp or n > exp:                      # :388, :398
        return -1, None
    if crc8(buf[:HDR + dl]) != buf[HDR + dl]:   # :410-414
        return -2, None
    return 0, (buf[0], buf[1], bytes(buf[3:3 + dl]))


def frame_length(buf):
    """crumbs_frame_length(), crumbs_core.c:456-479."""
    if len(buf) < 4:                            # :460
        return None
    dl = buf[2]
    if dl > MAX_PAYLOAD:                        # :466
        return None
    d = HDR + dl + 1
    if len(buf) < d:                            # :472
        return None
    return d


def controller_read(buf):
    """crumbs_controller_read(), crumbs_core.c:524-563, given the n bytes the
    Linux read_fn returned (crumbs_i2c_linux.c:252-284 loops to len=31)."""
    if len(buf) < 4:                            # :544
        return -1, None
    fl = frame_length(buf)                      # :555
    if fl is None:
        return -1, None
    return decode_message(buf[:fl])             # :562


def read_expect(buf, exp_type, exp_op):
    """crumbs_controller_read_expect(), crumbs_core.c:565-588."""
    rc, m = controller_read(buf)
    if rc:
        return rc, m
    if m[1] != exp_op or (exp_type != 0 and m[0] != exp_type):   # :579-580
        return -7, m
    return 0, m


def ack_valid(rec):
    """ack_valid(), crumbs_core.c:594-607."""
    counter, op, status, reason = rec
    if status == 0:
        return counter == 0 and op == 0 and reason == 0
    return status in (1, 2, 3)


def ack_decode(m):
    """crumbs_ack_decode(), crumbs_core.c:609-630."""
    if m[1] != 0xFD or len(m[2]) < 4:
        return -7
    return 0 if ack_valid(tuple(m[2][:4])) else -7


def encode(type_id, opcode, payload):
    """crumbs_encode_message(), crumbs_core.c:303-343."""
    f = bytes([type_id, opcode, len(payload)]) + bytes(payload)
    return f + bytes([crc8(f)])


# ---------------------------------------------------------- verification ---
def verify(log):
    with open(os.path.join(REPO, "tests/golden_vectors/vectors.json")) as fh:
        vec = json.load(fh)
    ok = True
    check = crc8_nibble(b"123456789")
    log.append(f"check value crc8('123456789') = 0x{check:02X} (protocol.md:48 says 0xF4)")
    ok &= check == 0xF4
    for i in range(256):
        ok &= crc8_nibble([i]) == crc8_bitwise([i])
    rnd = random.Random(1)
    for _ in range(2000):
        d = rnd.randbytes(rnd.randrange(0, 31))
        ok &= crc8_nibble(d) == crc8_bitwise(d) == crc8(d)
    log.append("nibble port == bitwise CRC-8/SMBUS == byte table on 2000 random buffers and all 1-byte inputs: "
               + str(ok))
    n_crc = sum(crc8_nibble(bytes.fromhex(v["input"])) == v["crc"] for v in vec["crc8"])
    log.append(f"vectors.json crc8: {n_crc}/{len(vec['crc8'])} match")
    ok &= n_crc == len(vec["crc8"])
    n_enc = sum(encode(v["type_id"], v["opcode"], bytes.fromhex(v["data"])).hex() == v["frame"]
                for v in vec["encode"])
    log.append(f"vectors.json encode: {n_enc}/{len(vec['encode'])} frames match")
    ok &= n_enc == len(vec["encode"])
    n_dec = 0
    for v in vec["decode"]:
        rc, m = decode_message(bytes.fromhex(v["buffer"]))
        good = rc == v["result"]
        if good and rc == 0:
            good = m == (v["type_id"], v["opcode"], bytes.fromhex(v["data"]))
        n_dec += good
    log.append(f"vectors.json decode: {n_dec}/{len(vec['decode'])} results (rc and fields) match")
    ok &= n_dec == len(vec["decode"])
    n_fl = sum(frame_length(bytes.fromhex(v["buffer"])) == v["frame_length"] for v in vec["frame_length"])
    log.append(f"vectors.json frame_length: {n_fl}/{len(vec['frame_length'])} match")
    ok &= n_fl == len(vec["frame_length"])
    for v in vec["crc8"][:3] + vec["crc8"][10:11]:
        log.append(f"  e.g. crc8({v['input'] or '<empty>'}) = 0x{crc8_nibble(bytes.fromhex(v['input'])):02X}"
                   f", vector 0x{v['crc']:02X}")
    with open(os.path.join(REPO, "tests/test_padded_read.c")) as fh:
        src = fh.read()
    body = re.search(r"k_bench_reply\[CRUMBS_MESSAGE_MAX_SIZE\]\s*=\s*\{(.*?)\};", src, re.S).group(1)
    bench = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", body))
    rc, m = controller_read(bench)
    log.append(f"captured padded read (test_padded_read.c:24-27, {len(bench)} bytes): controller_read rc={rc}, "
               f"type=0x{m[0]:02X} op=0x{m[1]:02X} payload={m[2].hex()} "
               f"crc8(frame[:8])=0x{crc8_nibble(bench[:8]):02X} vs byte 0x{bench[8]:02X}")
    ok &= rc == 0 and bench[8] == 0xE3 == crc8_nibble(bench[:8])
    rc2, _ = decode_message(bench)
    log.append(f"  untrimmed 31-byte decode rc={rc2} (test expects -1, test_padded_read.c:130)")
    ok &= rc2 == -1
    if not ok:
        print("\n".join(log))
        sys.exit("verification FAILED")
    return bench


# -------------------------------------------------------- truncation -------
def fill_tables():
    """G[f][m][r]: CRC register after feeding m fill bytes f starting from r."""
    G = {}
    for f in (0xFF, 0x00):
        rows = [list(range(256))]
        for _ in range(MAX_SIZE):
            prev = rows[-1]
            rows.append([BYTE_TABLE[prev[r] ^ f] for r in range(256)])
        G[f] = rows
    return G


def truncated(frame, k, fill):
    return bytes(frame[:k]) + bytes([fill]) * (MAX_SIZE - k)


def classify_trunc(frame, k, fill, exp_type, exp_op):
    """Full-path outcome of one truncated read: (decodes, passes read_expect,
    keeps the true data_len, same message)."""
    buf = truncated(frame, k, fill)
    rc, m = controller_read(buf)
    if rc:
        return 0, 0, 0, 0
    rc2, _ = read_expect(buf, exp_type, exp_op)
    true = (frame[0], frame[1], bytes(frame[3:-1]))
    return 1, int(rc2 == 0), int(len(m[2]) == frame[2]), int(m == true)


def sweep_random(G, rows, md):
    """Random payloads, fixed header type 0x01 opcode 0x80 (a GET by the
    protocol.md:339-340 convention), read with read_expect(0x01, 0x80)."""
    T, OP = 0x01, 0x80
    det = []
    xcheck_bad = 0
    for L in range(MAX_PAYLOAD + 1):
        rnd = random.Random(SEED * 1000 + L)
        flen = 4 + L
        span = HDR + L
        hdr_reg = crc8(bytes([T, OP, L]))
        # counters[f][k] = [pass, same]
        cnt = {f: [[0, 0] for _ in range(flen)] for f in (0xFF, 0x00)}
        blob = rnd.randbytes(N_SAMPLES * L) if L else b""
        GF, G0 = G[0xFF], G[0x00]
        for s in range(N_SAMPLES):
            pay = blob[s * L:(s + 1) * L]
            regs = [0, BYTE_TABLE[T], BYTE_TABLE[BYTE_TABLE[T] ^ OP], hdr_reg]
            r = hdr_reg
            for b in pay:
                r = BYTE_TABLE[r ^ b]
                regs.append(r)
            crc = r
            # same-message suffix: tail_ff[k] true when frame[k:] all equal fill
            frame_tail = pay + bytes([crc])
            all_ff = all_00 = True
            for k in range(flen - 1, HDR - 1, -1):
                byte = frame_tail[k - HDR]
                all_ff = all_ff and byte == 0xFF
                all_00 = all_00 and byte == 0x00
                m = span - k
                if GF[m][regs[k]] == 0xFF:
                    c = cnt[0xFF][k]
                    c[0] += 1
                    c[1] += all_ff
                if regs[k] == 0:          # zeros fill: G0[m][r]==0 iff r==0
                    c = cnt[0x00][k]
                    c[0] += 1
                    c[1] += all_00
            # cross-check the fast path on the first 300 samples per L
            if s < 300:
                frame = bytes([T, OP, L]) + pay + bytes([crc])
                for f in (0xFF, 0x00):
                    for k in range(HDR, flen):
                        fast = int((GF[span - k][regs[k]] == 0xFF) if f == 0xFF else (regs[k] == 0))
                        xcheck_bad += fast != classify_trunc(frame, k, f, T, OP)[0]
        for f in (0xFF, 0x00):
            for k in range(flen):
                if k < HDR:
                    # header cut: the payload is gone, outcome fixed by the header
                    frame = bytes([T, OP, L]) + bytes(L) + bytes([0])
                    d, e, ln, same = classify_trunc(frame, k, f, T, OP)
                    n, p, sm = N_SAMPLES, d * N_SAMPLES, 0
                    pe, pl = e * N_SAMPLES, ln * N_SAMPLES
                    determ = "always" if d else "never"
                else:
                    p, sm = cnt[f][k]
                    n = N_SAMPLES
                    pe, pl = p, p      # k>=3 keeps type, opcode and data_len
                    determ = ""
                    if k == HDR:
                        # nothing random left before the fill: fixed by header
                        determ = "always" if p == n else ("never" if p == 0 else "MIXED?")
                rows.append(dict(analysis="truncation", case="random_payload_hdr01_80", fill=f"0x{f:02X}",
                                 L=L, k=k, samples=n, pass_decode=p, pass_expect=pe, pass_len=pl,
                                 pass_same=sm, pass_diff=p - sm, rate=p / n, deterministic=determ))
                if determ and determ != "never":
                    det.append((L, k, f, determ))
    md["xcheck_bad"] = xcheck_bad
    md["det_random"] = det


def header_sweep(rows, md):
    """k <= 3 with an arbitrary header: exhaustive over all 65536 (type, opcode)."""
    out = {}
    for L in range(MAX_PAYLOAD + 1):
        for f in (0xFF, 0x00):
            for k in range(0, 4):
                if k > 3 + L:
                    continue
                passes = 0
                for t in range(256):
                    for op in range(256):
                        frame = encode(t, op, bytes(L))   # payload irrelevant: k<=3 erases it
                        rc, _ = controller_read(truncated(frame, k, f))
                        passes += rc == 0
                out[(L, f, k)] = passes
                rows.append(dict(analysis="truncation_headers", case="all_type_opcode", fill=f"0x{f:02X}",
                                 L=L, k=k, samples=65536, pass_decode=passes, pass_expect="", pass_len="",
                                 pass_same="", pass_diff="", rate=passes / 65536, deterministic="per header"))
    md["hdr"] = out


def fixed_replies(bench, rows, md):
    """Fixed version replies: the bench capture and this build's builder."""
    cases = {
        "version_bench_capture": bench[:9],                       # test_padded_read.c:24-27
        # crumbs_build_version_reply(type 0x01, 1, 0, 0): CRUMBS_VERSION 1800
        # (crumbs_version.h:13) LE, then 1.0.0 (crumbs_message_helpers.h:414-435)
        "version_build_1800_t01_v100": encode(0x01, 0x00, bytes([1800 & 0xFF, 1800 >> 8, 1, 0, 0])),
    }
    res = {}
    for name, frame in cases.items():
        for f in (0xFF, 0x00):
            for k in range(len(frame)):
                d, e, ln, same = classify_trunc(frame, k, f, 0x00, 0x00)
                buf = truncated(frame, k, f)
                rc, m = controller_read(buf)
                vdec = int(rc == 0 and m[1] == 0x00 and len(m[2]) >= 5)   # crumbs_version_decode :638
                res[(name, f, k)] = (d, e, vdec, same, m)
                rows.append(dict(analysis="truncation", case=name, fill=f"0x{f:02X}", L=frame[2], k=k,
                                 samples=1, pass_decode=d, pass_expect=e, pass_len=ln, pass_same=same,
                                 pass_diff=d - same, rate=d, deterministic="always" if d else "never"))
    # the same builder over every type_id 0..255 (module 1.0.0)
    sweep = {}
    for f in (0xFF, 0x00):
        for k in range(9):
            p = 0
            for t in range(256):
                frame = encode(t, 0x00, bytes([0x08, 0x07, 1, 0, 0]))
                p += controller_read(truncated(frame, k, f))[0] == 0
            sweep[(f, k)] = p
            rows.append(dict(analysis="truncation", case="version_build_1800_all_types_v100", fill=f"0x{f:02X}",
                             L=5, k=k, samples=256, pass_decode=p, pass_expect="", pass_len="", pass_same="",
                             pass_diff="", rate=p / 256, deterministic="per type_id"))
    md["fixed"] = res
    md["fixed_cases"] = cases
    md["ver_sweep"] = sweep


def ack_replies(rows, md):
    """GET_ACK replies (crumbs_core.c:1013-1024): random valid records, read
    through read_expect(ANY, 0xFD) and crumbs_ack_decode()."""
    rnd = random.Random(SEED + 7)
    n = N_SAMPLES
    res = {}
    for f in (0xFF, 0x00):
        for k in range(8):
            res[(f, k)] = [0, 0, 0, 0]   # decode, expect, ack_decode, ack_decode & different record
    for _ in range(n):
        status = rnd.choice((1, 2, 3))
        reason = 0 if status == 1 else (rnd.randrange(256) if status == 2 else rnd.choice((1, 2)))
        rec = bytes([rnd.randrange(256), rnd.randrange(256), status, reason])
        frame = encode(0x01, 0xFD, rec)
        for f in (0xFF, 0x00):
            for k in range(8):
                buf = truncated(frame, k, f)
                rc, m = controller_read(buf)
                if rc:
                    continue
                c = res[(f, k)]
                c[0] += 1
                rc2, _ = read_expect(buf, 0x00, 0xFD)
                if rc2:
                    continue
                c[1] += 1
                if ack_decode(m) == 0:
                    c[2] += 1
                    c[3] += m[2][:4] != rec
    for (f, k), c in res.items():
        rows.append(dict(analysis="truncation", case="get_ack_random_record", fill=f"0x{f:02X}", L=4, k=k,
                         samples=n, pass_decode=c[0], pass_expect=c[1], pass_len=c[2], pass_same=c[2] - c[3],
                         pass_diff=c[3], rate=c[2] / n, deterministic=""))
    md["ack"] = res


# -------------------------------------------------------- bit errors -------
def bit_errors(rows, md):
    """Error patterns over the transmitted frame bits, MSB first (I2C order).
    Pad after the frame is 0xFF and is not flipped.

    Patterns that leave byte 2 (data_len) alone keep the frame structure, and
    CRC-8 with init 0 / xorout 0 is linear, so such a pattern e is undetected
    iff crc8(e[:-1]) == e[-1], for every frame content: exhaustive.
    Patterns that touch data_len change which bytes are covered and where the
    CRC sits: sampled over N_BIT_FRAMES random frames per L, exact path."""
    summary = {}
    for L in range(MAX_PAYLOAD + 1):
        n = 4 + L
        nb = 8 * n
        len_bits = set(range(16, 24))

        def pat(bits):
            e = bytearray(n)
            for b in bits:
                e[b // 8] |= 0x80 >> (b % 8)
            return e

        def undetected_linear(bits):
            e = pat(bits)
            return crc8(e[:-1]) == e[-1]

        classes = {"1bit": [], "2bit": [], "burst<=8": []}
        for b in range(nb):
            classes["1bit"].append((b,))
        for a, b in combinations(range(nb), 2):
            classes["2bit"].append((a, b))
        bursts = set()
        for span in range(1, 9):
            for s in range(0, nb - span + 1):
                if span == 1:
                    bursts.add((s,))
                    continue
                inner = span - 2
                for mask in range(1 << inner):
                    bits = [s, s + span - 1] + [s + 1 + i for i in range(inner) if mask >> i & 1]
                    bursts.add(tuple(sorted(bits)))
        classes["burst<=8"] = sorted(bursts)

        rnd = random.Random(SEED * 7 + L)
        frames = []
        for _ in range(N_BIT_FRAMES):
            frames.append(encode(rnd.randrange(256), rnd.randrange(256), rnd.randbytes(L)))
        for cname, pats in classes.items():
            lin = [p for p in pats if not (set(p) & len_bits)]
            lenp = [p for p in pats if set(p) & len_bits]
            und_lin = sum(undetected_linear(p) for p in lin)
            # length-byte patterns: exact controller_read on padded buffers
            und_len = 0
            tot_len = 0
            for fr in frames:
                base = bytearray(fr) + bytearray([0xFF]) * (MAX_SIZE - n)
                for p in lenp:
                    buf = bytearray(base)
                    for b in p:
                        buf[b // 8] ^= 0x80 >> (b % 8)
                    tot_len += 1
                    und_len += controller_read(bytes(buf))[0] == 0
            rows.append(dict(analysis="biterror", case=cname + "_not_len_byte", fill="0xFF pad", L=L, k="",
                             samples=len(lin), pass_decode=und_lin, pass_expect="", pass_len="", pass_same="",
                             pass_diff=und_lin, rate=(und_lin / len(lin)) if lin else 0.0,
                             deterministic="exhaustive, content-independent"))
            rows.append(dict(analysis="biterror", case=cname + "_touches_len_byte", fill="0xFF pad", L=L, k="",
                             samples=tot_len, pass_decode=und_len, pass_expect="", pass_len="", pass_same="",
                             pass_diff=und_len, rate=(und_len / tot_len) if tot_len else 0.0,
                             deterministic=f"sampled {N_BIT_FRAMES} frames x {len(lenp)} patterns"))
            summary[(L, cname)] = (len(lin), und_lin, tot_len, und_len, len(lenp))
    md["bits"] = summary
    md["len1"] = (sum(summary[(L, "1bit")][3] for L in range(28)), sum(summary[(L, "1bit")][2] for L in range(28)))
    md["lenb"] = (sum(summary[(L, "burst<=8")][3] for L in range(28)),
                  sum(summary[(L, "burst<=8")][2] for L in range(28)))


# ------------------------------------------------------------- report ------
def repo_head():
    """Commit of the CRUMBS checkout, read from .git without running git."""
    try:
        head = open(os.path.join(REPO, ".git/HEAD")).read().strip()
        if not head.startswith("ref: "):
            return head
        ref = head[5:]
        p = os.path.join(REPO, ".git", ref)
        if os.path.exists(p):
            return open(p).read().strip()
        for line in open(os.path.join(REPO, ".git/packed-refs")):
            if line.strip().endswith(ref):
                return line.split()[0]
    except OSError:
        pass
    return "unknown commit"


def pct(x):
    return f"{100 * x:.3f}%"


def write_md(md, log, runtime):
    hdr = md["hdr"]
    lines = []
    A = lines.append
    A("# Truncated and bit-damaged CRUMBS replies: what passes the controller's checks")
    A("")
    A(f"Generated by `crc_truncation.py` (stdlib Python, seed {SEED}, {N_SAMPLES} random payloads per (L, k)); "
      f"CRUMBS at {repo_head()}. "
      "Raw numbers: `crc_truncation.csv`.")
    A("")
    A("## Method")
    A("")
    A("- CRC-8: a literal port of the pycrc nibble table, `src/crc/crc8_nibble.c:25-43`, init 0x00 "
      "(`crc8_nibble.h:75`), identity finalize (`crc8_nibble.h:98`), wrapped by `crumbs_crc8()` "
      "(`src/crc/crumbs_crc.c:16-28`). Parameters per `docs/protocol.md:39-53` (CRC-8/SMBUS).")
    A("- Verification of the port:")
    for l in log:
        A(f"  - {l}")
    A("- The read path modelled is `crumbs_controller_read()` on Linux: `read_fn` is `crumbs_linux_read()`, "
      "which loops until it has the requested 31 bytes (`src/hal/linux/crumbs_i2c_linux.c:252-284`), and the "
      "controller always asks for `CRUMBS_MESSAGE_MAX_SIZE` = 31 (`crumbs_core.c:542-543`, "
      "`crumbs_message.h:29`). A peripheral that stops driving leaves 0xFF (`tests/test_padded_read.c:5-8`, "
      "`protocol.md:99-102`); 0x00 models a line held low.")
    A("- A truncated reply is the true frame's first k bytes, then the fill byte up to 31 bytes, for "
      "k = 0 .. frame_len-1.")
    A("")
    A("## The checks a 31-byte read must pass (in order)")
    A("")
    A("1. `n >= 4` bytes returned (`crumbs_core.c:544`). On Linux n is 31 whenever the address ACKs.")
    A("2. `crumbs_frame_length()`: `buffer[2]` (data_len) <= 27 (`crumbs_core.c:466`) and n >= 4 + data_len "
      "(`:472`, always true for n = 31). The read is trimmed to 4 + data_len (`:555-562`), so **every byte "
      "after the declared frame is ignored**.")
    A("3. `crumbs_decode_message()` on the trimmed frame: length >= 4 (`:362`), data_len <= 27 (`:375`), exact "
      "length (`:388`, `:398`; cannot fail after the trim), then CRC: `crc8(buf[0 .. 2+data_len]) == "
      "buf[3+data_len]` (`:410-414`). Nothing else: no type or opcode check in decode.")
    A("4. Caller-side, not part of `crumbs_controller_read()`: `crumbs_controller_read_expect()` requires the "
      "opcode asked for and the type unless 0x00 (`:579-580`); generated getters then hand `data`/`data_len` to "
      "the family parser (`src/crumbs_ops.h:307-312`); `crumbs_version_decode()` needs opcode 0x00 and "
      "data_len >= 5 (`:638`); `crumbs_ack_decode()` needs opcode 0xFD, data_len >= 4 and a valid record "
      "(`:615-627`, `ack_valid` `:594-607`).")
    A("")
    A("Consequence: once k >= 3 the type, opcode and data_len bytes are the true ones, so checks 2 and 4 "
      "(opcode/type/length) cannot catch the truncation. The CRC byte is the only guard, and it sits at "
      "offset 3+L, inside the fill when k <= 3+L. A cut at k passes iff "
      "`crc8(true[0:k] + fill*(3+L-k)) == fill`.")
    A("")
    A("## Headline: truncation")
    A("")
    # aggregate random-payload rates
    rnd_rows = md["rows_trunc"]
    for f in ("0xFF", "0x00"):
        sub = [r for r in rnd_rows if r["fill"] == f and r["k"] >= 4]
        p = sum(r["pass_decode"] for r in sub)
        n = sum(r["samples"] for r in sub)
        diff = sum(r["pass_diff"] for r in sub)
        mx = max(sub, key=lambda r: r["rate"])
        mn = min(sub, key=lambda r: r["rate"])
        A(f"- Fill {f}, random payload, cut inside the payload or before the CRC (k >= 4, all L): "
          f"{p}/{n} = {pct(p / n)} pass (1/256 = 0.391%); {diff} of those decode to a message different from "
          f"the one sent. Per-(L,k) range {pct(mn['rate'])} (L={mn['L']},k={mn['k']}) to "
          f"{pct(mx['rate'])} (L={mx['L']},k={mx['k']}).")
    A("")
    A("Deterministic cases (no random byte survives the cut, so the header alone decides):")
    A("")
    A("- **Fill 0xFF, k = 0, 1, 2: never passes.** data_len reads 0xFF > 27 (`crumbs_core.c:466`). This is the "
      "all-0xFF silent-device case the tests pin (`test_padded_read.c:75-89`).")
    z0 = [hdr[(L, 0x00, 0)] for L in range(28)]
    z1 = [hdr[(L, 0x00, 1)] for L in range(28)]
    z2 = [hdr[(L, 0x00, 2)] for L in range(28)]
    A(f"- **Fill 0x00, k = 0: always passes** ({z0[0]}/65536 headers): the buffer reads `00 00 00 00`, a valid "
      "empty frame, type 0x00 opcode 0x00 (`crc8(00 00 00) = 0x00`; also the golden decode vector "
      "`00000000` -> 0). `read_expect` rejects it unless the expected opcode is 0x00 and the expected type is "
      "0x00 (any) or 0x00. That is exactly the version check in `ack_supported()` (`crumbs_core.c:756-757`); "
      "`crumbs_version_decode()` then rejects data_len < 5 (`:638`) and `ack_supported()` returns that "
      "REPLY_MISMATCH at once, without its retry (`:761-765`), so `send_confirmed` sends nothing. The "
      "scanners accept any opcode (`crumbs_core.c:1111-1126`), so a stuck-low SDA reads as a CRUMBS device of "
      "type 0x00.")
    A(f"- Fill 0x00, k = 1: passes for {z1[0]}/65536 headers (only type 0x00: the buffer is `t 00 00 00`). "
      f"k = 2: passes for {z2[0]}/65536 headers = 1/256 exactly (`t op 00 00`, crc8(t,op,0) = 0), and then "
      "decodes with the true opcode and data_len 0: it passes `read_expect` and reaches a parser with an empty "
      "payload.")
    k3ff = [hdr[(L, 0xFF, 3)] for L in range(28)]
    k3z = [hdr[(L, 0x00, 3)] for L in range(28)]
    A(f"- k = 3 (header intact, whole payload and CRC replaced): fixed by (type, opcode, L). Over all 65536 "
      f"headers the pass count per L is {min(k3ff)}-{max(k3ff)} for fill 0xFF and {min(k3z)}-{max(k3z)} for "
      "0x00, i.e. 1/256 of headers, but for a given device and opcode it is always or never.")
    det = [d for d in md["det_random"] if d[1] >= 1]
    if det:
        A("  For the swept header (type 0x01, opcode 0x80), besides the 0x00/k=0 case for every L, these "
          "(L, k, fill) always pass, for every payload: "
          + ", ".join(f"(L={L}, k={k}, 0x{f:02X})" for L, k, f, _ in det) + ".")
    else:
        A("  For the swept header (type 0x01, opcode 0x80) no 1 <= k <= 3 case passes, for any L or fill.")
    A("- k = frame_len - 1 (only the CRC byte lost): passes iff the true CRC already equals the fill byte. "
      "For random payloads that is 1/256; for a fixed reply it is always or never.")
    A("")
    A("### Fixed version replies")
    A("")
    for name, frame in md["fixed_cases"].items():
        A(f"- `{name}`, frame `{frame.hex(' ')}`:")
        for f in (0xFF, 0x00):
            passing = [k for k in range(len(frame)) if md["fixed"][(name, f, k)][0]]
            desc = []
            for k in passing:
                d, e, vdec, same, m = md["fixed"][(name, f, k)]
                desc.append(f"k={k} -> type 0x{m[0]:02X} op 0x{m[1]:02X} len {len(m[2])}"
                            f"{' (same message)' if same else ''}{', version_decode accepts' if vdec else ''}")
            A(f"  - fill 0x{f:02X}: passes at k = {passing if passing else 'none'}"
              + (f" ({'; '.join(desc)})" if desc else ""))
    vs = md["ver_sweep"]
    A(f"- Same builder over all 256 type_ids (CRUMBS_VERSION 1800, module 1.0.0): passing type_ids per k, "
      f"fill 0xFF: {[vs[(0xFF, k)] for k in range(9)]}; fill 0x00: {[vs[(0x00, k)] for k in range(9)]} "
      "(k = 0..8).")
    A("")
    A("### GET_ACK replies (8-byte frame, random valid record)")
    A("")
    A("| fill | k | decodes | + read_expect | + ack_decode | ...with a record different from the true one |")
    A("| --- | --- | --- | --- | --- | --- |")
    for f in (0xFF, 0x00):
        for k in range(8):
            c = md["ack"][(f, k)]
            A(f"| 0x{f:02X} | {k} | {c[0]} | {c[1]} | {c[2]} | {c[3]} |")
    A("")
    A(f"(of {N_SAMPLES} each). With 0xFF fill a cut at k <= 5 turns the status byte into 0xFF, which "
      "`ack_valid` rejects, so only a cut at k = 6 (reason lost) or k = 7 (CRC lost) can be accepted, at about "
      "1/256. With 0x00 fill a cut at k = 3 gives the all-zero `status none` record, which is valid; whether it "
      "passes the CRC depends only on the type_id.")
    A("")
    A("## Headline: bit errors (0xFF pad after the frame)")
    A("")
    A("| L | frame bytes | 1-bit undetected (not len / len byte) | 2-bit undetected, not len byte (exhaustive) | "
      "2-bit undetected, touching len byte (sampled) | burst<=8 undetected (not len / len byte) |")
    A("| --- | --- | --- | --- | --- | --- |")
    bits = md["bits"]
    for L in range(28):
        o1 = bits[(L, "1bit")]
        o2 = bits[(L, "2bit")]
        ob = bits[(L, "burst<=8")]
        A(f"| {L} | {L + 4} | {o1[1]}/{o1[0]} ; {o1[3]}/{o1[2]} | {o2[1]}/{o2[0]} | {o2[3]}/{o2[2]} "
          f"({pct(o2[3] / o2[2]) if o2[2] else '-'}) | {ob[1]}/{ob[0]} ; {ob[3]}/{ob[2]} |")
    first2 = next((L for L in range(28) if bits[(L, "2bit")][1]), None)
    A("")
    A("- Errors that leave data_len alone: every 1-bit error and every burst of up to 8 bits is detected, at "
      "every length. "
      + (f"2-bit errors are all detected up to L = {first2 - 1} (frame {first2 + 3} bytes); from L = {first2} "
         "(frame >= " f"{first2 + 4} bytes) some are not: the polynomial 0x07 = (x+1)(x^7+x^6+x^5+x^4+x^3+x^2+1) "
         "has a degree-7 primitive factor of period 127, so two flipped bits 127 bit-times apart are invisible."
         if first2 is not None else "2-bit errors are all detected at every length."))
    A("- Errors that hit data_len move the CRC position: a smaller data_len trims the frame early and reads a "
      "payload byte as the CRC; a larger one reads into the 0xFF pad. The check is then an 8-bit comparison "
      "the CRC's error-detection guarantees no longer cover: a new data_len above 27 is rejected, otherwise "
      "the outcome depends on the content or, when the read runs into the fixed pad, can be content-independent. "
      f"Summed over L, single-bit flips in data_len passed {md['len1'][0]}/{md['len1'][1]} times "
      f"({pct(md['len1'][0] / md['len1'][1])}); bursts of <= 8 bits touching data_len "
      f"{md['lenb'][0]}/{md['lenb'][1]} ({pct(md['lenb'][0] / md['lenb'][1])}). For 4-byte frames (L = 0) the "
      "bursts `00 00 05 60` and `00 00 03 30` (data_len 0 -> 5 or 3, CRC byte changed) pass for every sampled "
      "frame: the 2000 passes in that row are those two patterns times 1000 frames.")
    A("")
    A("## The issue #130 claim")
    A("")
    A("Claim: \"A reply cut short with a 0xFF tail passes the CRC-8 about one time in 256.\"")
    A("")
    A("Holds, with conditions:")
    A("")
    A("- It holds for a cut **after the header** (k >= 4, at least one true payload byte kept) when the reply "
      "content varies: the CRC register after the kept bytes is uniform, the rate is 1/256 within sampling "
      "error at every (L, k), and nearly every pass decodes to a message other than the one sent (the "
      "pass rate that is a *different* message is the same ~1/256). The header's type, opcode and data_len "
      "are intact, so `read_expect` and the getter's length check pass too: the corrupted reply reaches the "
      "application as a valid reply.")
    A("- It does **not** hold for a cut inside the header with 0xFF fill (k <= 2): never passes, by the data_len "
      "bound.")
    A("- For a **fixed** reply (a version reply, a constant status, a cut at k = 3) the rate is not 1/256 per "
      "read: for a given frame and cut point the outcome is deterministic, always or never. \"1/256\" is then "
      "the fraction of (frame, k) pairs that pass, not the chance on a retry: a reply that passes once passes "
      "every time it is cut at the same byte. The captured bench version reply passes at none of its 9 cut "
      "points with a 0xFF tail; the current builder's version reply passes, per cut point k = 3..8, for "
      f"{', '.join(str(md['ver_sweep'][(0xFF, k)]) for k in range(3, 9))} of the 256 type_ids.")
    A("- The 0x00 tail is worse at the front: a cut at k = 0 always decodes (`00 00 00 00`), and k = 2 hands an "
      "empty payload with the true opcode to the caller for 1 in 256 headers.")
    A("- The bench failure in `protocol.md:165-167` (\"correct up to some byte, then 0xFF\") is this case. If "
      "the cut position is spread over the frame, about 1 in 256 such reads of varying content is accepted; "
      "the 33/300 bad replies at 79 kHz (`protocol.md:161`) would then let through about 0.13 corrupt replies "
      "per 300 queries.")
    with open(os.path.join(OUT, "crc_truncation.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")


def main():
    t0 = time.time()
    log = []
    bench = verify(log)
    print("verification:")
    for l in log:
        print("  " + l)
    G = fill_tables()
    rows = []
    md = {}
    sweep_random(G, rows, md)
    print(f"truncation sweep done ({time.time() - t0:.0f} s); fast-path vs full-path disagreements: "
          f"{md['xcheck_bad']}")
    if md["xcheck_bad"]:
        sys.exit("fast path disagrees with the full decode path")
    md["rows_trunc"] = [r for r in rows if r["case"] == "random_payload_hdr01_80"]
    header_sweep(rows, md)
    fixed_replies(bench, rows, md)
    ack_replies(rows, md)
    print(f"header/fixed/ack sweeps done ({time.time() - t0:.0f} s)")
    bit_errors(rows, md)
    runtime = time.time() - t0
    with open(os.path.join(OUT, "crc_truncation.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    write_md(md, log, runtime)
    for f in ("0xFF", "0x00"):
        sub = [r for r in md["rows_trunc"] if r["fill"] == f and r["k"] >= 4]
        p = sum(r["pass_decode"] for r in sub)
        n = sum(r["samples"] for r in sub)
        print(f"fill {f}, k>=4: {p}/{n} = {p / n:.5f} (1/256 = {1 / 256:.5f})")
    print(f"runtime {runtime:.1f} s; wrote crc_truncation.csv, crc_truncation.md")


if __name__ == "__main__":
    main()
