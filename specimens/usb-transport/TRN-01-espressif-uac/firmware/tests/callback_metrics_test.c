#include "trn01_callback_metrics.h"

#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static uint16_t read_u16_le(const uint8_t *bytes)
{
    return (uint16_t)bytes[0] | ((uint16_t)bytes[1] << 8);
}

static uint32_t read_u32_le(const uint8_t *bytes)
{
    return (uint32_t)bytes[0] | ((uint32_t)bytes[1] << 8) |
           ((uint32_t)bytes[2] << 16) | ((uint32_t)bytes[3] << 24);
}

#define CALLBACK_INTERVAL_GOLDEN_FILE "callback-interarrival-golden.txt"
#define CALLBACK_BOUNDARY_GOLDEN_FILE "callback-boundary-golden.txt"

static bool build_callback_interval_golden(const char *name,
                                           trn01_callback_interval_metrics_t *metrics)
{
    trn01_callback_interval_metrics_init(metrics, 48000u, 240u, 1000u);
    if (strcmp(name, "measured") == 0) {
        static const uint32_t intervals[TRN01_CALLBACK_INTERVAL_BUCKETS] = {
            180000u, 216000u, 234000u, 240000u, 264000u, 360000u, 480000u, 540000u,
        };
        static const uint32_t samples[TRN01_CALLBACK_INTERVAL_BUCKETS] = {
            100u, 100u, 200u, 300u, 100u, 100u, 80u, 20u,
        };
        uint32_t start_cycles = 1000u;
        trn01_callback_interval_metrics_record_start(metrics, start_cycles, 1u, 1u, 0u, 0u);
        for (size_t bucket = 0; bucket < TRN01_CALLBACK_INTERVAL_BUCKETS; ++bucket) {
            for (uint32_t sample = 0; sample < samples[bucket]; ++sample) {
                start_cycles += intervals[bucket];
                trn01_callback_interval_metrics_record_start(
                    metrics, start_cycles, 1u, 1u, 0u, 0u);
            }
        }
        return true;
    }
    if (strcmp(name, "reset-seed") == 0) {
        trn01_callback_interval_metrics_record_start(metrics, 1000u, 1u, 1u, 0u, 0u);
        trn01_callback_interval_metrics_record_start(metrics, 241000u, 1u, 1u, 0u, 0u);
        assert(metrics->interval_count == 1u);
        trn01_callback_interval_metrics_reset(metrics);
        trn01_callback_interval_metrics_record_start(metrics, 481000u, 2u, 1u, 5u, 5u);
        return true;
    }
    if (strcmp(name, "zero-delta") == 0) {
        trn01_callback_interval_metrics_record_start(metrics, 1000u, 1u, 1u, 0u, 0u);
        trn01_callback_interval_metrics_record_start(metrics, 1000u, 1u, 1u, 0u, 0u);
        return true;
    }
    if (strcmp(name, "cross-core") == 0) {
        trn01_callback_interval_metrics_record_start(metrics, 1000u, 1u, 1u, 0u, 0u);
        trn01_callback_interval_metrics_record_start(metrics, 241000u, 1u, 0u, 0u, 0u);
        trn01_callback_interval_metrics_record_start(metrics, 481000u, 1u, 0u, 0u, 0u);
        return true;
    }
    if (strcmp(name, "saturated") == 0) {
        trn01_callback_interval_metrics_record_start(metrics, 1000u, 1u, 1u, 0u, 0u);
        trn01_callback_interval_metrics_record_start(metrics, 241000u, 1u, 1u, 0u, 0u);
        metrics->interval_count = UINT32_MAX - 1u;
        metrics->interval_histogram[3] = UINT32_MAX - 1u;
        trn01_callback_interval_metrics_record_start(metrics, 481000u, 1u, 1u, 0u, 0u);
        return true;
    }
    return false;
}

static void report_to_hex(const uint8_t report[TRN01_CALLBACK_INTERVAL_REPORT_BYTES],
                          char hex[TRN01_CALLBACK_INTERVAL_REPORT_BYTES * 2u + 1u])
{
    static const char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < TRN01_CALLBACK_INTERVAL_REPORT_BYTES; ++i) {
        hex[i * 2u] = digits[report[i] >> 4];
        hex[i * 2u + 1u] = digits[report[i] & 0x0Fu];
    }
    hex[TRN01_CALLBACK_INTERVAL_REPORT_BYTES * 2u] = '\0';
}

