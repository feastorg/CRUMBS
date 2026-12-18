#!/usr/bin/env python3
"""Bounded model of crumbs_controller_send_confirmed() against a peripheral's
GET_ACK record, with an adversarial environment. Stdlib only, deterministic.

Run as: python3 -I ack_model.py      Writes ack_model.md next to this script.

Every rule below is transcribed from this repository's
src/core/crumbs_core.c (line numbers in comments and in ack_model.md).
"""
import os
import time
from collections import Counter, defaultdict
from itertools import product

OUT = os.path.dirname(os.path.abspath(__file__))
MAX_EVENTS = 3

X, Y = 0x10, 0x11              # our SET opcode, another command opcode
NONE, APPLIED, REFUSED, REJECTED = 0, 1, 2, 3          # crumbs.h:127-130
REJECT_NO_HANDLER = 1                                   # crumbs.h:135
REFUSE_REASON = 7

# classify() / send_confirmed() results (crumbs.h:159-162, 205, 217)
R_APPLIED, R_REFUSED, R_REJECTED, R_NOT_ADV = "APPLIED", "REFUSED", "REJECTED", "NOT_ADVANCED"
R_MISMATCH, R_UNKNOWN = "ACK_MISMATCH", "ACK_UNKNOWN"
R_NO_VERSION, R_NO_BASELINE, R_READ_FAIL = "NO_VERSION(nothing sent)", "NO_BASELINE(nothing sent)", "POST_READ_FAIL"

BEHAVIOURS = {   # what the peripheral's code does with an X frame
    "applies": (APPLIED, 0),
    "refuses": (REFUSED, REFUSE_REASON),
    "no_handler": (REJECTED, REJECT_NO_HANDLER),
}
ALT = {"applies": (REFUSED, REFUSE_REASON), "refuses": (APPLIED, 0)}   # payload-dependent other outcome


# ------------------------------------------------------------ peripheral ---
class Peripheral:
    def __init__(self, rec, beh):
        self.rec = rec            # (counter, opcode, status, reason)
        self.beh = beh

    def reset(self):
        # crumbs_init(): crumbs_core.c:64-67 zero the record, status NONE
        self.rec = (0, 0, NONE, 0)

    def command(self, op, outcome=None):
        """A decoded command frame (not SET_REPLY), crumbs_core.c:929-978:
        opcode recorded, status provisional APPLIED, handler/on_message may
        refuse, REJECTED if nothing took it, then counter++ mod 256."""
        if outcome is None:
            outcome = BEHAVIOURS[self.beh] if op == X else (APPLIED, 0)
        c = (self.rec[0] + 1) & 0xFF
        self.rec = (c, op, outcome[0], outcome[1])
        return outcome


# ---------------------------------------------------------------- model ----
def classify(before, after, opcode):
    """crumbs_ack_classify(), crumbs_core.c:649-687 (records are always valid
    here: a real peripheral can only hold valid ones)."""
    if after[2] == NONE:                                      # :657
        return R_UNKNOWN
    if after[0] == before[0]:                                 # :663
        if after[1:] == before[1:]:                           # :665-668
            return R_NOT_ADV
        return R_UNKNOWN                                      # :672
    if after[1] != opcode:                                    # :674
        return R_MISMATCH
    return {APPLIED: R_APPLIED, REFUSED: R_REFUSED}.get(after[2], R_REJECTED)   # :678-686


def apply_actions(p, actions, truth):
    for a in actions:
        kind = a[0]
        if kind == "reset":
            p.reset()
        elif kind == "inj":
            _, op, alt = a
            outcome = ALT[p.beh] if alt else None
            p.command(op, outcome)
        elif kind == "batch":
            _, n, op = a
            for _ in range(n):
                p.command(op)


