/*
 * crumbs_bench.c — bus measurements for CRUMBS from a Linux controller.
 *
 * One run per bus condition; see README.md in this directory:
 *
 *   Phase 1  scan reliability   — repeats the protocol-aware candidate scan N
 *                                 times and reports per-address hit rate. This
 *                                 settles the open question behind commit
 *                                 4695a30, which demoted "all expected CRUMBS
 *                                 addresses are found" from a pass criterion to
 *                                 informational without stating a reason.
 *   Phase 2  query/read cycles  — N SET_REPLY + read round trips per discovered
 *                                 device, with failures classified by stage
 *                                 (write vs read), round-trip timing, and
 *                                 reply-opcode mismatch counted separately.
 *                                 The write/read split matters: a write NACK
 *                                 at 100 kHz and a corrupted reply fail at
 *                                 different stages, and a lumped failure
 *                                 count would hide which.
 *   Phase 3  CRC counter        — crumbs_get_crc_error_count() read out against
 *                                 total frames decoded. This API exists
 *                                 precisely for this number and has never been
 *                                 called in any run, test or example.
 *   Phase 4  confirmed SETs     — (--set-opcode) SETs swept over payload
 *                                 length, one send each, with the outcome
 *                                 counts and the not-arrived rate's
 *                                 Clopper-Pearson 95% interval per length.
 *
 * Output ends in a block of RESULT key=value lines so a sweep can be grepped
 * into a table without re-reading transcripts.
 *
 * Build: see CMakeLists.txt in this directory (out-of-tree, find_package).
 * Read-only with respect to peripheral state EXCEPT that a SET_REPLY write
 * changes the staged reply selection, which is the operation under test.
 */

#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "crumbs.h"
#include "crumbs_linux.h"
#include "crumbs_message_helpers.h"

#define MAX_CANDIDATES 32u
#define MAX_FOUND 32u

typedef struct
{
    const char *bus_path;
    const char *label;
    uint8_t candidates[MAX_CANDIDATES];
    size_t candidate_count;
    unsigned scan_reps;
    unsigned cycles;
    uint8_t opcode;
    uint32_t delay_us;
    uint32_t timeout_us;
    int strict;
    int set_opcode;        /* -1: phase 4 off */
    unsigned set_reps;
    unsigned set_len_min;
    unsigned set_len_max;
} bench_cfg_t;

typedef struct
{
    uint8_t addr;
    uint8_t type_id;
    unsigned ok;
    unsigned write_fail;
    unsigned read_fail;
    unsigned opcode_mismatch;
    unsigned payload_mismatch; /* CRC passed, bytes differ from the reference reply */
    int have_ref;
    crumbs_message_t ref;      /* first good reply, when the reply is fixed (opcode 0x00) */
    double rtt_min_ms;
    double rtt_max_ms;
    double rtt_sum_ms;
} device_stats_t;

static double now_ms(void)
{
    struct timespec ts;
    (void)clock_gettime(CLOCK_MONOTONIC, &ts);
    return ((double)ts.tv_sec * 1000.0) + ((double)ts.tv_nsec / 1000000.0);
}

static void usage(const char *argv0)
{
    fprintf(stderr,
            "usage: %s --bus /dev/i2c-1 --candidates 0x0A,0x14,0x15 [options]\n"
            "\n"
            "  --bus PATH          I2C device path (required)\n"
            "  --candidates LIST   comma-separated 7-bit addresses (required)\n"
            "  --label TEXT        bus-composition label recorded in output (e.g. M2)\n"
            "  --scan-reps N       protocol-aware scan repetitions   (default 100)\n"
            "  --cycles N          query/read cycles per device      (default 10000)\n"
            "  --opcode 0xNN       opcode to SET_REPLY and read back (default 0x00)\n"
            "  --delay-us N        delay between write and read      (default 10000)\n"
            "  --timeout-us N      read timeout hint                 (default 25000)\n"
            "  --strict 0|1        strict probe during scan          (default 1)\n"
            "  --set-opcode 0xNN   run phase 4: confirmed SETs of this opcode; pick one\n"
            "                      the targets do not handle, so nothing actuates\n"
            "                      (default off)\n"
            "  --set-reps N        confirmed SETs per payload length (default 200)\n"
            "  --set-len MIN:MAX   payload lengths to sweep          (default 0:27)\n"
            "\n"
            "Opcode 0x00 is the version reply and the safe default: every CRUMBS\n"
            "peripheral answers it, so a sweep needs no per-family knowledge.\n",
            argv0);
}