static void assert_callback_interval_golden(const char *name,
                                            const trn01_callback_interval_metrics_t *metrics)
{
    uint8_t report[TRN01_CALLBACK_INTERVAL_REPORT_BYTES];
    char actual_hex[TRN01_CALLBACK_INTERVAL_REPORT_BYTES * 2u + 1u];
    const size_t encoded = trn01_callback_interval_metrics_encode(metrics, report, sizeof(report));
    assert(encoded == sizeof(report));
    if (encoded != sizeof(report)) {
        return;
    }
    report_to_hex(report, actual_hex);

    FILE *fixture = fopen(CALLBACK_INTERVAL_GOLDEN_FILE, "r");
    assert(fixture != NULL);
    if (fixture == NULL) {
        return;
    }
    const size_t name_length = strlen(name);
    char line[256];
    unsigned matches = 0u;
    while (fgets(line, sizeof(line), fixture) != NULL) {
        if (strncmp(line, name, name_length) != 0 || line[name_length] != '=') {
            continue;
        }
        char *expected_hex = line + name_length + 1u;
        expected_hex[strcspn(expected_hex, "\r\n")] = '\0';
        assert(strlen(expected_hex) == sizeof(actual_hex) - 1u);
        assert(strcmp(expected_hex, actual_hex) == 0);
        ++matches;
    }
    const int close_result = fclose(fixture);
    assert(close_result == 0);
    assert(matches == 1u);
}

static int emit_callback_interval_golden_vectors(void)
{
    static const char *const names[] = {
        "measured", "reset-seed", "zero-delta", "cross-core", "saturated",
    };
    FILE *fixture = fopen(CALLBACK_INTERVAL_GOLDEN_FILE, "w");
    if (fixture == NULL) {
        return 1;
    }
    for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); ++i) {
        trn01_callback_interval_metrics_t metrics;
        uint8_t report[TRN01_CALLBACK_INTERVAL_REPORT_BYTES];
        char hex[TRN01_CALLBACK_INTERVAL_REPORT_BYTES * 2u + 1u];
        if (!build_callback_interval_golden(names[i], &metrics) ||
            trn01_callback_interval_metrics_encode(&metrics, report, sizeof(report)) != sizeof(report)) {
            (void)fclose(fixture);
            return 1;
        }
        report_to_hex(report, hex);
        if (fprintf(fixture, "%s=%s\n", names[i], hex) < 0) {
            (void)fclose(fixture);
            return 1;
        }
    }
    return fclose(fixture) == 0 ? 0 : 1;
}

static void test_callback_interval_golden_vectors(void)
{
    static const char *const names[] = {
        "measured", "reset-seed", "zero-delta", "cross-core", "saturated",
    };
    for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); ++i) {
        trn01_callback_interval_metrics_t metrics;
        const bool built = build_callback_interval_golden(names[i], &metrics);
        assert(built);
        if (!built) {
            continue;
        }
        assert_callback_interval_golden(names[i], &metrics);
    }
}

static bool build_callback_boundary_golden(const char *name,
                                           trn01_callback_boundary_metrics_t *metrics)
{
    trn01_callback_boundary_metrics_init(metrics, 48000u, 240u, 1000u);
    if (strcmp(name, "measured") == 0) {
        static const uint32_t elapsed[TRN01_CALLBACK_BOUNDARY_BUCKETS] = {
            24000u, 60000u, 120000u, 180000u, 240000u, 360000u, 480000u, 480001u,
        };
        for (size_t i = 0; i < TRN01_CALLBACK_BOUNDARY_BUCKETS; ++i) {
            trn01_callback_boundary_metrics_record(metrics, 1000u, 1000u + elapsed[i],
                1u, 1u, 7u, 7u, 9u, 9u, i == 1u || i == 7u);
        }
        return true;
    }
    if (strcmp(name, "reset-race") == 0) {
        trn01_callback_boundary_metrics_record(metrics, 1000u, 25000u,
            1u, 1u, 7u, 7u, 8u, 9u, true);
        return true;
    }
    if (strcmp(name, "lifecycle-race") == 0) {
        trn01_callback_boundary_metrics_record(metrics, 1000u, 25000u,
            1u, 1u, 7u, 8u, 9u, 9u, true);
        return true;
    }
    if (strcmp(name, "generation-after-valid") == 0) {
        trn01_callback_boundary_metrics_record(metrics, 1000u, 25000u,
            1u, 1u, 7u, 7u, 9u, 9u, false);
        trn01_callback_boundary_metrics_record(metrics, 1000u, 25000u,
            1u, 1u, 7u, 8u, 9u, 9u, true);
        return true;
    }
    if (strcmp(name, "wrap") == 0) {
        trn01_callback_boundary_metrics_record(metrics, UINT32_MAX - 255u, 0x50u,
            1u, 1u, 7u, 7u, 9u, 9u, true);
        return true;
    }
    if (strcmp(name, "cross-core") == 0) {
        trn01_callback_boundary_metrics_record(metrics, 1000u, 25000u,
            1u, 0u, 7u, 7u, 9u, 9u, true);
        return true;
    }
    if (strcmp(name, "zero-delta") == 0) {
        trn01_callback_boundary_metrics_record(metrics, 1000u, 1000u,
            1u, 1u, 7u, 7u, 9u, 9u, false);
        return true;
    }
    if (strcmp(name, "saturated") == 0) {
        metrics->valid_sample_count = UINT32_MAX - 1u;
        metrics->error_return_count = UINT32_MAX - 1u;
        metrics->elapsed_histogram[0] = UINT32_MAX - 1u;
        metrics->min_elapsed_cycles = 24000u;
        metrics->max_elapsed_cycles = 24000u;
        trn01_callback_boundary_metrics_record(metrics, 1000u, 25000u,
            1u, 1u, 7u, 7u, 9u, 9u, true);
        return true;
    }
    return false;
}

