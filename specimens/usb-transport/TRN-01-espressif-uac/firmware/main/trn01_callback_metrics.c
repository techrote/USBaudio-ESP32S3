#include "trn01_callback_metrics.h"

#ifdef ESP_PLATFORM
#include "sdkconfig.h"
#endif

#include <limits.h>
#include <string.h>

#if CONFIG_TRN01_CALLBACK_METRICS
const uint16_t trn01_callback_utilization_upper_permille[TRN01_CALLBACK_METRIC_BUCKETS] = {
    100u, 250u, 500u, 750u, 1000u, 1500u, 2000u, UINT16_MAX,
};
#endif

#if CONFIG_TRN01_CALLBACK_INTERVAL_METRICS
const uint16_t trn01_callback_interval_upper_permille[TRN01_CALLBACK_INTERVAL_BUCKETS] = {
    750u, 900u, 975u, 1025u, 1100u, 1500u, 2000u, UINT16_MAX,
};
#endif

#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
const uint16_t trn01_callback_boundary_upper_permille[TRN01_CALLBACK_BOUNDARY_BUCKETS] = {
    100u, 250u, 500u, 750u, 1000u, 1500u, 2000u, UINT16_MAX,
};
#endif

#if CONFIG_TRN01_CALLBACK_METRICS || CONFIG_TRN01_CALLBACK_INTERVAL_METRICS || \
    CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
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
#endif

#if CONFIG_TRN01_CALLBACK_METRICS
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
#endif

#if CONFIG_TRN01_CALLBACK_INTERVAL_METRICS
static uint32_t saturating_interval_add(trn01_callback_interval_metrics_t *metrics,
                                        uint32_t value, uint32_t increment)
{
    if (UINT32_MAX - value <= increment) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_INTERVAL_SATURATED_FLAG;
        return UINT32_MAX;
    }
    return value + increment;
}
#endif

#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
static uint32_t saturating_boundary_add(trn01_callback_boundary_metrics_t *metrics,
                                        uint32_t value, uint32_t increment)
{
    if (UINT32_MAX - value <= increment) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_BOUNDARY_SATURATED_FLAG;
        return UINT32_MAX;
    }
    return value + increment;
}
#endif

#if CONFIG_TRN01_CALLBACK_METRICS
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

bool trn01_callback_metrics_generation_matches(uint32_t generation_at_start,
                                               uint32_t generation_now)
{
    return generation_at_start == generation_now;
}
#endif

#if CONFIG_TRN01_CALLBACK_INTERVAL_METRICS
void trn01_callback_interval_metrics_init(trn01_callback_interval_metrics_t *metrics,
                                          uint32_t sample_rate_hz, uint32_t cpu_mhz,
                                          uint32_t nominal_interval_us)
{
    if (metrics == NULL) {
        return;
    }
    memset(metrics, 0, sizeof(*metrics));
    metrics->sample_rate_hz = sample_rate_hz;
    metrics->cpu_mhz = cpu_mhz;
    metrics->nominal_interval_us = nominal_interval_us;
    if (cpu_mhz > UINT16_MAX) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_INTERVAL_SATURATED_FLAG;
    }
    const uint64_t nominal_cycles = (uint64_t)cpu_mhz * nominal_interval_us;
    if (nominal_cycles > UINT32_MAX) {
        metrics->nominal_interval_cycles = UINT32_MAX;
        metrics->core_mask_and_flags |= TRN01_CALLBACK_INTERVAL_SATURATED_FLAG;
    } else {
        metrics->nominal_interval_cycles = (uint32_t)nominal_cycles;
    }
    for (size_t i = 0; i + 1u < TRN01_CALLBACK_INTERVAL_BUCKETS; ++i) {
        const uint64_t upper_cycles =
            (uint64_t)metrics->nominal_interval_cycles * trn01_callback_interval_upper_permille[i] / 1000u;
        metrics->interval_bucket_upper_cycles[i] =
            upper_cycles > UINT32_MAX ? UINT32_MAX : (uint32_t)upper_cycles;
    }
}

void trn01_callback_interval_metrics_reset(trn01_callback_interval_metrics_t *metrics)
{
    if (metrics == NULL) {
        return;
    }
    const uint32_t sample_rate_hz = metrics->sample_rate_hz;
    const uint32_t cpu_mhz = metrics->cpu_mhz;
    const uint32_t nominal_interval_us = metrics->nominal_interval_us;
    trn01_callback_interval_metrics_init(metrics, sample_rate_hz, cpu_mhz,
                                         nominal_interval_us);
}