/* A whole-string unsigned number (decimal or 0x hex) no larger than max. */
static int parse_ulong(const char *s, unsigned long max, unsigned long *out)
{
    char *end = NULL;
    unsigned long v;
    if (!s || !*s || *s == '-' || *s == '+')
        return -1;
    v = strtoul(s, &end, 0);
    if (!end || *end != '\0' || v > max)
        return -1;
    *out = v;
    return 0;
}

static int parse_candidates(const char *s, uint8_t *out, size_t max, size_t *count)
{
    char buf[256];
    char *tok;
    char *save = NULL;

    if (!s || !out || !count)
    {
        return -1;
    }
    if (strlen(s) >= sizeof(buf))
    {
        return -1;
    }
    strcpy(buf, s);

    *count = 0u;
    tok = strtok_r(buf, ",", &save);
    while (tok != NULL)
    {
        long v = strtol(tok, NULL, 0);
        if (v < 0x08 || v > 0x77)
        {
            fprintf(stderr, "candidate 0x%02lX outside the I2C 7-bit range 0x08-0x77\n", v);
            return -1;
        }
        if (*count >= max)
        {
            fprintf(stderr, "too many candidates (max %zu)\n", max);
            return -1;
        }
        out[(*count)++] = (uint8_t)v;
        tok = strtok_r(NULL, ",", &save);
    }

    return (*count > 0u) ? 0 : -1;
}

/* ------------------------------------------------------------------ phase 1 */

static int phase_scan(crumbs_context_t *ctx,
                      crumbs_linux_i2c_t *bus,
                      const bench_cfg_t *cfg,
                      device_stats_t *devices,
                      size_t *device_count)
{
    unsigned hits[MAX_CANDIDATES];
    uint8_t seen_type[MAX_CANDIDATES];
    unsigned rep;
    size_t i;
    unsigned scans_returning_all = 0u;

    memset(hits, 0, sizeof(hits));
    memset(seen_type, 0, sizeof(seen_type));

    printf("== Phase 1: protocol-aware candidate scan, %u repetitions, strict=%d ==\n",
           cfg->scan_reps, cfg->strict);

    for (rep = 0u; rep < cfg->scan_reps; ++rep)
    {
        uint8_t found[MAX_FOUND];
        uint8_t types[MAX_FOUND];
        int n;

        n = crumbs_controller_scan_for_crumbs_candidates(
            ctx, cfg->candidates, cfg->candidate_count, cfg->strict,
            crumbs_linux_i2c_write, crumbs_linux_read, (void *)bus,
            found, types, MAX_FOUND, cfg->timeout_us);

        if (n < 0)
        {
            printf("  rep %u: scan returned error %d\n", rep, n);
            continue;
        }

        if ((size_t)n == cfg->candidate_count)
        {
            ++scans_returning_all;
        }

        for (i = 0u; i < (size_t)n; ++i)
        {
            size_t c;
            for (c = 0u; c < cfg->candidate_count; ++c)
            {
                if (cfg->candidates[c] == found[i])
                {
                    ++hits[c];
                    seen_type[c] = types[i];
                    break;
                }
            }
        }
    }

    *device_count = 0u;
    for (i = 0u; i < cfg->candidate_count; ++i)
    {
        double rate = (cfg->scan_reps > 0u)
                          ? (100.0 * (double)hits[i] / (double)cfg->scan_reps)
                          : 0.0;
        printf("  0x%02X  found in %u/%u scans (%.2f%%)  type=0x%02X%s\n",
               cfg->candidates[i], hits[i], cfg->scan_reps, rate, seen_type[i],
               (hits[i] == 0u) ? "   << NEVER FOUND" : "");

        if (hits[i] > 0u && *device_count < MAX_FOUND)
        {
            device_stats_t *d = &devices[(*device_count)++];
            memset(d, 0, sizeof(*d));
            d->addr = cfg->candidates[i];
            d->type_id = seen_type[i];
            d->rtt_min_ms = 1e18;
            d->rtt_max_ms = 0.0;
        }
    }

    printf("  scans returning the full candidate set: %u/%u\n",
           scans_returning_all, cfg->scan_reps);
    printf("\n");

    return (int)scans_returning_all;
}