static void report_to_hex_boundary(const uint8_t report[TRN01_CALLBACK_BOUNDARY_REPORT_BYTES],
                                   char hex[TRN01_CALLBACK_BOUNDARY_REPORT_BYTES * 2u + 1u])
{
    static const char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < TRN01_CALLBACK_BOUNDARY_REPORT_BYTES; ++i) {
        hex[i * 2u] = digits[report[i] >> 4];
        hex[i * 2u + 1u] = digits[report[i] & 0x0Fu];
    }
    hex[TRN01_CALLBACK_BOUNDARY_REPORT_BYTES * 2u] = '\0';
}

static void assert_callback_boundary_golden(const char *name,
                                            const trn01_callback_boundary_metrics_t *metrics)
{
    uint8_t report[TRN01_CALLBACK_BOUNDARY_REPORT_BYTES];
    char actual_hex[TRN01_CALLBACK_BOUNDARY_REPORT_BYTES * 2u + 1u];
    const size_t encoded = trn01_callback_boundary_metrics_encode(metrics, report, sizeof(report));
    assert(encoded == sizeof(report));
    if (encoded != sizeof(report)) {
        return;
    }
    report_to_hex_boundary(report, actual_hex);

    FILE *fixture = fopen(CALLBACK_BOUNDARY_GOLDEN_FILE, "r");
    assert(fixture != NULL);
    if (fixture == NULL) {
        return;
    }
    const size_t name_length = strlen(name);
    char line[256];
    unsigned matches = 0u;
    while (fgets(line, sizeof(line), fixture) != NULL) {
        if (strncmp(line, name, name_length) != 0 || line[name_length] != '=') {
            continue;
        }
        char *expected_hex = line + name_length + 1u;
        expected_hex[strcspn(expected_hex, "\r\n")] = '\0';
        assert(strlen(expected_hex) == sizeof(actual_hex) - 1u);
        assert(strcmp(expected_hex, actual_hex) == 0);
        ++matches;
    }
    assert(fclose(fixture) == 0);
    assert(matches == 1u);
}

static int emit_callback_boundary_golden_vectors(void)
{
    static const char *const names[] = {
        "measured", "reset-race", "lifecycle-race", "generation-after-valid",
        "wrap", "cross-core", "zero-delta", "saturated",
    };
    FILE *fixture = fopen(CALLBACK_BOUNDARY_GOLDEN_FILE, "w");
    if (fixture == NULL) {
        return 1;
    }
    for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); ++i) {
        trn01_callback_boundary_metrics_t metrics;
        uint8_t report[TRN01_CALLBACK_BOUNDARY_REPORT_BYTES];
        char hex[TRN01_CALLBACK_BOUNDARY_REPORT_BYTES * 2u + 1u];
        if (!build_callback_boundary_golden(names[i], &metrics) ||
            trn01_callback_boundary_metrics_encode(&metrics, report, sizeof(report)) != sizeof(report)) {
            (void)fclose(fixture);
            return 1;
        }
        report_to_hex_boundary(report, hex);
        if (fprintf(fixture, "%s=%s\n", names[i], hex) < 0) {
            (void)fclose(fixture);
            return 1;
        }
    }
    return fclose(fixture) == 0 ? 0 : 1;
}

static void test_callback_boundary_golden_vectors(void)
{
    static const char *const names[] = {
        "measured", "reset-race", "lifecycle-race", "generation-after-valid",
        "wrap", "cross-core", "zero-delta", "saturated",
    };
    for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); ++i) {
        trn01_callback_boundary_metrics_t metrics;
        const bool built = build_callback_boundary_golden(names[i], &metrics);
        assert(built);
        if (built) {
            assert_callback_boundary_golden(names[i], &metrics);
        }
    }
}

static void test_callback_boundary_reset_preserves_profile(void)
{
    trn01_callback_boundary_metrics_t metrics;
    trn01_callback_boundary_metrics_init(&metrics, 48000u, 240u, 1000u);
    trn01_callback_boundary_metrics_record(&metrics, 1000u, 25000u,
        1u, 1u, 7u, 7u, 9u, 9u, true);
    assert(metrics.valid_sample_count == 1u && metrics.error_return_count == 1u);
    trn01_callback_boundary_metrics_reset(&metrics);
    assert(metrics.sample_rate_hz == 48000u && metrics.cpu_mhz == 240u);
    assert(metrics.nominal_interval_us == 1000u && metrics.nominal_interval_cycles == 240000u);
    assert(metrics.valid_sample_count == 0u && metrics.error_return_count == 0u);
    assert(metrics.min_elapsed_cycles == 0u && metrics.max_elapsed_cycles == 0u);
    for (size_t i = 0; i < TRN01_CALLBACK_BOUNDARY_BUCKETS; ++i) {
        assert(metrics.elapsed_histogram[i] == 0u);
    }
}

