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

int main(void)
{
    test_utilization_bins_and_deadline();
    test_deadline_utilization_rounds_up();
    test_cross_core_sample_is_flagged_and_excluded();
    test_saturated_metric_fields_are_flagged();
    test_long_run_counter_saturation_is_flagged();
    test_reset_keeps_profile_and_clears_counters();
    test_report_encoding();
    puts("TRN-01 callback metrics tests: PASS");
    return 0;
}