/* ------------------------------------------------------------------ phase 2 */

static void phase_cycles(crumbs_context_t *ctx,
                         crumbs_linux_i2c_t *bus,
                         const bench_cfg_t *cfg,
                         device_stats_t *devices,
                         size_t device_count)
{
    size_t d;
    unsigned i;
    const double t_start = now_ms();

    printf("== Phase 2: %u SET_REPLY(0x%02X)+read cycles per device, delay=%u us ==\n",
           cfg->cycles, cfg->opcode, cfg->delay_us);
    if (cfg->opcode == 0x00u)
        printf("  each reply is compared byte for byte with the device's first good one\n");

    for (d = 0u; d < device_count; ++d)
    {
        device_stats_t *dev = &devices[d];

        for (i = 0u; i < cfg->cycles; ++i)
        {
            crumbs_message_t q;
            crumbs_message_t reply;
            double t0;
            double dt;
            int rc;

            crumbs_msg_init(&q, 0u, CRUMBS_CMD_SET_REPLY);
            if (crumbs_msg_add_u8(&q, cfg->opcode) != 0)
            {
                ++dev->write_fail;
                continue;
            }

            t0 = now_ms();

            rc = crumbs_controller_send(ctx, dev->addr, &q,
                                        crumbs_linux_i2c_write, (void *)bus);
            if (rc != 0)
            {
                ++dev->write_fail;
                printf("FAIL label=%s addr=0x%02X cycle=%u t_ms=%.1f stage=write rc=%d\n",
                       cfg->label, dev->addr, i, t0 - t_start, rc);
                continue;
            }

            crumbs_linux_delay_us(cfg->delay_us);

            rc = crumbs_controller_read(ctx, dev->addr, &reply,
                                        crumbs_linux_read, (void *)bus);
            dt = now_ms() - t0;

            if (rc != 0)
            {
                ++dev->read_fail;
                printf("FAIL label=%s addr=0x%02X cycle=%u t_ms=%.1f stage=read rc=%d\n",
                       cfg->label, dev->addr, i, t0 - t_start, rc);
                continue;
            }

            if (reply.opcode != cfg->opcode)
            {
                ++dev->opcode_mismatch;
                printf("FAIL label=%s addr=0x%02X cycle=%u t_ms=%.1f stage=opcode got=0x%02X\n",
                       cfg->label, dev->addr, i, t0 - t_start, reply.opcode);
            }
            else if (cfg->opcode == 0x00u)
            {
                /* The version reply never changes, so any reply that passed the
                 * CRC but differs from the first one is undetected corruption. */
                if (!dev->have_ref)
                {
                    dev->ref = reply;
                    dev->have_ref = 1;
                }
                else if (reply.type_id != dev->ref.type_id ||
                         reply.data_len != dev->ref.data_len ||
                         memcmp(reply.data, dev->ref.data, reply.data_len) != 0)
                {
                    unsigned b;
                    ++dev->payload_mismatch;
                    printf("FAIL label=%s addr=0x%02X cycle=%u t_ms=%.1f stage=payload type=0x%02X len=%u data=",
                           cfg->label, dev->addr, i, t0 - t_start, reply.type_id,
                           (unsigned)reply.data_len);
                    for (b = 0u; b < reply.data_len && b < CRUMBS_MAX_PAYLOAD; ++b)
                        printf("%02X", reply.data[b]);
                    printf("\n");
                }
            }

            ++dev->ok;
            dev->rtt_sum_ms += dt;
            if (dt < dev->rtt_min_ms)
            {
                dev->rtt_min_ms = dt;
            }
            if (dt > dev->rtt_max_ms)
            {
                dev->rtt_max_ms = dt;
            }
        }

        printf("  0x%02X type=0x%02X  ok=%u write_fail=%u read_fail=%u opcode_mismatch=%u "
               "payload_mismatch=%u\n",
               dev->addr, dev->type_id, dev->ok, dev->write_fail,
               dev->read_fail, dev->opcode_mismatch, dev->payload_mismatch);
    }
    printf("\n");
}

/* ------------------------------------------------------------------ phase 4 */