static void test_callback_boundary_wire_and_bounds(void)
{
    trn01_callback_boundary_metrics_t metrics;
    trn01_callback_boundary_metrics_init(&metrics, 48000u, 240u, 1000u);
    trn01_callback_boundary_metrics_record(&metrics, 1000u, 25000u,
        1u, 1u, 7u, 7u, 9u, 9u, true);
    uint8_t report[TRN01_CALLBACK_BOUNDARY_REPORT_BYTES + 1u];
    memset(report, 0xA5, sizeof(report));
    assert(trn01_callback_boundary_metrics_encode(&metrics, report, sizeof(report) - 2u) == 0u);
    assert(report[0] == 0xA5u);
    assert(trn01_callback_boundary_metrics_encode(&metrics, report, sizeof(report)) ==
           TRN01_CALLBACK_BOUNDARY_REPORT_BYTES);
    assert(report[0] == TRN01_CALLBACK_BOUNDARY_REPORT_VERSION);
    assert(report[1] == 0x02u);
    assert(read_u16_le(report + 2) == 240u);
    assert(read_u32_le(report + 4) == 48000u);
    assert(read_u32_le(report + 8) == 240000u);
    assert(read_u32_le(report + 12) == 1u);
    assert(read_u32_le(report + 16) == 1u);
    assert(read_u32_le(report + 20) == 24000u);
    assert(read_u32_le(report + 24) == 24000u);
    assert(read_u32_le(report + 28u + 0u * 4u) == 1u);
    static const uint16_t expected_bounds[TRN01_CALLBACK_BOUNDARY_BUCKETS] = {
        100u, 250u, 500u, 750u, 1000u, 1500u, 2000u, UINT16_MAX,
    };
    for (size_t i = 0; i < TRN01_CALLBACK_BOUNDARY_BUCKETS; ++i) {
        assert(trn01_callback_boundary_upper_permille[i] == expected_bounds[i]);
    }
}

static void test_utilization_bins_and_deadline(void)
{
    trn01_callback_metrics_t metrics;
    trn01_callback_metrics_init(&metrics, 48000u, 240u);
    assert(metrics.cycles_per_frame_q16 == 5000u * 65536u);

    static const uint32_t total_cycles[TRN01_CALLBACK_METRIC_BUCKETS] = {
        24000u, 60000u, 120000u, 180000u, 240000u, 360000u, 480000u, 480240u,
    };
    for (uint32_t i = 0; i < TRN01_CALLBACK_METRIC_BUCKETS; ++i) {
        const uint32_t observer = 100u;
        const uint32_t work = total_cycles[i] - observer;
        trn01_callback_metrics_record_work(&metrics, work, 48u, i % 2u, i % 2u);
        trn01_callback_metrics_record_preupdate_observation(&metrics, work, 48u, observer);
    }

    assert(metrics.callback_count == TRN01_CALLBACK_METRIC_BUCKETS);
    assert(metrics.processed_frames == 8u * 48u);
    assert(metrics.core_mask_and_flags == 0x03u);
    assert(metrics.deadline_misses == 3u); /* 1,500, 2,000, and 2,001 permille exceed the block budget. */
    assert(metrics.max_total_utilization_permille == 2001u);
    assert(metrics.max_preupdate_observation_cycles == 100u);
    for (uint32_t i = 0; i < TRN01_CALLBACK_METRIC_BUCKETS; ++i) {
        assert(metrics.utilization_histogram[i] == 1u);
    }

    trn01_callback_metrics_record_work(&metrics, 239500u, 48u, 0u, 0u);
    trn01_callback_metrics_record_preupdate_observation(&metrics, 239500u, 48u, 500u);
    assert(metrics.deadline_misses == 3u); /* Exact deadline is still on time. */
    trn01_callback_metrics_record_work(&metrics, 239500u, 48u, 0u, 0u);
    trn01_callback_metrics_record_preupdate_observation(&metrics, 239500u, 48u, 501u);
    assert(metrics.deadline_misses == 4u); /* The pre-update observation interval is included in the estimate. */

    trn01_callback_metrics_record_work(&metrics, 123u, 0u, 8u, 8u);
    trn01_callback_metrics_record_preupdate_observation(&metrics, 123u, 0u, 20u);
    assert(metrics.callback_count == 11u);
    assert(metrics.processed_frames == 10u * 48u);
    assert(metrics.core_mask_and_flags == (0x03u | TRN01_CALLBACK_METRIC_CROSS_CORE_FLAG));
    assert(metrics.deadline_misses == 4u);
    uint32_t histogram_total = 0;
    for (uint32_t i = 0; i < TRN01_CALLBACK_METRIC_BUCKETS; ++i) {
        histogram_total += metrics.utilization_histogram[i];
    }
    assert(histogram_total == 10u);
}