void trn01_callback_interval_metrics_record_start(trn01_callback_interval_metrics_t *metrics,
                                                  uint32_t start_cycles,
                                                  uint32_t lifecycle_generation,
                                                  uint8_t start_core_id,
                                                  uint32_t reset_generation_at_start,
                                                  uint32_t reset_generation_now)
{
    if (metrics == NULL || !trn01_callback_metrics_generation_matches(
            reset_generation_at_start, reset_generation_now)) {
        // An in-flight callback that began before a counter reset cannot seed the new window.
        return;
    }

    if (start_core_id < 2u) {
        metrics->core_mask_and_flags |= (uint8_t)(1u << start_core_id);
    } else {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_INTERVAL_CROSS_CORE_FLAG;
    }

    const bool had_previous = metrics->has_last_callback;
    const bool same_generation = had_previous &&
        lifecycle_generation == metrics->last_lifecycle_generation;
    const bool same_core = had_previous && start_core_id == metrics->last_core_id &&
        start_core_id < 2u;
    if (had_previous && same_generation && same_core && metrics->nominal_interval_cycles != 0u) {
        // Unsigned subtraction intentionally handles one CCOUNT wrap on a core.
        const uint32_t interval_cycles = start_cycles - metrics->last_callback_start_cycles;
        if (interval_cycles == 0u) {
            // A zero modulo delta can mean a complete 32-bit CCOUNT period elapsed.
            // Exclude it from interval statistics and expose the ambiguity explicitly.
            metrics->core_mask_and_flags |= TRN01_CALLBACK_INTERVAL_AMBIGUOUS_FLAG;
        } else {
            const uint32_t nominal_cycles = metrics->nominal_interval_cycles;
            const uint32_t deviation_cycles = interval_cycles >= nominal_cycles ?
                interval_cycles - nominal_cycles : nominal_cycles - interval_cycles;
            if (metrics->interval_count == 0u || interval_cycles < metrics->min_interarrival_cycles) {
                metrics->min_interarrival_cycles = interval_cycles;
            }
            if (interval_cycles > metrics->max_interarrival_cycles) {
                metrics->max_interarrival_cycles = interval_cycles;
            }
            if (deviation_cycles > metrics->max_absolute_deviation_cycles) {
                metrics->max_absolute_deviation_cycles = deviation_cycles;
            }

            size_t bucket = TRN01_CALLBACK_INTERVAL_BUCKETS - 1u;
            for (size_t i = 0; i + 1u < TRN01_CALLBACK_INTERVAL_BUCKETS; ++i) {
                if (interval_cycles <= metrics->interval_bucket_upper_cycles[i]) {
                    bucket = i;
                    break;
                }
            }
            metrics->interval_histogram[bucket] = saturating_interval_add(
                metrics, metrics->interval_histogram[bucket], 1u);
            metrics->interval_count = saturating_interval_add(metrics, metrics->interval_count, 1u);
        }
    } else if (had_previous && same_generation && !same_core) {
        // CCOUNT is core-local: flag and rebase, never subtract across cores.
        metrics->core_mask_and_flags |= TRN01_CALLBACK_INTERVAL_CROSS_CORE_FLAG;
    }

    metrics->last_callback_start_cycles = start_cycles;
    metrics->last_lifecycle_generation = lifecycle_generation;
    metrics->last_core_id = start_core_id;
    metrics->has_last_callback = true;
}

size_t trn01_callback_interval_metrics_encode(const trn01_callback_interval_metrics_t *metrics,
                                             uint8_t *output, size_t output_capacity)
{
    if (metrics == NULL || output == NULL ||
        output_capacity < TRN01_CALLBACK_INTERVAL_REPORT_BYTES) {
        return 0;
    }

    output[0] = TRN01_CALLBACK_INTERVAL_REPORT_VERSION;
    output[1] = metrics->core_mask_and_flags;
    put_u16_le(output + 2, (uint16_t)(metrics->cpu_mhz > UINT16_MAX ? UINT16_MAX : metrics->cpu_mhz));
    put_u32_le(output + 4, metrics->sample_rate_hz);
    put_u32_le(output + 8, metrics->nominal_interval_cycles);
    put_u32_le(output + 12, metrics->interval_count);
    put_u32_le(output + 16, metrics->min_interarrival_cycles);
    put_u32_le(output + 20, metrics->max_interarrival_cycles);
    put_u32_le(output + 24, metrics->max_absolute_deviation_cycles);
    for (size_t i = 0; i < TRN01_CALLBACK_INTERVAL_BUCKETS; ++i) {
        put_u32_le(output + 28u + i * 4u, metrics->interval_histogram[i]);
    }
    return TRN01_CALLBACK_INTERVAL_REPORT_BYTES;
}
#endif

#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
void trn01_callback_boundary_metrics_init(trn01_callback_boundary_metrics_t *metrics,
                                          uint32_t sample_rate_hz, uint32_t cpu_mhz,
                                          uint32_t nominal_interval_us)
{
    if (metrics == NULL) {
        return;
    }
    memset(metrics, 0, sizeof(*metrics));
    metrics->sample_rate_hz = sample_rate_hz;
    metrics->cpu_mhz = cpu_mhz;
    metrics->nominal_interval_us = nominal_interval_us;
    if (cpu_mhz > UINT16_MAX) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_BOUNDARY_SATURATED_FLAG;
    }
    const uint64_t nominal_cycles = (uint64_t)cpu_mhz * nominal_interval_us;
    if (nominal_cycles > UINT32_MAX) {
        metrics->nominal_interval_cycles = UINT32_MAX;
        metrics->core_mask_and_flags |= TRN01_CALLBACK_BOUNDARY_SATURATED_FLAG;
    } else {
        metrics->nominal_interval_cycles = (uint32_t)nominal_cycles;
    }
}