#if CRUMBS_VERSION >= 1600
/* Binomial tail in log space: P(X <= k) for X ~ Bin(n, p). */
static double binom_cdf(unsigned k, unsigned n, double p)
{
    double sum = 0.0;
    unsigned i;
    if (p <= 0.0)
        return 1.0;
    if (p >= 1.0)
        return (k >= n) ? 1.0 : 0.0;
    for (i = 0u; i <= k; ++i)
    {
        double lc = lgamma((double)n + 1.0) - lgamma((double)i + 1.0) - lgamma((double)(n - i) + 1.0);
        sum += exp(lc + (double)i * log(p) + (double)(n - i) * log1p(-p));
    }
    return (sum > 1.0) ? 1.0 : sum;
}

/* Clopper-Pearson exact 95 % interval for k failures in n trials. */
static void clopper_pearson(unsigned k, unsigned n, double *lo, double *hi)
{
    double a;
    double b;
    int it;
    *lo = 0.0;
    *hi = 1.0;
    if (n == 0u)
        return;
    if (k > 0u)
    {
        /* lo: P(X >= k | p) = 0.025, i.e. 1 - cdf(k-1) = 0.025 */
        a = 0.0;
        b = 1.0;
        for (it = 0; it < 100; ++it)
        {
            double m = 0.5 * (a + b);
            if (1.0 - binom_cdf(k - 1u, n, m) < 0.025)
                a = m;
            else
                b = m;
        }
        *lo = 0.5 * (a + b);
    }
    if (k < n)
    {
        /* hi: P(X <= k | p) = 0.025 */
        a = 0.0;
        b = 1.0;
        for (it = 0; it < 100; ++it)
        {
            double m = 0.5 * (a + b);
            if (binom_cdf(k, n, m) > 0.025)
                a = m;
            else
                b = m;
        }
        *hi = 0.5 * (a + b);
    }
}

/* Confirmed SETs of each payload length to each device, one send each
 * (max_sends 1), so every frame is counted once: applied, refused or
 * rejected means it arrived intact; not advanced means it did not. The
 * library does not report re-sends, so the not-arrived rate stands in for
 * what a re-send would have to recover. Returns the frames that did not
 * arrive, plus every other failure. */