static void test_deadline_utilization_rounds_up(void)
{
    trn01_callback_metrics_t metrics;
    trn01_callback_metrics_init(&metrics, 48000u, 240u);

    trn01_callback_metrics_record_work(&metrics, 239500u, 48u, 1u, 1u);
    trn01_callback_metrics_record_preupdate_observation(&metrics, 239500u, 48u, 500u);
    assert(metrics.deadline_misses == 0u);
    assert(metrics.max_total_utilization_permille == 1000u);
    assert(metrics.utilization_histogram[4] == 1u); /* Exact deadline belongs to <=1000‰. */

    trn01_callback_metrics_record_work(&metrics, 239500u, 48u, 1u, 1u);
    trn01_callback_metrics_record_preupdate_observation(&metrics, 239500u, 48u, 501u);
    assert(metrics.deadline_misses == 1u);
    assert(metrics.max_total_utilization_permille == 1001u);
    assert(metrics.utilization_histogram[4] == 1u);
    assert(metrics.utilization_histogram[5] == 1u); /* One cycle over belongs to <=1500‰. */
}

static void test_saturated_metric_fields_are_flagged(void)
{
    trn01_callback_metrics_t metrics;
    trn01_callback_metrics_init(&metrics, 48000u, 240u);
    trn01_callback_metrics_record_work(&metrics, UINT32_MAX, 48u, 1u, 1u);
    trn01_callback_metrics_record_preupdate_observation(&metrics, UINT32_MAX, 48u,
                                                       (uint32_t)UINT16_MAX + 1u);
    assert(metrics.core_mask_and_flags & TRN01_CALLBACK_METRIC_PREUPDATE_OBSERVATION_SATURATED_FLAG);
    assert(metrics.core_mask_and_flags & TRN01_CALLBACK_METRIC_SERVICE_BUDGET_SATURATED_FLAG);
    assert(metrics.max_preupdate_observation_cycles == UINT16_MAX);
    assert(metrics.max_total_utilization_permille == UINT16_MAX);
}

static void test_long_run_counter_saturation_is_flagged(void)
{
    trn01_callback_metrics_t metrics;
    trn01_callback_metrics_init(&metrics, 48000u, 240u);
    metrics.callback_count = UINT32_MAX;
    metrics.processed_frames = UINT32_MAX;
    metrics.deadline_misses = UINT32_MAX;
    metrics.utilization_histogram[TRN01_CALLBACK_METRIC_BUCKETS - 1u] = UINT32_MAX;
    trn01_callback_metrics_record_work(&metrics, UINT32_MAX, 48u, 1u, 1u);
    trn01_callback_metrics_record_preupdate_observation(&metrics, UINT32_MAX, 48u, 100u);
    assert(metrics.callback_count == UINT32_MAX && metrics.processed_frames == UINT32_MAX);
    assert(metrics.deadline_misses == UINT32_MAX);
    assert(metrics.utilization_histogram[TRN01_CALLBACK_METRIC_BUCKETS - 1u] == UINT32_MAX);
    assert(metrics.core_mask_and_flags & TRN01_CALLBACK_METRIC_COUNTERS_SATURATED_FLAG);
}

static void test_cross_core_sample_is_flagged_and_excluded(void)
{
    trn01_callback_metrics_t metrics;
    trn01_callback_metrics_init(&metrics, 48000u, 240u);
    trn01_callback_metrics_record_work(&metrics, 1000u, 48u, 0u, 1u);
    assert(metrics.callback_count == 1u && metrics.processed_frames == 48u);
    assert(metrics.core_mask_and_flags == (0x03u | TRN01_CALLBACK_METRIC_CROSS_CORE_FLAG));
    assert(metrics.max_elapsed_service_cycles == 0u && metrics.deadline_misses == 0u);
    for (size_t i = 0; i < TRN01_CALLBACK_METRIC_BUCKETS; ++i) {
        assert(metrics.utilization_histogram[i] == 0u);
    }
}

static void test_reset_keeps_profile_and_clears_counters(void)
{
    trn01_callback_metrics_t metrics;
    trn01_callback_metrics_init(&metrics, 48000u, 240u);
    trn01_callback_metrics_record_work(&metrics, 400u, 48u, 0u, 0u);
    trn01_callback_metrics_record_preupdate_observation(&metrics, 400u, 48u, 20u);
    trn01_callback_metrics_reset(&metrics);
    assert(metrics.sample_rate_hz == 48000u);
    assert(metrics.cpu_mhz == 240u);
    assert(metrics.cycles_per_frame_q16 == 5000u * 65536u);
    assert(metrics.callback_count == 0u && metrics.processed_frames == 0u);
    assert(metrics.max_elapsed_service_cycles == 0u && metrics.deadline_misses == 0u);
    assert(metrics.max_preupdate_observation_cycles == 0u && metrics.core_mask_and_flags == 0u);
    for (size_t i = 0; i < TRN01_CALLBACK_METRIC_BUCKETS; ++i) {
        assert(metrics.utilization_histogram[i] == 0u);
    }
}

