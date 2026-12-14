/**
 * Unit tests for CRUMBS version header.
 */

#include <stdio.h>
#include <string.h>
#include "crumbs.h"
#include "crumbs_message_helpers.h"

int main(void)
{
/* Test 1: Version macros are defined */
#ifndef CRUMBS_VERSION_MAJOR
    fprintf(stderr, "FAIL: CRUMBS_VERSION_MAJOR not defined\n");
    return 1;
#endif

#ifndef CRUMBS_VERSION_MINOR
    fprintf(stderr, "FAIL: CRUMBS_VERSION_MINOR not defined\n");
    return 1;
#endif

#ifndef CRUMBS_VERSION_PATCH
    fprintf(stderr, "FAIL: CRUMBS_VERSION_PATCH not defined\n");
    return 1;
#endif

#ifndef CRUMBS_VERSION_STRING
    fprintf(stderr, "FAIL: CRUMBS_VERSION_STRING not defined\n");
    return 1;
#endif

#ifndef CRUMBS_VERSION
    fprintf(stderr, "FAIL: CRUMBS_VERSION not defined\n");
    return 1;
#endif

    /* Test 2: Numeric version matches formula (cross-consistency, not hardcoded values) */
    int expected_version = CRUMBS_VERSION_MAJOR * 10000 +
                           CRUMBS_VERSION_MINOR * 100 +
                           CRUMBS_VERSION_PATCH;
    if (CRUMBS_VERSION != expected_version)
    {
        fprintf(stderr, "FAIL: CRUMBS_VERSION macro (%d) does not match "
                "MAJOR*10000+MINOR*100+PATCH (%d)\n",
                CRUMBS_VERSION, expected_version);
        return 1;
    }

    /* Test 3: Version string matches MAJOR.MINOR.PATCH (cross-consistency) */
    char expected_string[32];
    snprintf(expected_string, sizeof(expected_string), "%d.%d.%d",
             CRUMBS_VERSION_MAJOR, CRUMBS_VERSION_MINOR, CRUMBS_VERSION_PATCH);
    if (strcmp(CRUMBS_VERSION_STRING, expected_string) != 0)
    {
        fprintf(stderr, "FAIL: CRUMBS_VERSION_STRING ('%s') does not match "
                "computed '%s'\n", CRUMBS_VERSION_STRING, expected_string);
        return 1;
    }

    /* Test 4: crumbs_version_decode() is the inverse of crumbs_build_version_reply() */
    crumbs_message_t m;
    crumbs_version_info_t v;
    memset(&v, 0, sizeof(v));
    if (crumbs_build_version_reply(&m, 0x42, 3, 2, 1) != 0 ||
        m.opcode != CRUMBS_CMD_GET_VERSION || m.data_len != CRUMBS_VERSION_PAYLOAD_LEN ||
        crumbs_version_decode(&m, &v) != 0 ||
        v.crumbs_version != CRUMBS_VERSION || v.major != 3 || v.minor != 2 || v.patch != 1)
    {
        fprintf(stderr, "FAIL: version reply does not round-trip\n");
        return 1;
    }

    /* Test 5: trailing bytes are an extension; short, other-opcode and NULL are refused */
    m.data[m.data_len++] = 0xEE;
    if (crumbs_version_decode(&m, &v) != 0)
    {
        fprintf(stderr, "FAIL: trailing byte refused\n");
        return 1;
    }
    m.data_len = CRUMBS_VERSION_PAYLOAD_LEN - 1u;
    v.major = 0xAA;
    if (crumbs_version_decode(&m, &v) != CRUMBS_RX_REPLY_MISMATCH || v.major != 0xAA)
    {
        fprintf(stderr, "FAIL: four-byte payload not refused, or out written\n");
        return 1;
    }
    m.data_len = CRUMBS_VERSION_PAYLOAD_LEN;
    m.opcode = 0x80;
    if (crumbs_version_decode(&m, &v) != CRUMBS_RX_REPLY_MISMATCH)
    {
        fprintf(stderr, "FAIL: another opcode's reply not refused\n");
        return 1;
    }
    if (crumbs_version_decode(NULL, &v) != -1 || crumbs_version_decode(&m, NULL) != -1)
    {
        fprintf(stderr, "FAIL: NULL not refused\n");
        return 1;
    }

    /* Test 6: a fresh peripheral's requested opcode is GET_VERSION */
    crumbs_context_t ctx;
    crumbs_init(&ctx, CRUMBS_ROLE_PERIPHERAL, 0x10);
    if (ctx.requested_opcode != CRUMBS_CMD_GET_VERSION)
    {
        fprintf(stderr, "FAIL: requested_opcode after init is not GET_VERSION\n");
        return 1;
    }

    printf("PASS: Version header validated (v%s, %d)\n",
           CRUMBS_VERSION_STRING, CRUMBS_VERSION);
    return 0;
}
