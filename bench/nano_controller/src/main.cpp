/**
 * crumbs_bench with an Arduino as the I2C controller.
 *
 * The Linux harness (../crumbs_bench.c) measures the bus from a Pi. This
 * sketch runs the same phases with a microcontroller driving it, so the
 * controller's own I2C hardware is the variable:
 *
 *   phase 1  protocol-aware scan of the candidates, BENCH_SCAN_REPS times
 *   phase 2  BENCH_CYCLES SET_REPLY(BENCH_OPCODE) + read cycles per device,
 *            write and read failures counted apart, plus the CRC counter
 *   phase 4  (BENCH_SET_OPCODE >= 0) confirmed SETs swept over payload
 *            length, one send each, outcomes counted per length
 *
 * Output is the Linux harness's RESULT key=value lines, with two
 * differences: round-trip times are in microseconds (rtt_*_us), and phase 4
 * prints counts only. The not-arrived rate and its Clopper-Pearson interval
 * are computed from the counts on the host; an AVR has no double.
 *
 * Over USB serial at 115200: send "go <label>" to run, and the sketch ends
 * with "DONE label=<label> exit=<0|1|3>", the Linux harness's exit codes.
 */
#include <Arduino.h>
#include <Wire.h>
#include <crumbs_arduino.h>
#include <crumbs_message_helpers.h>
#include <string.h>

#ifndef BENCH_BUS_HZ
#define BENCH_BUS_HZ 50000UL
#endif
#ifndef BENCH_CANDIDATES
#define BENCH_CANDIDATES 0x10, 0x20, 0x30, 0x40
#endif
#ifndef BENCH_SCAN_REPS
#define BENCH_SCAN_REPS 100u
#endif
#ifndef BENCH_CYCLES
#define BENCH_CYCLES 1000u
#endif
#ifndef BENCH_OPCODE
#define BENCH_OPCODE 0x00u
#endif
#ifndef BENCH_DELAY_US
#define BENCH_DELAY_US 10000UL
#endif
#ifndef BENCH_TIMEOUT_US
#define BENCH_TIMEOUT_US 25000UL
#endif
#ifndef BENCH_SET_OPCODE
#define BENCH_SET_OPCODE 0x70
#endif
#ifndef BENCH_SET_REPS
#define BENCH_SET_REPS 200u
#endif
#ifndef BENCH_SET_LEN_MIN
#define BENCH_SET_LEN_MIN 0u
#endif
#ifndef BENCH_SET_LEN_MAX
#define BENCH_SET_LEN_MAX 27u
#endif

#if BENCH_SET_OPCODE == 0x00 || BENCH_SET_OPCODE == 0xFD || BENCH_SET_OPCODE == 0xFE
#error "BENCH_SET_OPCODE must not be a reserved opcode (0x00, 0xFD, 0xFE)"
#endif
#if BENCH_SET_LEN_MAX > CRUMBS_MAX_PAYLOAD || BENCH_SET_LEN_MIN > BENCH_SET_LEN_MAX
#error "BENCH_SET_LEN_MIN..BENCH_SET_LEN_MAX must lie within 0..CRUMBS_MAX_PAYLOAD"
#endif

static const uint8_t kCandidates[] = {BENCH_CANDIDATES};
static const size_t kCandidateCount = sizeof(kCandidates) / sizeof(kCandidates[0]);

struct device_stats
{
    uint8_t addr;
    uint8_t type_id;
    uint32_t ok;
    uint32_t write_fail;
    uint32_t read_fail;
    uint32_t opcode_mismatch;
    uint32_t payload_mismatch; /* CRC passed, bytes differ from the first good reply */
    bool have_ref;
    crumbs_message_t ref;
    uint32_t rtt_min_us;
    uint32_t rtt_max_us;
    uint64_t rtt_sum_us;
};

static crumbs_context_t ctx;
static device_stats devices[sizeof(kCandidates) / sizeof(kCandidates[0])];
static size_t device_count;
static char label[24];

static void hex2(uint8_t v)
{
    Serial.print(F("0x"));
    if (v < 0x10u)
        Serial.print('0');
    Serial.print(v, HEX);
}

static void result_head()
{
    Serial.print(F("RESULT label="));
    Serial.print(label);
}

static void kv(const __FlashStringHelper *key, uint32_t v)
{
    Serial.print(' ');
    Serial.print(key);
    Serial.print('=');
    Serial.print(v);
}

static void kv_hex(const __FlashStringHelper *key, uint8_t v)
{
    Serial.print(' ');
    Serial.print(key);
    Serial.print('=');
    hex2(v);
}