void trn01_callback_boundary_metrics_reset(trn01_callback_boundary_metrics_t *metrics)
{
    if (metrics == NULL) {
        return;
    }
    const uint32_t sample_rate_hz = metrics->sample_rate_hz;
    const uint32_t cpu_mhz = metrics->cpu_mhz;
    const uint32_t nominal_interval_us = metrics->nominal_interval_us;
    trn01_callback_boundary_metrics_init(metrics, sample_rate_hz, cpu_mhz,
                                         nominal_interval_us);
}

void trn01_callback_boundary_metrics_record(trn01_callback_boundary_metrics_t *metrics,
                                            uint32_t start_cycles, uint32_t end_cycles,
                                            uint8_t start_core_id, uint8_t end_core_id,
                                            uint32_t lifecycle_generation_at_start,
                                            uint32_t lifecycle_generation_now,
                                            uint32_t reset_generation_at_start,
                                            uint32_t reset_generation_now,
                                            bool callback_returned_error)
{
    if (metrics == NULL) {
        return;
    }

    if (start_core_id < 2u) {
        metrics->core_mask_and_flags |= (uint8_t)(1u << start_core_id);
    }
    if (end_core_id < 2u) {
        metrics->core_mask_and_flags |= (uint8_t)(1u << end_core_id);
    }
    const bool cross_core = start_core_id != end_core_id || start_core_id >= 2u || end_core_id >= 2u;
    if (cross_core) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_BOUNDARY_CROSS_CORE_FLAG;
    }
    if (lifecycle_generation_at_start != lifecycle_generation_now ||
        reset_generation_at_start != reset_generation_now) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_BOUNDARY_GENERATION_MISMATCH_FLAG;
        return;
    }
    if (cross_core) {
        return;
    }

    // Unsigned subtraction intentionally handles a single 32-bit CCOUNT wrap.
    const uint32_t elapsed_cycles = end_cycles - start_cycles;
    if (elapsed_cycles == 0u || metrics->nominal_interval_cycles == 0u) {
        metrics->core_mask_and_flags |= TRN01_CALLBACK_BOUNDARY_AMBIGUOUS_FLAG;
        return;
    }

    if (metrics->valid_sample_count == 0u || elapsed_cycles < metrics->min_elapsed_cycles) {
        metrics->min_elapsed_cycles = elapsed_cycles;
    }
    if (elapsed_cycles > metrics->max_elapsed_cycles) {
        metrics->max_elapsed_cycles = elapsed_cycles;
    }
    metrics->valid_sample_count = saturating_boundary_add(
        metrics, metrics->valid_sample_count, 1u);
    if (callback_returned_error) {
        metrics->error_return_count = saturating_boundary_add(
            metrics, metrics->error_return_count, 1u);
    }

    size_t bucket = TRN01_CALLBACK_BOUNDARY_BUCKETS - 1u;
    for (size_t i = 0; i + 1u < TRN01_CALLBACK_BOUNDARY_BUCKETS; ++i) {
        if ((uint64_t)elapsed_cycles * 1000u <=
            (uint64_t)metrics->nominal_interval_cycles *
                trn01_callback_boundary_upper_permille[i]) {
            bucket = i;
            break;
        }
    }
    metrics->elapsed_histogram[bucket] = saturating_boundary_add(
        metrics, metrics->elapsed_histogram[bucket], 1u);
}

size_t trn01_callback_boundary_metrics_encode(const trn01_callback_boundary_metrics_t *metrics,
                                             uint8_t *output, size_t output_capacity)
{
    if (metrics == NULL || output == NULL ||
        output_capacity < TRN01_CALLBACK_BOUNDARY_REPORT_BYTES) {
        return 0;
    }

    output[0] = TRN01_CALLBACK_BOUNDARY_REPORT_VERSION;
    output[1] = metrics->core_mask_and_flags;
    put_u16_le(output + 2, (uint16_t)(metrics->cpu_mhz > UINT16_MAX ? UINT16_MAX : metrics->cpu_mhz));
    put_u32_le(output + 4, metrics->sample_rate_hz);
    put_u32_le(output + 8, metrics->nominal_interval_cycles);
    put_u32_le(output + 12, metrics->valid_sample_count);
    put_u32_le(output + 16, metrics->error_return_count);
    put_u32_le(output + 20, metrics->min_elapsed_cycles);
    put_u32_le(output + 24, metrics->max_elapsed_cycles);
    for (size_t i = 0; i < TRN01_CALLBACK_BOUNDARY_BUCKETS; ++i) {
        put_u32_le(output + 28u + i * 4u, metrics->elapsed_histogram[i]);
    }
    return TRN01_CALLBACK_BOUNDARY_REPORT_BYTES;
}
#endif