static void test_report_encoding(void)
{
    trn01_callback_metrics_t metrics;
    trn01_callback_metrics_init(&metrics, 48000u, 240u);
    trn01_callback_metrics_record_work(&metrics, 12000u, 48u, 1u, 1u);
    trn01_callback_metrics_record_preupdate_observation(&metrics, 12000u, 48u, 80u);

    uint8_t report[TRN01_CALLBACK_METRIC_REPORT_BYTES + 1u];
    memset(report, 0xA5, sizeof(report));
    assert(trn01_callback_metrics_encode(&metrics, report, sizeof(report) - 2u) == 0u);
    assert(report[0] == 0xA5u);
    assert(trn01_callback_metrics_encode(&metrics, report, sizeof(report)) == TRN01_CALLBACK_METRIC_REPORT_BYTES);
    assert(report[0] == TRN01_CALLBACK_METRIC_REPORT_VERSION);
    assert(report[1] == 0x02u);
    assert(read_u16_le(report + 2) == 240u);
    assert(read_u32_le(report + 4) == 48000u);
    assert(read_u32_le(report + 8) == 1u);
    assert(read_u32_le(report + 12) == 48u);
    assert(read_u32_le(report + 16) == 12000u);
    assert(read_u32_le(report + 20) == 0u);
    assert(read_u16_le(report + 24) == 51u); /* 12,080 / 240,000 rounds up to 51 permille. */
    assert(read_u16_le(report + 26) == 80u);
    assert(read_u32_le(report + 28) == 1u);
    for (size_t i = 1; i < TRN01_CALLBACK_METRIC_BUCKETS; ++i) {
        assert(read_u32_le(report + 28u + i * 4u) == 0u);
    }
    assert(trn01_callback_utilization_upper_permille[TRN01_CALLBACK_METRIC_BUCKETS - 1u] == UINT16_MAX);
}

static void test_interval_first_sample_generation_and_reset(void)
{
    trn01_callback_interval_metrics_t metrics;
    trn01_callback_interval_metrics_init(&metrics, 48000u, 240u, 1000u);
    assert(metrics.nominal_interval_cycles == 240000u);

    trn01_callback_interval_metrics_record_start(&metrics, 1000u, 7u, 1u, 0u, 0u);
    assert(metrics.has_last_callback && metrics.interval_count == 0u);
    trn01_callback_interval_metrics_record_start(&metrics, 241000u, 7u, 1u, 0u, 0u);
    assert(metrics.interval_count == 1u);
    assert(metrics.min_interarrival_cycles == 240000u);
    assert(metrics.max_interarrival_cycles == 240000u);
    assert(metrics.max_absolute_deviation_cycles == 0u);
    assert(metrics.interval_histogram[3] == 1u); /* 1000‰ is in the <=1025‰ bin. */

    trn01_callback_interval_metrics_record_start(&metrics, 481000u, 8u, 1u, 0u, 0u);
    assert(metrics.interval_count == 1u); /* A generation change only seeds a new baseline. */
    trn01_callback_interval_metrics_record_start(&metrics, 721000u, 8u, 1u, 0u, 0u);
    assert(metrics.interval_count == 2u);

    trn01_callback_interval_metrics_reset(&metrics);
    assert(metrics.sample_rate_hz == 48000u && metrics.cpu_mhz == 240u);
    assert(metrics.nominal_interval_us == 1000u && metrics.nominal_interval_cycles == 240000u);
    assert(metrics.interval_count == 0u && !metrics.has_last_callback);
    assert(metrics.core_mask_and_flags == 0u);
    for (size_t i = 0; i < TRN01_CALLBACK_INTERVAL_BUCKETS; ++i) {
        assert(metrics.interval_histogram[i] == 0u);
    }
}