/* One FAIL line per failure, as the Linux harness prints: cycle, time, stage. */
static void fail_line(uint8_t addr, unsigned cycle, const __FlashStringHelper *stage)
{
    Serial.print(F("FAIL label="));
    Serial.print(label);
    kv_hex(F("addr"), addr);
    kv(F("cycle"), cycle);
    kv(F("t_ms"), millis());
    Serial.print(F(" stage="));
    Serial.print(stage);
}

/* ------------------------------------------------------------------ phase 1 */

static unsigned phase_scan()
{
    unsigned hits[sizeof(kCandidates) / sizeof(kCandidates[0])] = {0};
    uint8_t seen_type[sizeof(kCandidates) / sizeof(kCandidates[0])] = {0};
    unsigned full = 0u;

    Serial.println(F("== Phase 1: protocol-aware candidate scan =="));
    for (unsigned rep = 0u; rep < BENCH_SCAN_REPS; ++rep)
    {
        uint8_t found[sizeof(kCandidates) / sizeof(kCandidates[0])];
        uint8_t types[sizeof(kCandidates) / sizeof(kCandidates[0])];
        int n = crumbs_controller_scan_for_crumbs_candidates(
            &ctx, kCandidates, kCandidateCount, 1, crumbs_arduino_wire_write,
            crumbs_arduino_read, NULL, found, types, kCandidateCount, BENCH_TIMEOUT_US);
        if (n < 0)
            continue;
        if ((size_t)n == kCandidateCount)
            ++full;
        for (int i = 0; i < n; ++i)
            for (size_t c = 0u; c < kCandidateCount; ++c)
                if (kCandidates[c] == found[i])
                {
                    ++hits[c];
                    seen_type[c] = types[i];
                    break;
                }
    }

    device_count = 0u;
    for (size_t c = 0u; c < kCandidateCount; ++c)
    {
        Serial.print(F("  "));
        hex2(kCandidates[c]);
        Serial.print(F(" found in "));
        Serial.print(hits[c]);
        Serial.print('/');
        Serial.print(BENCH_SCAN_REPS);
        Serial.print(F(" scans, type="));
        hex2(seen_type[c]);
        Serial.println(hits[c] == 0u ? F("   << NEVER FOUND") : F(""));
        if (hits[c] > 0u)
        {
            device_stats *d = &devices[device_count++];
            memset(d, 0, sizeof(*d));
            d->addr = kCandidates[c];
            d->type_id = seen_type[c];
            d->rtt_min_us = 0xFFFFFFFFUL;
        }
    }
    return full;
}

/* ------------------------------------------------------------------ phase 2 */

static void phase_cycles()
{
    Serial.println(F("== Phase 2: SET_REPLY + read cycles =="));
    for (size_t d = 0u; d < device_count; ++d)
    {
        device_stats *dev = &devices[d];
        for (unsigned i = 0u; i < BENCH_CYCLES; ++i)
        {
            crumbs_message_t q;
            crumbs_message_t reply;

            crumbs_msg_init(&q, 0u, CRUMBS_CMD_SET_REPLY);
            (void)crumbs_msg_add_u8(&q, BENCH_OPCODE);

            uint32_t t0 = micros();
            if (crumbs_controller_send(&ctx, dev->addr, &q, crumbs_arduino_wire_write, NULL) != 0)
            {
                ++dev->write_fail;
                fail_line(dev->addr, i, F("write"));
                Serial.println();
                continue;
            }
            if (BENCH_DELAY_US >= 1000UL)
                delay(BENCH_DELAY_US / 1000UL);
            delayMicroseconds((unsigned int)(BENCH_DELAY_US % 1000UL));

            int rc = crumbs_controller_read(&ctx, dev->addr, &reply, crumbs_arduino_read, NULL);
            uint32_t dt = micros() - t0;
            if (rc != 0)
            {
                ++dev->read_fail;
                fail_line(dev->addr, i, F("read"));
                Serial.println();
                continue;
            }
            if (reply.opcode != BENCH_OPCODE)
            {
                ++dev->opcode_mismatch;
                fail_line(dev->addr, i, F("opcode"));
                kv_hex(F("got"), reply.opcode);
                Serial.println();
            }
            else if (BENCH_OPCODE == 0x00u)
            {
                /* The version reply never changes: a CRC-valid reply that
                 * differs from the first one is undetected corruption. */
                if (!dev->have_ref)
                {
                    dev->ref = reply;
                    dev->have_ref = true;
                }
                else if (reply.type_id != dev->ref.type_id || reply.data_len != dev->ref.data_len ||
                         memcmp(reply.data, dev->ref.data, reply.data_len) != 0)
                {
                    ++dev->payload_mismatch;
                    fail_line(dev->addr, i, F("payload"));
                    kv_hex(F("type"), reply.type_id);
                    kv(F("len"), reply.data_len);
                    Serial.print(F(" data="));
                    for (uint8_t b = 0u; b < reply.data_len && b < CRUMBS_MAX_PAYLOAD; ++b)
                    {
                        if (reply.data[b] < 0x10u)
                            Serial.print('0');
                        Serial.print(reply.data[b], HEX);
                    }
                    Serial.println();
                }
            }
            ++dev->ok;
            dev->rtt_sum_us += dt;
            if (dt < dev->rtt_min_us)
                dev->rtt_min_us = dt;
            if (dt > dev->rtt_max_us)
                dev->rtt_max_us = dt;
        }
    }
}