def run(init_rec, beh, max_sends, events):
    """events: frozenset of flags and tuples (point, idx, action). Returns
    (verdict, our_statuses, consumed_events)."""
    p = Peripheral(init_rec, beh)
    truth = []
    used = []
    flags = {e for e in events if isinstance(e, str)}
    inj = defaultdict(list)
    for e in events:
        if not isinstance(e, str):
            point, idx, action = e
            inj[point].append((idx, action))
    for k in inj:
        inj[k].sort()

    def fire(point):
        acts = [a for _, a in inj.get(point, [])]
        for i, a in inj.get(point, []):
            used.append((point, i, a))
        apply_actions(p, acts, truth)

    def flag(name):
        if name in flags:
            used.append(name)
            return True
        return False

    # ack_supported(): crumbs_core.c:737-771, :784-788
    if flag("version_fail"):
        return R_NO_VERSION, truth, used
    # baseline: :790-795
    if flag("baseline_fail"):
        return R_NO_BASELINE, truth, used
    before = p.rec
    for sent in range(max_sends):                           # :801
        fire(f"pre{sent + 1}")
        if not flag(f"drop{sent + 1}"):                     # :805 write, result ignored
            truth.append(p.command(X))
        fire(f"post{sent + 1}")
        if flag(f"readfail{sent + 1}"):                     # :808-814
            return R_READ_FAIL, truth, used
        after = p.rec
        v = classify(before, after, X)                      # :819
        if v != R_NOT_ADV:                                  # :820-823
            return v, truth, used
    return R_NOT_ADV, truth, used                           # :827


ACTIONS = [("reset",), ("inj", X, False), ("inj", X, True), ("inj", Y, False)] + \
          [("batch", n, op) for n in (255, 256, 257) for op in (X, Y)]


def event_items(max_sends):
    flags = ["version_fail", "baseline_fail"]
    for i in range(1, max_sends + 1):
        flags += [f"drop{i}", f"readfail{i}"]
    inj = [(f"{w}{i}", a) for i in range(1, max_sends + 1) for w in ("pre", "post") for a in ACTIONS]
    return flags, inj


def sequences(max_sends, beh):
    """All event sets of size <= MAX_EVENTS: flags at most once each, injected
    actions at a point form an ordered sequence."""
    flags, inj = event_items(max_sends)
    inj = [x for x in inj if not (x[1][0] == "inj" and x[1][2] and beh not in ALT)]
    items = [("F", f) for f in flags] + [("I", x) for x in inj]
    seen = set()
    for n in range(MAX_EVENTS + 1):
        for combo in product(range(len(items)), repeat=n):
            fl = [items[i][1] for i in combo if items[i][0] == "F"]
            if len(set(fl)) != len(fl):
                continue
            ev = set(fl)
            count = defaultdict(int)
            for i in combo:
                if items[i][0] == "I":
                    point, a = items[i][1]
                    ev.add((point, count[point], a))
                    count[point] += 1
            key = frozenset(ev)
            if key in seen:
                continue
            seen.add(key)
            yield key


def init_states(beh):
    nat = BEHAVIOURS[beh]
    out = {"fresh": (0, 0, NONE, 0)}
    for c in (1, 5, 255, 0):
        out[f"c{c}_X"] = (c, X) + nat
        out[f"c{c}_Y"] = (c, Y, APPLIED, 0)
    out.pop("c0_X")
    out.pop("c0_Y")
    out["c0wrapped_X"] = (0, X) + nat
    out["c0wrapped_Y"] = (0, Y, APPLIED, 0)
    if beh in ALT:
        out["c1_X_alt"] = (1, X) + ALT[beh]
    return out


# ------------------------------------------------------------ judgement ----
def judge(verdict, truth):
    """Problems: compare the controller's verdict with what the handler did."""
    probs = []
    ran = [s for s in truth if s[0] in (APPLIED, REFUSED)]   # handler executed
    applied = [s for s in truth if s[0] == APPLIED]
    if verdict in (R_APPLIED, R_REFUSED, R_REJECTED):
        want = {R_APPLIED: APPLIED, R_REFUSED: REFUSED, R_REJECTED: REJECTED}[verdict]
        if not truth:
            probs.append("FALSE_APPLIED" if verdict == R_APPLIED else "STATUS_FOR_LOST_FRAME")
        elif truth[-1][0] != want:
            probs.append("FALSE_APPLIED" if verdict == R_APPLIED and not applied else "WRONG_STATUS")
    if len(ran) >= 2:
        probs.append("DUPLICATE_EXECUTION")
    elif len(truth) >= 2:
        probs.append("DUPLICATE_DELIVERY")
    if verdict == R_NOT_ADV and truth:
        probs.append("FALSE_NOT_ADVANCED")
    if verdict == R_UNKNOWN:
        probs.append("ACK_UNKNOWN")
    if verdict == R_MISMATCH:
        probs.append("ACK_MISMATCH")
    if verdict == R_READ_FAIL:
        probs.append("POST_READ_FAIL")
    return probs