static void test_inflight_callback_cannot_seed_after_counter_reset(void)
{
    trn01_callback_metrics_t performance;
    trn01_callback_interval_metrics_t metrics;
    trn01_callback_metrics_init(&performance, 48000u, 240u);
    trn01_callback_interval_metrics_init(&metrics, 48000u, 240u, 1000u);
    if (trn01_callback_metrics_generation_matches(4u, 4u)) {
        trn01_callback_metrics_record_work(&performance, 100u, 48u, 1u, 1u);
        trn01_callback_interval_metrics_record_start(&metrics, 1000u, 7u, 1u, 4u, 4u);
    }
    assert(performance.callback_count == 1u && metrics.has_last_callback);

    // A callback captured generation 4 at entry, then completes after reset to generation 5.
    trn01_callback_metrics_reset(&performance);
    trn01_callback_interval_metrics_reset(&metrics);
    if (trn01_callback_metrics_generation_matches(4u, 5u)) {
        trn01_callback_metrics_record_work(&performance, 100u, 48u, 1u, 1u);
        trn01_callback_interval_metrics_record_start(&metrics, 241000u, 7u, 1u, 4u, 5u);
    }
    assert(performance.callback_count == 0u && performance.processed_frames == 0u);
    assert(metrics.interval_count == 0u && !metrics.has_last_callback);

    if (trn01_callback_metrics_generation_matches(5u, 5u)) {
        trn01_callback_metrics_record_work(&performance, 100u, 48u, 1u, 1u);
        trn01_callback_interval_metrics_record_start(&metrics, 481000u, 8u, 1u, 5u, 5u);
    }
    assert(metrics.interval_count == 0u && metrics.has_last_callback);
    if (trn01_callback_metrics_generation_matches(5u, 5u)) {
        trn01_callback_metrics_record_work(&performance, 100u, 48u, 1u, 1u);
        trn01_callback_interval_metrics_record_start(&metrics, 721000u, 8u, 1u, 5u, 5u);
    }
    assert(performance.callback_count == 2u && performance.processed_frames == 96u);
    assert(metrics.interval_count == 1u && metrics.min_interarrival_cycles == 240000u);
}

static void test_interval_wrap_cross_core_and_boundaries(void)
{
    trn01_callback_interval_metrics_t metrics;
    trn01_callback_interval_metrics_init(&metrics, 48000u, 1u, 1000u);

    trn01_callback_interval_metrics_record_start(&metrics, 0xFFFFFF00u, 1u, 1u, 0u, 0u);
    trn01_callback_interval_metrics_record_start(&metrics, 0x00000100u, 1u, 1u, 0u, 0u);
    assert(metrics.interval_count == 1u);
    assert(metrics.min_interarrival_cycles == 512u); /* Unsigned CCOUNT wrap. */
    assert(metrics.max_absolute_deviation_cycles == 488u);
    assert(metrics.interval_histogram[0] == 1u); /* 512 / 1000 = 512‰, <=750‰. */

    trn01_callback_interval_metrics_record_start(&metrics, 0x000004E8u, 1u, 0u, 0u, 0u);
    assert(metrics.interval_count == 1u); /* Never subtract core-local CCOUNT across CPUs. */
    assert(metrics.core_mask_and_flags & TRN01_CALLBACK_INTERVAL_CROSS_CORE_FLAG);
    trn01_callback_interval_metrics_record_start(&metrics, 0x000008D0u, 1u, 0u, 0u, 0u);
    assert(metrics.interval_count == 2u);
    assert(metrics.interval_histogram[3] == 1u); /* Exactly 1000‰. */
    assert(metrics.core_mask_and_flags == (0x03u | TRN01_CALLBACK_INTERVAL_CROSS_CORE_FLAG));

    trn01_callback_interval_metrics_init(&metrics, 48000u, 240u, 1000u);
    trn01_callback_interval_metrics_record_start(&metrics, 1000u, 1u, 1u, 0u, 0u);
    trn01_callback_interval_metrics_record_start(&metrics, 1000u, 1u, 1u, 0u, 0u);
    assert(metrics.interval_count == 0u && metrics.min_interarrival_cycles == 0u);
    assert(metrics.max_interarrival_cycles == 0u && metrics.interval_histogram[0] == 0u);
    assert(metrics.core_mask_and_flags ==
           (0x02u | TRN01_CALLBACK_INTERVAL_AMBIGUOUS_FLAG));
    /* The zero modulo delta is rebased; later nonzero intervals remain measurable. */
    trn01_callback_interval_metrics_record_start(&metrics, 241000u, 1u, 1u, 0u, 0u);
    assert(metrics.interval_count == 1u && metrics.min_interarrival_cycles == 240000u);
    assert(metrics.max_interarrival_cycles == 240000u && metrics.interval_histogram[3] == 1u);
    assert(metrics.core_mask_and_flags & TRN01_CALLBACK_INTERVAL_AMBIGUOUS_FLAG);
}

static void test_interval_bucket_boundaries_and_saturation(void)
{
    trn01_callback_interval_metrics_t metrics;
    trn01_callback_interval_metrics_init(&metrics, 48000u, 1u, 1000u);
    static const uint32_t cycles[] = {750u, 900u, 975u, 1025u, 1100u, 1500u, 2000u, 2001u};
    for (size_t i = 0; i + 1u < TRN01_CALLBACK_INTERVAL_BUCKETS; ++i) {
        assert(metrics.interval_bucket_upper_cycles[i] == cycles[i]);
    }
    uint32_t previous = 100u;
    trn01_callback_interval_metrics_record_start(&metrics, previous, 1u, 1u, 0u, 0u);
    for (size_t i = 0; i < sizeof(cycles) / sizeof(cycles[0]); ++i) {
        previous += cycles[i];
        trn01_callback_interval_metrics_record_start(&metrics, previous, 1u, 1u, 0u, 0u);
        assert(metrics.interval_histogram[i] == 1u);
    }
    assert(metrics.interval_count == 8u);
    assert(metrics.min_interarrival_cycles == 750u);
    assert(metrics.max_interarrival_cycles == 2001u);
    assert(metrics.max_absolute_deviation_cycles == 1001u);

    metrics.interval_count = UINT32_MAX - 1u;
    metrics.interval_histogram[7] = UINT32_MAX - 1u;
    trn01_callback_interval_metrics_record_start(&metrics, previous + 2001u, 1u, 1u, 0u, 0u);
    assert(metrics.interval_count == UINT32_MAX && metrics.interval_histogram[7] == UINT32_MAX);
    assert(metrics.core_mask_and_flags & TRN01_CALLBACK_INTERVAL_SATURATED_FLAG); /* Exact UINT32_MAX boundary. */
}

