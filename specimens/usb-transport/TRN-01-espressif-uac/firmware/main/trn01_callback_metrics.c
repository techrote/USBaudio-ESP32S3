#include "trn01_callback_metrics.h"

#include <limits.h>
#include <string.h>

const uint16_t trn01_callback_utilization_upper_permille[TRN01_CALLBACK_METRIC_BUCKETS] = {
    100u, 250u, 500u, 750u, 1000u, 1500u, 2000u, UINT16_MAX,
};

static void put_u16_le(uint8_t *output, uint16_t value)
{
    output[0] = (uint8_t)value;
    output[1] = (uint8_t)(value >> 8);
}

static void put_u32_le(uint8_t *output, uint32_t value)
{
    output[0] = (uint8_t)value;
    output[1] = (uint8_t)(value >> 8);
    output[2] = (uint8_t)(value >> 16);
    output[3] = (uint8_t)(value >> 24);
}

static uint32_t saturating_add_u32(trn01_callback_metrics_t *metrics,
                                   uint32_t value, uint32_t increment)
{
    if (UINT32_MAX - value < increment) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_METRIC_COUNTERS_SATURATED_FLAG;
        return UINT32_MAX;
    }
    return value + increment;
}

static uint16_t clamp_u16(uint64_t value)
{
    return value > UINT16_MAX ? UINT16_MAX : (uint16_t)value;
}

void trn01_callback_metrics_init(trn01_callback_metrics_t *metrics,
                                uint32_t sample_rate_hz, uint32_t cpu_mhz)
{
    if (metrics == NULL) {
        return;
    }
    memset(metrics, 0, sizeof(*metrics));
    metrics->sample_rate_hz = sample_rate_hz;
    metrics->cpu_mhz = cpu_mhz;
    if (sample_rate_hz > 0 && cpu_mhz > 0) {
        const uint64_t cpu_hz_q16 = ((uint64_t)cpu_mhz * 1000000u) << 16;
        metrics->cycles_per_frame_q16 = (uint32_t)(cpu_hz_q16 / sample_rate_hz);
    }
}

void trn01_callback_metrics_reset(trn01_callback_metrics_t *metrics)
{
    if (metrics == NULL) {
        return;
    }
    const uint32_t sample_rate_hz = metrics->sample_rate_hz;
    const uint32_t cpu_mhz = metrics->cpu_mhz;
    trn01_callback_metrics_init(metrics, sample_rate_hz, cpu_mhz);
}

void trn01_callback_metrics_record_work(trn01_callback_metrics_t *metrics,
                                        uint32_t work_cycles, uint32_t frames,
                                        uint8_t start_core_id, uint8_t end_core_id)
{
    if (metrics == NULL) {
        return;
    }
    metrics->callback_count = saturating_add_u32(metrics, metrics->callback_count, 1u);
    metrics->processed_frames = saturating_add_u32(metrics, metrics->processed_frames, frames);
    if (start_core_id < 2u) {
        metrics->core_mask_and_flags |= (uint8_t)(1u << start_core_id);
    }
    if (end_core_id < 2u) {
        metrics->core_mask_and_flags |= (uint8_t)(1u << end_core_id);
    }
    if (start_core_id != end_core_id || start_core_id >= 2u) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_METRIC_CROSS_CORE_FLAG;
        return;
    }
    if (work_cycles > metrics->max_elapsed_service_cycles) {
        metrics->max_elapsed_service_cycles = work_cycles;
    }
}

void trn01_callback_metrics_record_preupdate_observation(trn01_callback_metrics_t *metrics,
                                                        uint32_t elapsed_service_cycles,
                                                        uint32_t frames,
                                                        uint32_t preupdate_observation_cycles)
{
    if (metrics == NULL) {
        return;
    }
    if (preupdate_observation_cycles > metrics->max_preupdate_observation_cycles) {
        metrics->max_preupdate_observation_cycles = clamp_u16(preupdate_observation_cycles);
    }
    if (preupdate_observation_cycles > UINT16_MAX) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_METRIC_PREUPDATE_OBSERVATION_SATURATED_FLAG;
    }
    if (frames == 0 || metrics->cycles_per_frame_q16 == 0) {
        return;
    }

    const uint64_t deadline_q16 = (uint64_t)frames * metrics->cycles_per_frame_q16;
    const uint64_t deadline_cycles = (deadline_q16 + 0x8000u) >> 16;
    if (deadline_cycles == 0) {
        return;
    }

    const uint64_t total_cycles = (uint64_t)elapsed_service_cycles + preupdate_observation_cycles;
    // Round up so any positive overrun is classified above the on-time (<=1000‰) bin.
    const uint64_t utilization = (total_cycles * 1000u + deadline_cycles - 1u) / deadline_cycles;
    const uint16_t utilization_permille = clamp_u16(utilization);
    if (utilization > UINT16_MAX) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_METRIC_SERVICE_BUDGET_SATURATED_FLAG;
    }
    if (utilization_permille > metrics->max_total_utilization_permille) {
        metrics->max_total_utilization_permille = utilization_permille;
    }
    if (total_cycles > deadline_cycles) {
        metrics->deadline_misses = saturating_add_u32(metrics, metrics->deadline_misses, 1u);
    }

    size_t bucket = TRN01_CALLBACK_METRIC_BUCKETS - 1u;
    for (size_t i = 0; i + 1u < TRN01_CALLBACK_METRIC_BUCKETS; ++i) {
        if (utilization <= trn01_callback_utilization_upper_permille[i]) {
            bucket = i;
            break;
        }
    }
    metrics->utilization_histogram[bucket] =
        saturating_add_u32(metrics, metrics->utilization_histogram[bucket], 1u);
}

size_t trn01_callback_metrics_encode(const trn01_callback_metrics_t *metrics,
                                    uint8_t *output, size_t output_capacity)
{
    if (metrics == NULL || output == NULL || output_capacity < TRN01_CALLBACK_METRIC_REPORT_BYTES) {
        return 0;
    }

    output[0] = TRN01_CALLBACK_METRIC_REPORT_VERSION;
    output[1] = metrics->core_mask_and_flags;
    put_u16_le(output + 2, (uint16_t)(metrics->cpu_mhz > UINT16_MAX ? UINT16_MAX : metrics->cpu_mhz));
    put_u32_le(output + 4, metrics->sample_rate_hz);
    put_u32_le(output + 8, metrics->callback_count);
    put_u32_le(output + 12, metrics->processed_frames);
    put_u32_le(output + 16, metrics->max_elapsed_service_cycles);
    put_u32_le(output + 20, metrics->deadline_misses);
    put_u16_le(output + 24, metrics->max_total_utilization_permille);
    put_u16_le(output + 26, metrics->max_preupdate_observation_cycles);
    for (size_t i = 0; i < TRN01_CALLBACK_METRIC_BUCKETS; ++i) {
        put_u32_le(output + 28u + i * 4u, metrics->utilization_histogram[i]);
    }
    return TRN01_CALLBACK_METRIC_REPORT_BYTES;
}
