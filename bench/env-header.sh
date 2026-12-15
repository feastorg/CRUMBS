#!/usr/bin/env bash
# env-header.sh — capture the bench environment so a transcript is reproducible.
#
# Every field is either measured from the machine or supplied by the operator via
# an environment variable. Fields the operator did not supply print as
# "UNRECORDED (set FOO=...)" rather than being omitted, because an absent line and
# an unrecorded value look identical six months later and only one of them is
# honest.
#
# Usage:  BUS=1 CABLE_CM=25 PULLUP_OHMS=4700 ./env-header.sh
#
# Machine-supplied:  date, kernel, board model, i2c bus functionality and
#                    speed, i2cdetect map, repo SHAs. Not the host name: the
#                    records are published.
# Operator-supplied: everything physical. No script can measure your cable.

set -uo pipefail

BUS="${BUS:-1}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CRUMBS_DIR="${CRUMBS_DIR:-$HERE/..}"
LINUX_WIRE_DIR="${LINUX_WIRE_DIR:-}"
CONTRACTS_DIR="${CONTRACTS_DIR:-}"

field() {
    # field <label> <value> <env-var-name>
    if [ -n "${2:-}" ]; then
        printf '%-22s %s\n' "$1" "$2"
    else
        printf '%-22s UNRECORDED (set %s=...)\n' "$1" "$3"
    fi
}

repo_sha() {
    local dir="$1"
    if [ -d "$dir/.git" ]; then
        local sha dirty
        sha="$(git -C "$dir" rev-parse --short HEAD 2>/dev/null)"
        dirty=""
        git -C "$dir" diff --quiet 2>/dev/null || dirty=" +dirty"
        local desc
        desc="$(git -C "$dir" describe --tags --always 2>/dev/null)"
        printf '%s (%s)%s' "$sha" "$desc" "$dirty"
    else
        printf 'NOT A GIT CLONE at %s' "$dir"
    fi
}

echo "======================================================================"
echo " CRUMBS bench environment"
echo "======================================================================"
printf '%-22s %s\n' "captured (UTC)" "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf '%-22s %s\n' "kernel" "$(uname -srm)"

if [ -r /proc/device-tree/model ]; then
    printf '%-22s %s\n' "board" "$(tr -d '\0' < /proc/device-tree/model)"
else
    printf '%-22s %s\n' "board" "not a device-tree platform"
fi

echo
echo "--- repositories ---"
printf '%-22s %s\n' "CRUMBS" "$(repo_sha "$CRUMBS_DIR")"
field "linux-wire" "${LINUX_WIRE_DIR:+$(repo_sha "$LINUX_WIRE_DIR")}" "LINUX_WIRE_DIR"
field "bread-crumbs-contracts" "${CONTRACTS_DIR:+$(repo_sha "$CONTRACTS_DIR")}" "CONTRACTS_DIR"

echo
echo "--- I2C bus /dev/i2c-$BUS ---"
if [ -e "/dev/i2c-$BUS" ]; then
    if command -v i2cdetect >/dev/null 2>&1; then
        echo "# i2cdetect -F $BUS (bus functionality)"
        i2cdetect -F "$BUS" 2>&1 | sed 's/^/  /'
        echo
        echo "# i2cdetect -y $BUS (address map — NOTE: this is a plain ACK scan,"
        echo "#   not protocol-aware; it reports bystanders as well as participants)"
        i2cdetect -y "$BUS" 2>&1 | sed 's/^/  /'
    else
        echo "  i2cdetect not installed (apt install i2c-tools) — address map UNRECORDED"
    fi
else
    echo "  /dev/i2c-$BUS does not exist on this host"
fi

# Actual bus clock, where the driver exposes it. On Raspberry Pi the i2c_bcm2835
# baudrate is the authoritative figure; the operator-supplied BUS_KHZ below is a
# statement of intent and the two should agree.
echo
echo "--- bus clock, as reported by the driver ---"
found_clock=0
for p in /sys/module/i2c_bcm2835/parameters/baudrate /sys/module/i2c_bcm2708/parameters/baudrate; do
    if [ -r "$p" ]; then
        printf '  %-40s %s Hz\n' "$p" "$(cat "$p")"
        found_clock=1
    fi
done
if [ "$found_clock" -eq 0 ]; then
    echo "  driver does not expose a baudrate parameter on this host"
fi

# Which controller drives the bus: the Pi 4's hardware controller and i2c-gpio
# fail at very different rates (feastorg/Slice_DCMT#145), so every run records
# the adapter's kernel name and the config.txt lines that set I2C up.
echo
echo "--- I2C controller ---"
if [ -r "/sys/bus/i2c/devices/i2c-$BUS/name" ]; then
    printf '  adapter name: %s\n' "$(cat "/sys/bus/i2c/devices/i2c-$BUS/name")"
else
    echo "  adapter name UNRECORDED (/sys/bus/i2c/devices/i2c-$BUS/name not readable)"
fi
found_cfg=0
for cfg in /boot/firmware/config.txt /boot/config.txt; do
    if [ -r "$cfg" ]; then
        echo "  # $cfg, lines naming i2c or core_freq"
        grep -n -i -E 'i2c|core_freq' "$cfg" | sed 's/^/    /' || echo "    (none)"
        found_cfg=1
        break
    fi
done
if [ "$found_cfg" -eq 0 ]; then
    echo "  config.txt not found; I2C setup UNRECORDED"
fi

echo
echo "--- physical setup (operator-supplied; nothing here is measurable by script) ---"
field "bus composition"    "${COMPOSITION:-}"   "COMPOSITION"
field "intended clock"     "${BUS_KHZ:+${BUS_KHZ} kHz}" "BUS_KHZ"
field "pull-ups"           "${PULLUP_OHMS:+${PULLUP_OHMS} ohm}" "PULLUP_OHMS"
field "pull-up location"   "${PULLUP_WHERE:-}"  "PULLUP_WHERE"
field "cable length"       "${CABLE_CM:+${CABLE_CM} cm}" "CABLE_CM"
field "cable type"         "${CABLE_TYPE:-}"    "CABLE_TYPE"
field "level shifting"     "${LEVEL_SHIFT:-}"   "LEVEL_SHIFT"
field "peripheral firmware" "${PERIPHERAL_FW:-}" "PERIPHERAL_FW"
field "operator notes"     "${NOTES:-}"         "NOTES"
echo "======================================================================"