/* ------------------------------------------------------------------ phase 4 */

#if BENCH_SET_OPCODE >= 0
static uint32_t phase_set()
{
    uint32_t bad = 0u;

    Serial.println(F("== Phase 4: confirmed SETs over payload length, one send each =="));
    for (size_t d = 0u; d < device_count; ++d)
    {
        crumbs_device_t dev;
        memset(&dev, 0, sizeof(dev));
        dev.ctx = &ctx;
        dev.addr = devices[d].addr;
        dev.write_fn = crumbs_arduino_wire_write;
        dev.read_fn = crumbs_arduino_read;
        dev.delay_fn = crumbs_arduino_delay_us;
        dev.io = NULL;

        /* Decide once, from the version reply, whether it can confirm a SET. */
        unsigned version = 0u;
        bool have_version = false;
        for (int attempt = 0; attempt < 3 && !have_version; ++attempt)
        {
            crumbs_message_t q;
            crumbs_message_t reply;
            crumbs_msg_init(&q, 0u, CRUMBS_CMD_SET_REPLY);
            (void)crumbs_msg_add_u8(&q, 0x00u);
            if (crumbs_controller_send(&ctx, dev.addr, &q, crumbs_arduino_wire_write, NULL) != 0)
                continue;
            crumbs_arduino_delay_us(CRUMBS_DEFAULT_QUERY_DELAY_US);
            if (crumbs_controller_read_expect(&ctx, dev.addr, CRUMBS_TYPE_ID_ANY, 0x00u, &reply,
                                              crumbs_arduino_read, NULL) != 0)
                continue;
            if (reply.data_len < 5u)
                continue;
            version = (unsigned)reply.data[0] | ((unsigned)reply.data[1] << 8);
            have_version = true;
        }
        if (!have_version || version < CRUMBS_ACK_MIN_VERSION)
        {
            Serial.print(F("  "));
            hex2(dev.addr);
            Serial.println(have_version ? F(": below CRUMBS_ACK_MIN_VERSION; skipped")
                                        : F(": no version reply in 3 attempts; skipped"));
            ++bad;
            continue;
        }

        for (unsigned len = BENCH_SET_LEN_MIN; len <= BENCH_SET_LEN_MAX; ++len)
        {
            uint32_t applied = 0, refused = 0, rejected = 0, lost = 0;
            uint32_t unknown = 0, ack_mismatch = 0, reply_mismatch = 0, error = 0;

            for (unsigned rep = 0u; rep < BENCH_SET_REPS; ++rep)
            {
                crumbs_message_t m;
                crumbs_msg_init(&m, devices[d].type_id, (uint8_t)BENCH_SET_OPCODE);
                for (unsigned b = 0u; b < len; ++b)
                    (void)crumbs_msg_add_u8(&m, (uint8_t)(rep + b));

                int rc = crumbs_controller_send_confirmed(&dev, &m, 1u, NULL);
                if (rc == CRUMBS_SET_APPLIED)
                    ++applied;
                else if (rc == CRUMBS_SET_REFUSED)
                    ++refused;
                else if (rc == CRUMBS_SET_REJECTED)
                    ++rejected;
                else if (rc == CRUMBS_SET_NOT_ADVANCED)
                    ++lost;
                else if (rc == CRUMBS_RX_ACK_UNKNOWN)
                    ++unknown;
                else if (rc == CRUMBS_RX_ACK_MISMATCH)
                    ++ack_mismatch;
                else if (rc == CRUMBS_RX_REPLY_MISMATCH)
                    ++reply_mismatch;
                else
                    ++error;
            }

            result_head();
            Serial.print(F(" phase=set"));
            kv_hex(F("addr"), dev.addr);
            kv_hex(F("opcode"), (uint8_t)BENCH_SET_OPCODE);
            kv(F("len"), len);
            kv(F("frame_bytes"), len + 4u);
            kv(F("sends"), BENCH_SET_REPS);
            kv(F("applied"), applied);
            kv(F("refused"), refused);
            kv(F("rejected"), rejected);
            kv(F("not_arrived"), lost);
            kv(F("unknown"), unknown);
            kv(F("ack_mismatch"), ack_mismatch);
            kv(F("reply_mismatch"), reply_mismatch);
            kv(F("error"), error);
            Serial.println();
            bad += lost + unknown + ack_mismatch + reply_mismatch + error;
        }
    }
    return bad;
}
#endif