def ev_str(e):
    if isinstance(e, str):
        return e
    point, _, a = e
    if a[0] == "reset":
        s = "reset"
    elif a[0] == "inj":
        s = f"inj {'X' if a[1] == X else 'Y'}{'(other status)' if a[2] else ''}"
    else:
        s = f"{a[1]}x{'X' if a[2] == X else 'Y'}"
    return f"{point}:{s}"


def canon(used):
    """Order consumed events as they happen, for display."""
    order = {"version_fail": 0, "baseline_fail": 1}
    def key(e):
        if isinstance(e, str):
            if e in order:
                return (order[e], 0, 0)
            n = int(e[-1])
            return (10 * n + (3 if e.startswith("drop") else 6), 0, 0)
        point, idx, _ = e
        n = int(point[-1])
        return (10 * n + (2 if point.startswith("pre") else 4), idx, 0)
    return tuple(sorted(used, key=key))


def root_cause(prob, init_name, seq, truth, verdict):
    """Name the mechanism behind a minimal problem sequence."""
    s = " ".join(ev_str(e) for e in seq)
    has = lambda t: t in s
    if prob == "FALSE_APPLIED":
        if not truth:
            return "RC1a: ours lost, a same-opcode frame from elsewhere counted and applied"
        return "RC1b: ours refused/rejected, then a same-opcode frame from elsewhere applied"
    if prob in ("STATUS_FOR_LOST_FRAME",):
        return "RC1a: ours lost, a same-opcode frame from elsewhere counted; its status reported as ours"
    if prob == "WRONG_STATUS":
        return "RC1c: a later same-opcode frame with another status overwrites ours"
    if prob in ("DUPLICATE_EXECUTION", "DUPLICATE_DELIVERY", "FALSE_NOT_ADVANCED"):
        if has("reset"):
            return "RC2: restart, then the record counts back to exactly the baseline"
        if has("256x") or has("255x") or has("257x"):
            return "RC3: counter comes round (256 counted frames incl. ours) to exactly the baseline record"
        return "RC?: record returned to the baseline by other means"
    if prob == "ACK_UNKNOWN":
        if has("reset"):
            return "RC4b: restart after the baseline (status none, or same counter with another record)"
        if init_name == "fresh":
            return "RC4a: fresh baseline (status none) and our frame lost"
        return "RC4c: counter comes round to the baseline counter with a different record"
    if prob == "ACK_MISMATCH":
        return "RC5: another opcode counted after the baseline, last"
    if prob == "POST_READ_FAIL":
        return "RC6: post-send GET_ACK read fails all 3 attempts"
    return "?"


