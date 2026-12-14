/**
 * @file lhwit_ops.h
 * @brief Convenience header for all LHWIT family operation definitions
 *
 * This header includes all operation definitions for the LHWIT
 * (Low Hardware Implementation Test) family, which consists of:
 * - LED Controller (Type 0x01)
 * - Servo Controller (Type 0x02)
 * - Calculator (Type 0x03)
 * - Display (Type 0x04)
 *
 * Include this single header in your controller applications to access
 * all operations for the LHWIT family.
 *
 * Also provides compatibility checking helpers for the GET_VERSION reply
 * (opcode 0x00, docs/protocol.md), which crumbs_version_decode() parses.
 */

#ifndef LHWIT_OPS_H
#define LHWIT_OPS_H

#include "led_ops.h"
#include "servo_ops.h"
#include "calculator_ops.h"
#include "display_ops.h"
#include "crumbs_version.h"

#include <stdio.h> /* for sprintf */

/**
 * @brief Check if CRUMBS library version is compatible.
 *
 * Requires peripheral CRUMBS_VERSION >= 1000 (v0.10.0, first stable release).
 *
 * @param peripheral_ver Peripheral's CRUMBS_VERSION
 * @return 0 if compatible, -1 if incompatible (too old)
 */
static inline int lhwit_check_crumbs_compat(uint16_t peripheral_ver)
{
    /* Require at least v0.10.0 (version 1000) */
    return (peripheral_ver >= 1000) ? 0 : -1;
}

/**
 * @brief Check if module protocol version is compatible.
 *
 * Compatibility rules:
 *   - MAJOR must match exactly (breaking changes)
 *   - Peripheral MINOR >= Controller MINOR (backward-compatible)
 *   - PATCH is ignored (bugfixes only)
 *
 * @param peri_major   Peripheral's module major version
 * @param peri_minor   Peripheral's module minor version
 * @param expect_major Controller's expected major (from compiled header)
 * @param expect_minor Controller's expected minor (from compiled header)
 * @return 0 if compatible, -1 if major mismatch, -2 if minor too old
 */
static inline int lhwit_check_module_compat(uint8_t peri_major, uint8_t peri_minor,
                                            uint8_t expect_major, uint8_t expect_minor)
{
    if (peri_major != expect_major)
        return -1; /* Major must match */
    if (peri_minor < expect_minor)
        return -2; /* Minor must be >= */
    return 0;
}

/**
 * @brief Format CRUMBS_VERSION as human-readable string (e.g., "0.10.0").
 *
 * @param ver CRUMBS_VERSION value (e.g., 1000 for v0.10.0)
 * @param buf Output buffer (minimum 12 bytes recommended)
 */
static inline void lhwit_format_version(uint16_t ver, char *buf)
{
    uint16_t major = ver / 10000;
    uint16_t minor = (ver / 100) % 100;
    uint16_t patch = ver % 100;
    sprintf(buf, "%u.%u.%u", major, minor, patch);
}

#endif /* LHWIT_OPS_H */