static unsigned phase_set(crumbs_context_t *ctx,
                          crumbs_linux_i2c_t *bus,
                          const bench_cfg_t *cfg,
                          const device_stats_t *devices,
                          size_t device_count)
{
    size_t d;
    unsigned len;
    unsigned bad = 0u;

    printf("== Phase 4: %u confirmed SETs (opcode 0x%02X) per payload length %u..%u, one send each ==\n",
           cfg->set_reps, (unsigned)cfg->set_opcode, cfg->set_len_min, cfg->set_len_max);

    for (d = 0u; d < device_count; ++d)
    {
        crumbs_device_t dev;

        memset(&dev, 0, sizeof(dev));
        dev.ctx = ctx;
        dev.addr = devices[d].addr;
        dev.write_fn = crumbs_linux_i2c_write;
        dev.read_fn = crumbs_linux_read;
        dev.delay_fn = crumbs_linux_delay_us;
        dev.io = (void *)bus;

        /* Decide once whether the peripheral can confirm a SET, from its
         * version reply, so a bus fault inside the sweep is counted as an
         * error rather than read as old firmware. */
        {
            crumbs_message_t q;
            crumbs_message_t reply;
            unsigned version = 0u;
            int vrc = -1;
            int attempt;

            for (attempt = 0; attempt < 3 && vrc != 0; ++attempt)
            {
                crumbs_msg_init(&q, 0u, CRUMBS_CMD_SET_REPLY);
                (void)crumbs_msg_add_u8(&q, 0x00u); /* the version reply */
                if (crumbs_controller_send(ctx, dev.addr, &q, crumbs_linux_i2c_write, (void *)bus) != 0)
                    continue;
                crumbs_linux_delay_us(CRUMBS_DEFAULT_QUERY_DELAY_US);
                if (crumbs_controller_read_expect(ctx, dev.addr, CRUMBS_TYPE_ID_ANY, 0x00u,
                                                  &reply, crumbs_linux_read, (void *)bus) != 0)
                    continue;
                if (reply.data_len < 5u) /* [CRUMBS_VERSION:u16][major][minor][patch] */
                    continue;
                version = (unsigned)reply.data[0] | ((unsigned)reply.data[1] << 8);
                vrc = 0;
            }
            if (vrc != 0)
            {
                printf("  0x%02X: no version reply in 3 attempts; skipped\n", dev.addr);
                ++bad;
                continue;
            }
            if (version < CRUMBS_ACK_MIN_VERSION)
            {
                printf("  0x%02X: CRUMBS %u, below CRUMBS_ACK_MIN_VERSION %u: it cannot confirm a "
                       "SET; skipped\n", dev.addr, version, (unsigned)CRUMBS_ACK_MIN_VERSION);
                ++bad;
                continue;
            }
        }

        for (len = cfg->set_len_min; len <= cfg->set_len_max; ++len)
        {
            unsigned n_applied = 0u, n_refused = 0u, n_rejected = 0u, n_lost = 0u;
            unsigned n_unknown = 0u, n_ack_mismatch = 0u, n_error = 0u;
            unsigned n_reply_mismatch = 0u;
            unsigned rep;
            unsigned decided;
            double lo;
            double hi;

            for (rep = 0u; rep < cfg->set_reps; ++rep)
            {
                crumbs_message_t m;
                unsigned b;
                int rc;

                crumbs_msg_init(&m, devices[d].type_id, (uint8_t)cfg->set_opcode);
                for (b = 0u; b < len; ++b)
                    (void)crumbs_msg_add_u8(&m, (uint8_t)(rep + b));

                rc = crumbs_controller_send_confirmed(&dev, &m, 1u, NULL);
                if (rc == CRUMBS_SET_APPLIED)
                    ++n_applied;
                else if (rc == CRUMBS_SET_REFUSED)
                    ++n_refused;
                else if (rc == CRUMBS_SET_REJECTED)
                    ++n_rejected;
                else if (rc == CRUMBS_SET_NOT_ADVANCED)
                    ++n_lost;
                else if (rc == CRUMBS_RX_ACK_UNKNOWN)
                    ++n_unknown;
                else if (rc == CRUMBS_RX_ACK_MISMATCH)
                    ++n_ack_mismatch;
                else if (rc == CRUMBS_RX_REPLY_MISMATCH)
                    ++n_reply_mismatch; /* a version or ack read answered with another opcode */
                else
                    ++n_error;
            }

            decided = n_applied + n_refused + n_rejected + n_lost;
            clopper_pearson(n_lost, decided, &lo, &hi);
            printf("RESULT label=%s phase=set addr=0x%02X opcode=0x%02X len=%u frame_bytes=%u "
                   "sends=%u applied=%u refused=%u rejected=%u not_arrived=%u unknown=%u "
                   "ack_mismatch=%u reply_mismatch=%u error=%u not_arrived_rate=%.4e "
                   "ci95_lo=%.4e ci95_hi=%.4e\n",
                   cfg->label, dev.addr, (unsigned)cfg->set_opcode, len, len + 4u,
                   cfg->set_reps, n_applied, n_refused, n_rejected, n_lost, n_unknown,
                   n_ack_mismatch, n_reply_mismatch, n_error,
                   (decided > 0u) ? ((double)n_lost / (double)decided) : 0.0, lo, hi);
            bad += n_lost + n_unknown + n_ack_mismatch + n_reply_mismatch + n_error;
        }
    }
    printf("\n");
    return bad;
}
#endif

/* --------------------------------------------------------------------- main */