def main():
    t0 = time.time()
    results = []          # (max_sends, beh, init_name, seq, verdict, truth, probs)
    n_runs = 0
    for max_sends in (1, 2):
        for beh in BEHAVIOURS:
            inits = init_states(beh)
            seqs = list(sequences(max_sends, beh))
            for init_name, rec in inits.items():
                seen = set()
                for ev in seqs:
                    n_runs += 1
                    verdict, truth, used = run(rec, beh, max_sends, ev)
                    key = canon(used)
                    if key in seen:          # unconsumed events: same run as a shorter sequence
                        continue
                    seen.add(key)
                    results.append((max_sends, beh, init_name, key, verdict, tuple(truth),
                                    tuple(judge(verdict, truth))))
    t_enum = time.time() - t0

    # minimality: a sequence is minimal for a problem if removing any one event
    # removes that problem (same max_sends, behaviour, initial state)
    index = {(r[0], r[1], r[2], frozenset(r[3])): r for r in results}

    def sub_has(r, prob):
        evs = r[3]
        for i in range(len(evs)):
            sub = frozenset(evs[:i] + evs[i + 1:])
            rr = index.get((r[0], r[1], r[2], sub))
            if rr is None:
                # sub-sequence consumed fewer events; recompute directly
                inits = init_states(r[1])
                v, t, u = run(inits[r[2]], r[1], r[0], sub)
                if prob in judge(v, t):
                    return True
                continue
            if prob in rr[6]:
                return True
        return False

    per_prob = defaultdict(list)
    for r in results:
        for prob in r[6]:
            per_prob[prob].append(r)

    minimal = defaultdict(list)
    for prob, rs in per_prob.items():
        for r in rs:
            if not sub_has(r, prob):
                minimal[prob].append(r)

    causes = defaultdict(lambda: defaultdict(list))
    for prob, rs in minimal.items():
        for r in rs:
            rc = root_cause(prob, r[2], r[3], r[5], r[4])
            causes[prob][rc].append(r)

    verdicts = Counter((r[0], r[4]) for r in results)
    by_init = defaultdict(Counter)
    for prob in ("DUPLICATE_EXECUTION", "FALSE_NOT_ADVANCED", "FALSE_APPLIED"):
        for r in minimal.get(prob, []):
            by_init[prob][(r[2], len(r[3]))] += 1
    checks = self_checks()
    runtime = time.time() - t0

    # ------------------------------------------------------------ console --
    print(f"runs {n_runs}, distinct (max_sends, behaviour, init, consumed events) {len(results)}, "
          f"enumeration {t_enum:.1f} s, total {runtime:.1f} s")
    for ms in (1, 2):
        print(f"max_sends={ms}: " + ", ".join(f"{v} {c}" for (m, v), c in sorted(verdicts.items()) if m == ms))
    for prob in sorted(per_prob):
        print(f"{prob}: {len(per_prob[prob])} sequences, {len(minimal[prob])} minimal")
        for rc, rs in causes[prob].items():
            ex = min(rs, key=lambda r: (len(r[3]), r[0]))
            print(f"   [{len(rs)}] {rc}\n       e.g. max_sends={ex[0]} beh={ex[1]} init={ex[2]} "
                  f"events=[{', '.join(ev_str(e) for e in ex[3])}] -> {ex[4]}, our frames {list(ex[5])}")

    for c in checks:
        print("self-check: " + c)
    for prob, cnt in by_init.items():
        print(f"{prob} minimal runs by (baseline, events): " +
              ", ".join(f"{k[0]}/{k[1]}ev={v}" for k, v in sorted(cnt.items())))
    write_md(results, per_prob, minimal, causes, verdicts, n_runs, runtime, by_init, checks)


def self_checks():
    """The model must reproduce the outcomes tests/test_ack.c pins for the C code."""
    out = []
    def chk(name, got, want):
        ok = got == want
        out.append(f"{name}: {got} (test_ack.c expects {want}) {'OK' if ok else 'FAIL'}")
        if not ok:
            raise SystemExit("self-check failed: " + name)
    refused_y = (1, Y, REFUSED, REFUSE_REASON)
    v, t, _ = run(refused_y, "applies", 3, frozenset({"drop1"}))
    chk("lost frame re-sent, test_ack.c:701-707", (v, len(t)), (R_APPLIED, 1))
    v, t, _ = run(refused_y, "applies", 2, frozenset({"drop1", "drop2"}))
    chk("not advanced after the bound, test_ack.c:709-715", (v, len(t)), (R_NOT_ADV, 0))
    v, t, _ = run((0, 0, NONE, 0), "applies", 3, frozenset({"drop1"}))
    chk("fresh peripheral, lost first frame, test_ack.c:719-723", v, R_UNKNOWN)
    v, t, _ = run((0, 0, NONE, 0), "applies", 3, frozenset({("post1", 0, ("reset",))}))
    chk("reset after apply, test_ack.c:862-878", (v, len(t)), (R_UNKNOWN, 1))
    v, t, _ = run((0, Y, REFUSED, REFUSE_REASON), "applies", 3, frozenset({("post1", 0, ("reset",))}))
    chk("reset at the wrapped counter, test_ack.c:881-899", (v, len(t)), (R_UNKNOWN, 1))
    v, t, _ = run((0, 0, NONE, 0), "applies", 3, frozenset({("post1", 0, ("inj", Y, False))}))
    chk("another command counted, test_ack.c:994-1011", (v, len(t)), (R_MISMATCH, 1))
    chk("classify across the wrap, test_ack.c:423-426",
        classify((255, 0, APPLIED, 0), (0, X, APPLIED, 0), X), R_APPLIED)
    chk("same counter another record, test_ack.c:437-442",
        classify((5, Y, APPLIED, 0), (5, X, APPLIED, 0), X), R_UNKNOWN)
    return out