static void test_interval_thresholds_clamp_when_nominal_saturates(void)
{
    trn01_callback_interval_metrics_t metrics;
    trn01_callback_interval_metrics_init(&metrics, 48000u, UINT16_MAX, UINT32_MAX);
    assert(metrics.nominal_interval_cycles == UINT32_MAX);
    assert(metrics.core_mask_and_flags & TRN01_CALLBACK_INTERVAL_SATURATED_FLAG);
    assert(metrics.interval_bucket_upper_cycles[0] == 3221225471u);
    assert(metrics.interval_bucket_upper_cycles[TRN01_CALLBACK_INTERVAL_BUCKETS - 2u] == UINT32_MAX);
}

static void test_interval_report_encoding(void)
{
    trn01_callback_interval_metrics_t metrics;
    trn01_callback_interval_metrics_init(&metrics, 48000u, 240u, 1000u);
    trn01_callback_interval_metrics_record_start(&metrics, 1000u, 2u, 1u, 0u, 0u);
    trn01_callback_interval_metrics_record_start(&metrics, 241000u, 2u, 1u, 0u, 0u);
    trn01_callback_interval_metrics_record_start(&metrics, 487240u, 2u, 1u, 0u, 0u);

    uint8_t report[TRN01_CALLBACK_INTERVAL_REPORT_BYTES + 1u];
    memset(report, 0xA5, sizeof(report));
    assert(trn01_callback_interval_metrics_encode(&metrics, report,
           sizeof(report) - 2u) == 0u);
    assert(report[0] == 0xA5u);
    assert(trn01_callback_interval_metrics_encode(&metrics, report,
           sizeof(report)) == TRN01_CALLBACK_INTERVAL_REPORT_BYTES);
    assert(report[0] == TRN01_CALLBACK_INTERVAL_REPORT_VERSION);
    assert(report[1] == 0x02u);
    assert(read_u16_le(report + 2) == 240u);
    assert(read_u32_le(report + 4) == 48000u);
    assert(read_u32_le(report + 8) == 240000u);
    assert(read_u32_le(report + 12) == 2u);
    assert(read_u32_le(report + 16) == 240000u);
    assert(read_u32_le(report + 20) == 246240u);
    assert(read_u32_le(report + 24) == 6240u);
    assert(read_u32_le(report + 28u + 3u * 4u) == 1u);
    assert(read_u32_le(report + 28u + 4u * 4u) == 1u);
    static const uint16_t expected_bounds[TRN01_CALLBACK_INTERVAL_BUCKETS] = {
        750u, 900u, 975u, 1025u, 1100u, 1500u, 2000u, UINT16_MAX,
    };
    for (size_t i = 0; i < TRN01_CALLBACK_INTERVAL_BUCKETS; ++i) {
        assert(trn01_callback_interval_upper_permille[i] == expected_bounds[i]);
    }
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "--emit-interarrival-golden") == 0) {
        return emit_callback_interval_golden_vectors();
    }
    if (argc == 2 && strcmp(argv[1], "--emit-boundary-golden") == 0) {
        return emit_callback_boundary_golden_vectors();
    }
    assert(argc == 1);
    test_utilization_bins_and_deadline();
    test_deadline_utilization_rounds_up();
    test_cross_core_sample_is_flagged_and_excluded();
    test_saturated_metric_fields_are_flagged();
    test_long_run_counter_saturation_is_flagged();
    test_reset_keeps_profile_and_clears_counters();
    test_report_encoding();
    test_interval_first_sample_generation_and_reset();
    test_inflight_callback_cannot_seed_after_counter_reset();
    test_interval_wrap_cross_core_and_boundaries();
    test_interval_bucket_boundaries_and_saturation();
    test_interval_thresholds_clamp_when_nominal_saturates();
    test_interval_report_encoding();
    test_callback_interval_golden_vectors();
    test_callback_boundary_golden_vectors();
    test_callback_boundary_reset_preserves_profile();
    test_callback_boundary_wire_and_bounds();
    puts("TRN-01 callback metric, interval, and caller-boundary tests: PASS");
    return 0;
}