int main(int argc, char **argv)
{
    bench_cfg_t cfg;
    crumbs_context_t ctx;
    crumbs_linux_i2c_t bus;
    device_stats_t devices[MAX_FOUND];
    size_t device_count = 0u;
    size_t d;
    int i;
    int rc;
    int full_scans;

    unsigned total_ok = 0u;
    unsigned total_write_fail = 0u;
    unsigned total_read_fail = 0u;
    unsigned total_mismatch = 0u;
    unsigned total_payload_mismatch = 0u;
    double total_rtt_ms = 0.0;
    uint32_t crc_errors;
    unsigned set_bad = 0u;

    memset(&cfg, 0, sizeof(cfg));
    cfg.bus_path = NULL;
    cfg.label = "UNLABELLED";
    cfg.scan_reps = 100u;
    cfg.cycles = 10000u;
    cfg.opcode = 0x00u;
    cfg.delay_us = 10000u;
    cfg.timeout_us = 25000u;
    cfg.strict = 1;
    cfg.set_opcode = -1;
    cfg.set_reps = 200u;
    cfg.set_len_min = 0u;
    cfg.set_len_max = CRUMBS_MAX_PAYLOAD;

    for (i = 1; i < argc; ++i)
    {
        const char *a = argv[i];
        const char *next = (i + 1 < argc) ? argv[i + 1] : NULL;

        if (strcmp(a, "--help") == 0 || strcmp(a, "-h") == 0)
        {
            usage(argv[0]);
            return 0;
        }
        if (!next)
        {
            fprintf(stderr, "option %s needs a value\n", a);
            return 2;
        }

        if (strcmp(a, "--bus") == 0)
        {
            cfg.bus_path = next;
        }
        else if (strcmp(a, "--label") == 0)
        {
            cfg.label = next;
        }
        else if (strcmp(a, "--candidates") == 0)
        {
            if (parse_candidates(next, cfg.candidates, MAX_CANDIDATES, &cfg.candidate_count) != 0)
            {
                return 2;
            }
        }
        else if (strcmp(a, "--scan-reps") == 0)
        {
            cfg.scan_reps = (unsigned)strtoul(next, NULL, 0);
        }
        else if (strcmp(a, "--cycles") == 0)
        {
            cfg.cycles = (unsigned)strtoul(next, NULL, 0);
        }
        else if (strcmp(a, "--opcode") == 0)
        {
            cfg.opcode = (uint8_t)strtoul(next, NULL, 0);
        }
        else if (strcmp(a, "--delay-us") == 0)
        {
            cfg.delay_us = (uint32_t)strtoul(next, NULL, 0);
        }
        else if (strcmp(a, "--timeout-us") == 0)
        {
            cfg.timeout_us = (uint32_t)strtoul(next, NULL, 0);
        }
        else if (strcmp(a, "--strict") == 0)
        {
            cfg.strict = (int)strtol(next, NULL, 0);
        }
        else if (strcmp(a, "--set-opcode") == 0)
        {
            unsigned long op;
            if (parse_ulong(next, 0xFFul, &op) != 0 || op == CRUMBS_CMD_SET_REPLY ||
                op == 0xFDul || op == 0x00ul)
            {
                fprintf(stderr, "--set-opcode must be 0x01-0xFF and not a reserved opcode "
                                "(0x00 GET_VERSION, 0xFD GET_ACK, 0xFE SET_REPLY)\n");
                return 2;
            }
            cfg.set_opcode = (int)op;
        }
        else if (strcmp(a, "--set-reps") == 0)
        {
            unsigned long n;
            if (parse_ulong(next, 1000000ul, &n) != 0 || n == 0ul)
            {
                fprintf(stderr, "--set-reps must be 1-1000000\n");
                return 2;
            }
            cfg.set_reps = (unsigned)n;
        }
        else if (strcmp(a, "--set-len") == 0)
        {
            char buf[32];
            char *colon;
            unsigned long lo = 0ul;
            unsigned long hi = 0ul;
            if (strlen(next) >= sizeof(buf))
            {
                fprintf(stderr, "--set-len must be MIN:MAX within 0:%u\n", (unsigned)CRUMBS_MAX_PAYLOAD);
                return 2;
            }
            strcpy(buf, next);
            colon = strchr(buf, ':');
            if (colon)
                *colon = '\0';
            if (parse_ulong(colon ? (buf[0] ? buf : "0") : buf, CRUMBS_MAX_PAYLOAD, &lo) != 0 ||
                (colon && parse_ulong(colon + 1, CRUMBS_MAX_PAYLOAD, &hi) != 0) || lo > (colon ? hi : lo))
            {
                fprintf(stderr, "--set-len must be MIN:MAX within 0:%u\n", (unsigned)CRUMBS_MAX_PAYLOAD);
                return 2;
            }
            cfg.set_len_min = (unsigned)lo;
            cfg.set_len_max = colon ? (unsigned)hi : (unsigned)lo;
        }
        else
        {
            fprintf(stderr, "unknown option %s\n", a);
            usage(argv[0]);
            return 2;
        }
        ++i;
    }

    if (!cfg.bus_path || cfg.candidate_count == 0u)
    {
        usage(argv[0]);
        return 2;
    }

    printf("crumbs_bench  label=%s bus=%s candidates=%zu\n",
           cfg.label, cfg.bus_path, cfg.candidate_count);
    printf("CRUMBS library version: %u\n", (unsigned)CRUMBS_VERSION);
    printf("\n");

    rc = crumbs_linux_init_controller(&ctx, &bus, cfg.bus_path, cfg.timeout_us);
    if (rc != 0)
    {
        fprintf(stderr, "crumbs_linux_init_controller(%s) failed rc=%d\n", cfg.bus_path, rc);
        return 1;
    }

    full_scans = phase_scan(&ctx, &bus, &cfg, devices, &device_count);

    if (device_count == 0u)
    {
        printf("No CRUMBS devices answered. Nothing to cycle.\n");
        printf("RESULT label=%s devices=0 status=no_devices\n", cfg.label);
        crumbs_linux_close(&bus);
        return 1;
    }

    /* Reset here so the CRC count covers phase 2 only — phase 1 deliberately
     * reads garbage off addresses that may not be CRUMBS devices, and those
     * decode failures are not bus errors. */
    crumbs_reset_crc_stats(&ctx);

    phase_cycles(&ctx, &bus, &cfg, devices, device_count);

    crc_errors = crumbs_get_crc_error_count(&ctx);

    if (cfg.set_opcode >= 0)
    {
#if CRUMBS_VERSION >= 1600
        set_bad = phase_set(&ctx, &bus, &cfg, devices, device_count);
#else
        printf("Phase 4 needs CRUMBS 0.16 or later (SET acknowledgement); skipped.\n\n");
        set_bad = 1u;
#endif
    }

    for (d = 0u; d < device_count; ++d)
    {
        total_ok += devices[d].ok;
        total_write_fail += devices[d].write_fail;
        total_read_fail += devices[d].read_fail;
        total_mismatch += devices[d].opcode_mismatch;
        total_payload_mismatch += devices[d].payload_mismatch;
        total_rtt_ms += devices[d].rtt_sum_ms;
    }

    printf("== Phase 3: summary ==\n");
    for (d = 0u; d < device_count; ++d)
    {
        const device_stats_t *dev = &devices[d];
        double mean = (dev->ok > 0u) ? (dev->rtt_sum_ms / (double)dev->ok) : 0.0;
        printf("RESULT label=%s addr=0x%02X type=0x%02X ok=%u write_fail=%u read_fail=%u "
               "opcode_mismatch=%u payload_mismatch=%u rtt_min_ms=%.3f rtt_mean_ms=%.3f "
               "rtt_max_ms=%.3f\n",
               cfg.label, dev->addr, dev->type_id, dev->ok, dev->write_fail,
               dev->read_fail, dev->opcode_mismatch, dev->payload_mismatch,
               (dev->ok > 0u) ? dev->rtt_min_ms : 0.0, mean, dev->rtt_max_ms);
    }

    printf("RESULT label=%s devices=%zu scan_reps=%u scans_full=%d cycles_per_device=%u "
           "strict=%d delay_us=%u opcode=0x%02X\n",
           cfg.label, device_count, cfg.scan_reps, full_scans, cfg.cycles,
           cfg.strict, cfg.delay_us, cfg.opcode);
    printf("RESULT label=%s total_ok=%u total_write_fail=%u total_read_fail=%u "
           "total_opcode_mismatch=%u total_payload_mismatch=%u crc_errors=%u\n",
           cfg.label, total_ok, total_write_fail, total_read_fail,
           total_mismatch, total_payload_mismatch, (unsigned)crc_errors);

    if (total_ok > 0u)
    {
        double mean_ms = total_rtt_ms / (double)total_ok;
        printf("RESULT label=%s mean_rtt_ms=%.3f queries_per_sec_per_device=%.2f\n",
               cfg.label, mean_ms, (mean_ms > 0.0) ? (1000.0 / mean_ms) : 0.0);
        printf("NOTE mean_rtt includes the configured %u us inter-stage delay; "
               "subtract it for transport-only cost.\n", cfg.delay_us);
    }

    crumbs_linux_close(&bus);

    /* Non-zero exit if anything failed, so a sweep driver notices without
     * parsing. A clean run is the only exit 0. */
    return (total_write_fail == 0u && total_read_fail == 0u && crc_errors == 0u &&
            total_mismatch == 0u && total_payload_mismatch == 0u && set_bad == 0u) ? 0 : 3;
}