def soundness(results):
    safe = {"ACK_UNKNOWN", "ACK_MISMATCH", "POST_READ_FAIL"}
    out = {"a_runs": 0, "a_bad": Counter(), "b_runs": 0, "b_bad": Counter(), "b_inits": set()}
    for r in results:
        acts = [e[2] for e in r[3] if not isinstance(e, str)]
        same_op = any(a[0] == "batch" or (a[0] == "inj" and a[1] == X) for a in acts)
        reset = any(a[0] == "reset" for a in acts)
        bad = [p for p in r[6] if p not in safe]
        if same_op:
            continue
        out["b_runs"] += 1
        out["b_bad"].update(bad)
        if bad:
            out["b_inits"].add(r[2])
        if not reset:
            out["a_runs"] += 1
            out["a_bad"].update(bad)
    out["a_bad"] = dict(out["a_bad"])
    out["b_bad"] = dict(out["b_bad"])
    out["b_inits"] = sorted(out["b_inits"])
    return out


def fmt_truth(t):
    names = {APPLIED: "applied", REFUSED: "refused", REJECTED: "rejected"}
    return "[" + ", ".join(names[s[0]] for s in t) + "]" if t else "none delivered"


def fmt_rec(name, beh):
    return name


def write_md(results, per_prob, minimal, causes, verdicts, n_runs, runtime, by_init, checks):
    L = []
    A = L.append
    A("# Confirmed SET outcomes: a bounded model of GET_ACK classification")
    A("")
    A(f"Generated by `ack_model.py` (stdlib Python, exhaustive, no randomness); {n_runs} runs, "
      f"{len(results)} distinct. Source: "
      "`src/core/crumbs_core.c` unless another file is named.")
    A("")
    A("## Rules extracted from the code")
    A("")
    A("### What the peripheral records")
    A("")
    A("- Four bytes, `ack_counter`, `ack_opcode`, `ack_status`, `ack_reason`, set to 0 / 0 / `CRUMBS_ACK_NONE` / 0 "
      "by `crumbs_init()` (`:64-67`). A reset in this model is a restart that runs `crumbs_init()` again "
      "(the test fake does exactly that, `tests/test_ack.c:506-507`). Nothing persists across it.")
    A("- Updated only in `crumbs_peripheral_handle_receive()`, and only after `crumbs_decode_message()` "
      "succeeds (`:880-885`): a frame with a CRC error or a bad length never touches the record.")
    A("- Type check failure (declared type, frame type neither 0x00 nor it): recorded via `ack_record()` as "
      "REJECTED reason 0x02 and counted, unless the frame is SET_REPLY (`:893-903`, `ack_record` `:832-838`).")
    A("- SET_REPLY (0xFE) is consumed before dispatch and not recorded (`:909-921`).")
    A("- Every other decoded frame is a command frame: opcode stored, status provisionally APPLIED, reason 0 "
      "(`:930-933`), then `on_message` (`:936-941`) and the opcode's handler (`:946-964`) run; "
      "`crumbs_refuse()` during dispatch sets REFUSED and its reason (`:840-849`, refused outside dispatch "
      "`:842`). If neither ran, REJECTED reason 0x01 (`:973-977`). The counter is incremented last, `uint8_t`, "
      "so mod 256 (`:978`). So the record updates on dispatch, for every decoded command frame, including "
      "rejected ones and including frames from any other controller.")
    A("- The GET_ACK reply is built by the library from the current four bytes whenever 0xFD is the requested "
      "opcode (`:1013-1024`). Reading it does not change the record.")
    A("")
    A("### What the controller does (`crumbs_controller_send_confirmed()`, `:773-828`)")
    A("")
    A("1. Arguments: refuses `max_sends == 0` and a SET_REPLY message (`:778-782`).")
    A("2. Version check `ack_supported()` (`:737-771`): stage 0x00 with SET_REPLY, wait, `read_expect(ANY, 0x00)`, "
      "up to `CRUMBS_ACK_READ_ATTEMPTS` = 3 tries (`crumbs.h:153`); a decoded reply under 5 bytes or "
      "`CRUMBS_VERSION < 1600` (`crumbs.h:148`) fails. Failure returns before anything is sent (`:784-788`).")
    A("3. Baseline `crumbs_controller_read_ack()` (`:689-728`): each of 3 attempts re-stages 0xFD and reads; "
      "needs opcode 0xFD (`:715-716`) and a valid record (`ack_decode` `:609-630`, `ack_valid` `:594-607`). "
      "Failure returns before anything is sent (`:791-795`).")
    A("4. Loop `sent < max_sends` (`:801`): write the frame, ignoring the write's result (`:805`); read the ack "
      "the same way; a failed read returns its error at once, without re-sending (`:808-814`); classify "
      "against the **original** baseline (`:819`); anything but NOT_ADVANCED returns (`:820-823`).")
    A("5. After `max_sends` NOT_ADVANCED results, return NOT_ADVANCED (`:827`).")
    A("")
    A("Classification `crumbs_ack_classify(before, after, opcode)` (`:649-687`), in order: invalid record -> -1; "
      "`after.status == NONE` -> ACK_UNKNOWN (`:657-662`); same counter and the other three bytes equal -> "
      "NOT_ADVANCED (`:663-669`); same counter, other bytes differ -> ACK_UNKNOWN (`:672`); counter differs and "
      "`after.opcode != opcode` -> ACK_MISMATCH (`:674-677`); otherwise APPLIED / REFUSED / REJECTED from "
      "`after.status` (`:678-686`).")
    A("")
    A("## The model")
    A("")
    A("- One controller running the procedure above for opcode X; one peripheral whose X handler either "
      "applies, refuses (reason 7), or does not exist (REJECTED/0x01); another opcode Y is always applied.")
    A("- Initial record (the baseline): fresh (all zero); counter 1, 5, 255, or 0-after-wrap, with last opcode X "
      "(X's normal status) or Y (applied); for an applying/refusing handler also (1, X, the other status).")
    A(f"- Environment events, up to {MAX_EVENTS} per confirmed SET, enumerated exhaustively (every placement and "
      "order): version read fails (all 3 tries); baseline read fails; command write `i` dropped; post-read `i` "
      "fails (all 3 tries); and at `pre i` (after the baseline or previous read, before write `i`) or `post i` "
      "(after write `i`, before its read): peripheral reset; one frame from elsewhere with opcode X (normal "
      "status, or the other status where one exists) or Y; or a batch of 255, 256 or 257 frames ending the "
      "same way, of opcode X or Y.")
    A("- A read that fails once or twice and then succeeds is not an event: `read_ack` re-stages and retries "
      "(`:704-726`), and a reset between staging and reading only makes one attempt read the version reply, "
      "which `read_expect` rejects (`:579-585`) and the next attempt re-stages. The same holds for a SET_REPLY "
      "from another controller between stage and read.")
    A("- Ground truth: the list of our frames the peripheral decoded and what its code did with each "
      "(applied / refused = handler ran; rejected = nothing ran).")
    A("- Max sends 1 and 2.")
    A("")
    A("## Verdict counts (distinct runs)")
    A("")
    A("| max_sends | " + " | ".join(v for v in [R_APPLIED, R_REFUSED, R_REJECTED, R_NOT_ADV, R_UNKNOWN, R_MISMATCH,
                                                   R_READ_FAIL, R_NO_BASELINE, R_NO_VERSION]) + " |")
    A("| --- " * 10 + "|")
    for ms in (1, 2):
        A(f"| {ms} | " + " | ".join(str(verdicts.get((ms, v), 0)) for v in
                                     [R_APPLIED, R_REFUSED, R_REJECTED, R_NOT_ADV, R_UNKNOWN, R_MISMATCH,
                                      R_READ_FAIL, R_NO_BASELINE, R_NO_VERSION]) + " |")
    A("")
    A("## Problem outcomes, by root cause")
    A("")
    A("Counted over distinct runs; \"minimal\" are runs where removing any one event removes the problem. The "
      "example is the shortest minimal run. `init cN_Z` is a baseline with counter N and last opcode Z.")
    A("")
    A("| outcome | runs | minimal | root cause (minimal runs) | shortest example: max_sends, handler, baseline, "
      "events -> verdict, our frames |")
    A("| --- | --- | --- | --- | --- |")
    order = ["FALSE_APPLIED", "STATUS_FOR_LOST_FRAME", "WRONG_STATUS", "DUPLICATE_EXECUTION", "DUPLICATE_DELIVERY",
             "FALSE_NOT_ADVANCED", "ACK_UNKNOWN", "ACK_MISMATCH", "POST_READ_FAIL"]
    for prob in order:
        if prob not in per_prob:
            A(f"| {prob} | 0 | 0 | not reached | |")
            continue
        first = True
        for rc, rs in sorted(causes[prob].items(), key=lambda kv: -len(kv[1])):
            ex = min(rs, key=lambda r: (len(r[3]), r[0], r[2]))
            evs = ", ".join(ev_str(e) for e in ex[3]) or "none"
            A(f"| {prob if first else ''} | {len(per_prob[prob]) if first else ''} | "
              f"{len(minimal[prob]) if first else ''} | {rc} ({len(rs)}) | {ex[0]}, {ex[1]}, {ex[2]}, "
              f"[{evs}] -> {ex[4]}, {fmt_truth(ex[5])} |")
            first = False
    A("")
    A("Outcome definitions: FALSE_APPLIED = verdict APPLIED but none of our frames was applied. "
      "STATUS_FOR_LOST_FRAME = REFUSED/REJECTED reported for a frame that never arrived. WRONG_STATUS = our "
      "frame arrived but the reported status is not what happened to it (and it is not FALSE_APPLIED). "
      "DUPLICATE_EXECUTION = the handler ran for our frame twice (applied or refused); DUPLICATE_DELIVERY = "
      "delivered twice, but nothing ran (no handler). FALSE_NOT_ADVANCED = NOT_ADVANCED returned although our "
      "frame was decoded. ACK_UNKNOWN / ACK_MISMATCH / POST_READ_FAIL are returned without a re-send and are "
      "listed for their causes; they are the designed \"cannot tell\" answers, not wrong ones.")
    A("")
    A("Minimal runs by baseline and number of events:")
    A("")
    for prob, cnt in by_init.items():
        A(f"- {prob}: " + ", ".join(f"{k[0]} with {k[1]} event(s): {v}" for k, v in sorted(cnt.items())))
    A("")
    A("Model self-checks against the outcomes `tests/test_ack.c` pins for the C code:")
    A("")
    for c in checks:
        A(f"- {c}")
    A("")
    A("## Distinct root causes")
    A("")
    A("| id | mechanism | outcomes | events needed (within the bound) | documented? |")
    A("| --- | --- | --- | --- | --- |")
    A("| RC1 | The record names the last command's **opcode**, not its sender or payload. A frame with the same "
      "opcode from anyone else, counted after the baseline and last before the read, is taken for ours. | "
      "FALSE_APPLIED (ours lost, or ours refused/rejected and theirs applied), STATUS_FOR_LOST_FRAME, "
      "WRONG_STATUS | 1 (a later same-opcode frame with another status) or 2 (drop + one same-opcode frame) | "
      "No. `protocol.md:232-233` covers only *another* opcode (mismatch); a single controller is assumed in "
      "`docs/architecture.md:4` but `send_confirmed` does not say it needs one. |")
    A("| RC2 | A restart zeroes the record (`:64-67`) and later frames count it back to exactly the baseline's "
      "four bytes; classification compares only those bytes with the baseline (`:663-669`), so it reads "
      "NOT_ADVANCED and the loop re-sends. | DUPLICATE_EXECUTION (max_sends 2), FALSE_NOT_ADVANCED (max_sends 1) "
      "| **1** when the baseline is counter 1 with our opcode and our handler's status (the second identical "
      "SET since the peripheral booted): reset before our frame arrives, ours brings it back to (1, X, s, r). "
      "In general: a reset, then exactly (baseline counter) counted frames, ours among them or not, the last "
      "matching the baseline record; e.g. baseline (1, Y, applied): ours, reset, one Y frame (2 events). | Yes: "
      "`protocol.md:236-237`, `crumbs.h` CRUMBS_RX_ACK_UNKNOWN note (`src/crumbs.h:214-215`). Not stated: "
      "that one reset reaches it from a counter-1 baseline, and that max_sends > 1 then applies it twice. |")
    A("| RC3 | The counter is 8 bits; 256 counted frames between the baseline and the read (ours included) "
      "whose last record equals the baseline read as NOT_ADVANCED. | DUPLICATE_EXECUTION, FALSE_NOT_ADVANCED, "
      "DUPLICATE_DELIVERY | 1: a batch of 255 frames from elsewhere whose last record equals the baseline, before or after ours | "
      "Partly: `protocol.md:231` names the wrap only for the ACK_UNKNOWN row (\"record different\"). |")
    A("| RC4 | Status none after the send (fresh baseline and our frame lost, or a restart), or same counter "
      "with another record (wrap, restart). | ACK_UNKNOWN | 0 for a fresh peripheral whose frame is lost "
      "(1 drop) | Yes: `protocol.md:230-231`, `:236`. |")
    A("| RC5 | Another opcode counted last after the baseline. | ACK_MISMATCH | 1 | Yes: `protocol.md:233`. |")
    A("| RC6 | Post-send ack read fails all `CRUMBS_ACK_READ_ATTEMPTS` (3) tries; returned, no re-send "
      "(`:808-814`). | POST_READ_FAIL | 1 | Yes: `protocol.md:257-258`. |")
    A("")
    s = soundness(results)
    A(f"Checked over all runs: with no reset, no batch and no same-opcode frame from elsewhere ({s['a_runs']} "
      f"runs), the problem outcomes other than the designed ACK_UNKNOWN / ACK_MISMATCH / POST_READ_FAIL are "
      f"{s['a_bad'] or 'none'}. Allowing resets too ({s['b_runs']} runs), they are {s['b_bad'] or 'none'}, all "
      f"from baselines {s['b_inits'] or '-'}. Every minimal duplicate execution is RC2 or RC3, and every "
      "minimal false APPLIED is RC1.")
    A("")
    A("## When the classification is sound")
    A("")
    A("The verdict describes our frame, and NOT_ADVANCED means it was not decoded, when all of the following hold "
      "between the baseline read and the last post-send read: (1) no other source sends this peripheral a "
      "command frame with our opcode (another controller, another thread or process on the same controller, or "
      "this controller's own non-strict scan probe, which is an opcode-0x00 command frame, `protocol.md:373-377`); "
      "(2) the peripheral does not restart in the window, or the post-restart count cannot land exactly on the "
      "baseline record (always true for a fresh, status-none baseline; with no other traffic, false only for a "
      "baseline of counter 1 whose last command was this opcode with this handler's status, the second identical "
      "SET since boot); (3) fewer than 256 command frames are counted in the window; (4) the record update and "
      "the GET_ACK reply do not interleave (true on AVR, where receive and request callbacks both run in the "
      "TWI interrupt, `protocol.md:110-119`; elsewhere a reply built between `:930-933` and `:978` shows the new "
      "opcode with provisional APPLIED and the old counter, which equals the baseline when the previous command "
      "was the same opcode and applied, and would read as NOT_ADVANCED); (5) a frame that reaches the handler "
      "runs it to completion (a restart inside the handler is outside the model); and (6) APPLIED means what "
      "`protocol.md:198-203` says: the library's view that `on_message` or a handler returned without "
      "`crumbs_refuse()`, not that the effect happened. With (1) and (3) and no restart, the model found no "
      "false, duplicated or wrongly-statused verdict; every \"cannot tell\" case came back as ACK_UNKNOWN, "
      "ACK_MISMATCH or a read error, with no re-send.")
    A("")
    with open(os.path.join(OUT, "ack_model.md"), "w") as fh:
        fh.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
