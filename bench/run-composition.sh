#!/usr/bin/env bash
# run-composition.sh — record one bus composition, once.
#
#   ./run-composition.sh M2 "LHWIT Nanos (0x10,0x20,0x30,0x40) + Atlas EZO-pH at 0x63"
#
# One invocation per measurement point. The bus has to be physically changed
# between compositions, so there is deliberately no loop over M1..M4 here — a
# script that pauses waiting for a human to move a wire is worse than four
# commands. Vary clock rate and cable length the same way, and put the varied
# factor in the label:
#
#   M4-100k-25cm, M4-50k-25cm, M4-100k-200cm ...
#
# Everything lands under records/<UTC date>/<label>/ and one row is appended
# to records/manifest.tsv.
#
# NOTE ON FILE EXTENSIONS: CRUMBS' .gitignore excludes *.log and working/.
# Everything written here is .txt on purpose. Do not "tidy" these into .log
# files or the records will be silently untracked.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EVIDENCE_ROOT="${EVIDENCE_ROOT:-$HERE/records}"
BENCH_BIN="${BENCH_BIN:-$HERE/build/crumbs_bench}"

LABEL="${1:-}"
DESC="${2:-}"

if [ -z "$LABEL" ] || [ -z "$DESC" ]; then
    cat >&2 <<USAGE
usage: $0 <label> <description of what is on the bus>

  label        short tag, e.g. M1, M2, M4-50k-200cm
  description  free text, recorded verbatim in the manifest

environment:
  CANDIDATES   comma-separated CRUMBS addresses  (default 0x10,0x20,0x30,0x40,
               the LHWIT examples)
  BUS          I2C bus number                    (default 1)
  CYCLES       query/read cycles per device      (default 10000)
  SCAN_REPS    scan repetitions                  (default 100)
  SET_OPCODE   run phase 4 with this SET opcode; pick one the targets do
               not handle, so nothing actuates   (default unset: phase 4 off)
  SET_REPS     confirmed SETs per payload length (default 200)
  SET_LEN      payload lengths MIN:MAX           (default 0:27)
  BENCH_BIN    path to crumbs_bench              (default <bench>/build/crumbs_bench)
  plus every operator field read by env-header.sh:
    COMPOSITION BUS_KHZ PULLUP_OHMS PULLUP_WHERE CABLE_CM CABLE_TYPE
    LEVEL_SHIFT PERIPHERAL_FW NOTES

example:
  BUS_KHZ=100 PULLUP_OHMS=4700 CABLE_CM=25 CABLE_TYPE="ribbon" \\
  PERIPHERAL_FW="LHWIT examples, CRUMBS 0.18.0" \\
    $0 M4-100k-25cm "LHWIT Nanos + EZO-pH 0x63 + BME280 0x76"
USAGE
    exit 2
fi

if [ ! -x "$BENCH_BIN" ]; then
    echo "crumbs_bench not found at $BENCH_BIN" >&2
    echo "build it first:" >&2
    echo "  cmake -S $HERE -B $HERE/build -DCMAKE_PREFIX_PATH=<crumbs install prefix>" >&2
    echo "  cmake --build $HERE/build" >&2
    exit 2
fi

BUS="${BUS:-1}"
CANDIDATES="${CANDIDATES:-0x10,0x20,0x30,0x40}"
CYCLES="${CYCLES:-10000}"
SCAN_REPS="${SCAN_REPS:-100}"
SET_ARGS=()
if [ -n "${SET_OPCODE:-}" ]; then
    SET_ARGS=(--set-opcode "$SET_OPCODE" --set-reps "${SET_REPS:-200}" --set-len "${SET_LEN:-0:27}")
fi

# The description is the authoritative record of what was on the wire; pass it
# through to the environment header too so the two cannot drift apart.
export COMPOSITION="${COMPOSITION:-$DESC}"
export BUS

DAY="$(date -u +%Y-%m-%d)"
STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
OUTDIR="$EVIDENCE_ROOT/$DAY/$LABEL"
mkdir -p "$OUTDIR"

echo "recording '$LABEL' -> $OUTDIR"

"$HERE/env-header.sh" > "$OUTDIR/env-header.txt" 2>&1
echo "  env-header.txt"

# Warn loudly about unrecorded physical fields BEFORE the long run, not after.
if grep -q 'UNRECORDED' "$OUTDIR/env-header.txt"; then
    echo
    echo "  ⚠ physical setup fields are UNRECORDED:"
    grep 'UNRECORDED' "$OUTDIR/env-header.txt" | sed 's/^/      /'
    echo "    A transcript without these is not reproducible. Ctrl-C now and"
    echo "    re-run with them set, or accept that this run is indicative only."
    echo
    sleep 5
fi

{
    echo "# label:       $LABEL"
    echo "# description: $DESC"
    echo "# started:     $STAMP"
    echo "# command:     crumbs_bench --bus /dev/i2c-$BUS --candidates $CANDIDATES \\"
    echo "#                --label $LABEL --cycles $CYCLES --scan-reps $SCAN_REPS ${SET_ARGS[*]}"
    echo
} > "$OUTDIR/run.txt"

"$BENCH_BIN" \
    --bus "/dev/i2c-$BUS" \
    --candidates "$CANDIDATES" \
    --label "$LABEL" \
    --cycles "$CYCLES" \
    --scan-reps "$SCAN_REPS" \
    "${SET_ARGS[@]}" \
    2>&1 | tee -a "$OUTDIR/run.txt"

RC="${PIPESTATUS[0]}"
echo "# exit: $RC" >> "$OUTDIR/run.txt"
echo "  run.txt (exit $RC)"

# Manifest: one row per measurement point, so the ladder x matrix table can be
# built from this file alone rather than by re-reading transcripts.
MANIFEST="$EVIDENCE_ROOT/manifest.tsv"
if [ ! -f "$MANIFEST" ]; then
    printf 'utc\tlabel\texit\tdescription\tresult_summary\tpath\n' > "$MANIFEST"
fi
SUMMARY="$(grep -h 'RESULT.*total_ok=' "$OUTDIR/run.txt" 2>/dev/null | head -1 | sed 's/^RESULT //')"
printf '%s\t%s\t%s\t%s\t%s\t%s\n' \
    "$STAMP" "$LABEL" "$RC" "$DESC" "${SUMMARY:-none}" "${OUTDIR#"$EVIDENCE_ROOT"/}" >> "$MANIFEST"
echo "  appended to $MANIFEST"

echo
echo "exit 0 = clean run; 3 = the run completed but something failed (read the"
echo "counts — a non-zero failure count is a result, not a broken script);"
echo "1 = no devices answered; 2 = bad invocation."
exit "$RC"