/* --------------------------------------------------------------------- run */

static int run()
{
    Serial.print(F("crumbs_bench_mcu label="));
    Serial.print(label);
    Serial.print(F(" crumbs="));
    Serial.print((unsigned)CRUMBS_VERSION);
    Serial.print(F(" bus_hz="));
    Serial.print(BENCH_BUS_HZ);
    Serial.print(F(" cpu_hz="));
    Serial.println(F_CPU);

    unsigned full = phase_scan();
    if (device_count == 0u)
    {
        result_head();
        Serial.println(F(" devices=0 status=no_devices"));
        return 1;
    }

    crumbs_reset_crc_stats(&ctx);
    phase_cycles();
    uint32_t crc_errors = crumbs_get_crc_error_count(&ctx);

    uint32_t set_bad = 0u;
#if BENCH_SET_OPCODE >= 0
    set_bad = phase_set();
#endif

    uint32_t tot_ok = 0, tot_wf = 0, tot_rf = 0, tot_mm = 0, tot_pm = 0;
    Serial.println(F("== Phase 3: summary =="));
    for (size_t d = 0u; d < device_count; ++d)
    {
        const device_stats *dev = &devices[d];
        result_head();
        kv_hex(F("addr"), dev->addr);
        kv_hex(F("type"), dev->type_id);
        kv(F("ok"), dev->ok);
        kv(F("write_fail"), dev->write_fail);
        kv(F("read_fail"), dev->read_fail);
        kv(F("opcode_mismatch"), dev->opcode_mismatch);
        kv(F("payload_mismatch"), dev->payload_mismatch);
        kv(F("rtt_min_us"), dev->ok ? dev->rtt_min_us : 0u);
        kv(F("rtt_mean_us"), dev->ok ? (uint32_t)(dev->rtt_sum_us / dev->ok) : 0u);
        kv(F("rtt_max_us"), dev->rtt_max_us);
        Serial.println();
        tot_ok += dev->ok;
        tot_wf += dev->write_fail;
        tot_rf += dev->read_fail;
        tot_mm += dev->opcode_mismatch;
        tot_pm += dev->payload_mismatch;
    }
    result_head();
    kv(F("devices"), device_count);
    kv(F("scan_reps"), BENCH_SCAN_REPS);
    kv(F("scans_full"), full);
    kv(F("cycles_per_device"), BENCH_CYCLES);
    kv(F("delay_us"), BENCH_DELAY_US);
    kv_hex(F("opcode"), BENCH_OPCODE);
    kv(F("bus_hz"), BENCH_BUS_HZ);
    Serial.println();
    result_head();
    kv(F("total_ok"), tot_ok);
    kv(F("total_write_fail"), tot_wf);
    kv(F("total_read_fail"), tot_rf);
    kv(F("total_opcode_mismatch"), tot_mm);
    kv(F("total_payload_mismatch"), tot_pm);
    kv(F("crc_errors"), crc_errors);
    Serial.println();

    return (tot_wf == 0u && tot_rf == 0u && crc_errors == 0u && tot_mm == 0u && tot_pm == 0u &&
            set_bad == 0u) ? 0 : 3;
}

void setup()
{
    Serial.begin(115200);
    while (!Serial)
        delay(1);
    crumbs_arduino_init_controller(&ctx);
    Wire.setClock(BENCH_BUS_HZ);
#if defined(WIRE_HAS_TIMEOUT)
    Wire.setWireTimeout(BENCH_TIMEOUT_US, true);
#endif
    Serial.println(F("crumbs_bench_mcu ready: send \"go <label>\""));
}

void loop()
{
    if (!Serial.available())
        return;
    char line[40];
    size_t n = Serial.readBytesUntil('\n', line, sizeof(line) - 1u);
    line[n] = '\0';
    while (n > 0u && (line[n - 1u] == '\r' || line[n - 1u] == ' '))
        line[--n] = '\0';
    if (strncmp(line, "go ", 3) != 0 || line[3] == '\0')
    {
        Serial.println(F("send \"go <label>\""));
        return;
    }
    strncpy(label, line + 3, sizeof(label) - 1u);
    label[sizeof(label) - 1u] = '\0';
    int code = run();
    Serial.print(F("DONE label="));
    Serial.print(label);
    Serial.print(F(" exit="));
    Serial.println(code);
}
