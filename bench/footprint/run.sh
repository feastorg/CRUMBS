#!/usr/bin/env bash
# Measure CRUMBS's flash and RAM cost over a bare-Wire peripheral.
#
#   bench/footprint/run.sh            # every project, both boards
#   PIO="path/to/pio" bench/footprint/run.sh
#
# Builds each sketch in projects/ for nanoatmega328new and esp32dev with
# PlatformIO, against this checkout of CRUMBS, and writes a record to
# bench/records/<UTC date>/footprint-<commit>/: results.tsv (one row per
# build), summary.md (each CRUMBS sketch minus its baseline, per board and
# MAX_HANDLERS, with the toolchain versions) and logs/*.txt. The commit
# is read from the checkout; a dirty tree is named so in the record.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
read -r -a pio <<< "${PIO:-pio}"
projects=(a_bare b_wire_matched c_crumbs_matched_h0 c_crumbs_matched b_wire c_crumbs_h0 c_crumbs_h8 c_crumbs)
envs=(nanoatmega328new esp32dev)

commit="$(git -C "$repo" rev-parse --short=7 HEAD)"
dirty=""
git -C "$repo" diff --quiet HEAD -- src library.json || dirty="+dirty"
day="$(date -u +%Y-%m-%d)"
out="$repo/bench/records/$day/footprint-$commit$dirty"
mkdir -p "$out/logs"

printf 'project\tenv\tram_bytes\tram_total\tflash_bytes\tflash_total\n' > "$out/results.tsv"
for p in "${projects[@]}"; do
    for e in "${envs[@]}"; do
        log="$out/logs/${p}_${e}.txt"
        echo "footprint: $p $e"
        if ! (cd "$here/projects/$p" && "${pio[@]}" run -e "$e") > "$log" 2>&1; then
            tail -20 "$log" >&2
            echo "footprint: $p $e failed; log in $log" >&2
            exit 1
        fi
        python3 -I - "$log" "$p" "$e" >> "$out/results.tsv" <<'EOF'
import re
import sys

text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
ram = re.search(r"RAM:.*\(used (\d+) bytes from (\d+) bytes\)", text)
flash = re.search(r"Flash:.*\(used (\d+) bytes from (\d+) bytes\)", text)
if not ram or not flash:
    sys.exit(f"footprint: no RAM/Flash line in {sys.argv[1]}")
print("\t".join([sys.argv[2], sys.argv[3], *ram.groups(), *flash.groups()]))
EOF
    done
done

python3 -I - "$out" "$commit$dirty" <<'EOF'
import csv
import os
import re
import sys

out, commit = sys.argv[1], sys.argv[2]
rows = {(r["project"], r["env"]): r for r in csv.DictReader(open(f"{out}/results.tsv"), delimiter="\t")}
logs = os.path.join(out, "logs")


def tools(env):
    text = open(os.path.join(logs, f"c_crumbs_{env}.txt"), encoding="utf-8", errors="replace").read()
    keep = [l.strip(" -") for l in text.splitlines()
            if l.startswith("PLATFORM:") or re.match(r"^ - (framework|toolchain)-", l)]
    return keep


def delta(p, base, env):
    r, b = rows[(p, env)], rows[(base, env)]
    return (int(r["flash_bytes"]) - int(b["flash_bytes"]), int(r["ram_bytes"]) - int(b["ram_bytes"]))


BOARDS = (("nanoatmega328new", "ATmega328P (Nano)"), ("esp32dev", "ESP32"))
L = [f"# Footprint at CRUMBS {commit}", "",
     "Sources: `bench/footprint/projects/`; every build's figures in `results.tsv`,",
     "full output in `logs/`.", "",
     "## CRUMBS's cost over a bare-Wire peripheral doing the same work", "",
     "`c_crumbs_matched*` minus `b_wire_matched`: both receive a frame into a buffer",
     "and answer a read; CRUMBS adds decoding, the CRC, dispatch and the reply frame.", "",
     "| Board | `CRUMBS_MAX_HANDLERS` | Flash (B) | RAM (B) |", "|---|---:|---:|---:|"]
for env, board in BOARDS:
    for p, h in (("c_crumbs_matched_h0", "0"), ("c_crumbs_matched", "16 (default)")):
        f, r = delta(p, "b_wire_matched", env)
        L.append(f"| {board} | {h} | {f:,} | {r:,} |")
L += ["", "With no handler table the matched sketch's handler registration fails, so the",
      "0 row is library code and context only.", "",
      "## History pair", "",
      "`c_crumbs*` minus `b_wire`: a baseline that discards what it receives and",
      "answers one byte. The same pair has been measured since v0.12.5, so its",
      "deltas show what each version added.", "",
      "| Board | `CRUMBS_MAX_HANDLERS` | Flash (B) | RAM (B) |", "|---|---:|---:|---:|"]
for env, board in BOARDS:
    for p, h in (("c_crumbs_h0", "0"), ("c_crumbs_h8", "8"), ("c_crumbs", "16 (default)")):
        f, r = delta(p, "b_wire", env)
        L.append(f"| {board} | {h} | {f:,} | {r:,} |")
L += ["", "Whole sketches and the controls:", "",
      "| Board | Sketch | Flash (B) | RAM (B) |", "|---|---|---:|---:|"]
for env in ("nanoatmega328new", "esp32dev"):
    for p in ("a_bare", "b_wire_matched", "c_crumbs_matched", "b_wire", "c_crumbs"):
        r = rows[(p, env)]
        L.append(f"| {env} | `{p}` | {int(r['flash_bytes']):,} of {int(r['flash_total']):,} | "
                 f"{int(r['ram_bytes']):,} of {int(r['ram_total']):,} |")
L += ["", "Toolchains:", ""]
for env in ("nanoatmega328new", "esp32dev"):
    L += [f"- `{env}`: " + "; ".join(tools(env))]
open(f"{out}/summary.md", "w").write("\n".join(L) + "\n")
print(f"footprint: wrote {out}")
EOF
