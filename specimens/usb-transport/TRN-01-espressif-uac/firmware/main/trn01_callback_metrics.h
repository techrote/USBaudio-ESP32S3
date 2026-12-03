#pragma once

#include <stddef.h>
#include <stdint.h>

#define TRN01_CALLBACK_METRIC_BUCKETS 8u
#define TRN01_CALLBACK_METRIC_REPORT_ID 3u
#define TRN01_CALLBACK_METRIC_REPORT_VERSION 1u
#define TRN01_CALLBACK_METRIC_REPORT_BYTES 60u
#define TRN01_CALLBACK_METRIC_SERVICE_BUDGET_SATURATED_FLAG 0x20u
#define TRN01_CALLBACK_METRIC_PREUPDATE_OBSERVATION_SATURATED_FLAG 0x40u
#define TRN01_CALLBACK_METRIC_CROSS_CORE_FLAG 0x80u
#define TRN01_CALLBACK_METRIC_COUNTERS_SATURATED_FLAG 0x10u

/* Histogram bins are upper bounds on callback utilization in permille. */
extern const uint16_t trn01_callback_utilization_upper_permille[TRN01_CALLBACK_METRIC_BUCKETS];

typedef struct {
    uint32_t sample_rate_hz;
    uint32_t cpu_mhz;
    uint32_t cycles_per_frame_q16;
    uint32_t callback_count;
    uint32_t processed_frames;
    uint32_t max_elapsed_service_cycles;
    uint32_t deadline_misses;
    uint16_t max_total_utilization_permille;
    uint16_t max_preupdate_observation_cycles;
    uint32_t utilization_histogram[TRN01_CALLBACK_METRIC_BUCKETS];
    uint8_t core_mask_and_flags;
} trn01_callback_metrics_t;

void trn01_callback_metrics_init(trn01_callback_metrics_t *metrics,
                                uint32_t sample_rate_hz, uint32_t cpu_mhz);
void trn01_callback_metrics_reset(trn01_callback_metrics_t *metrics);

/* These functions are called under the transport's existing state lock. */
void trn01_callback_metrics_record_work(trn01_callback_metrics_t *metrics,
                                        uint32_t work_cycles, uint32_t frames,
                                        uint8_t start_core_id, uint8_t end_core_id);
/* observation_cycles is sampled after metrics-lock entry; it does not measure the subsequent updates. */
void trn01_callback_metrics_record_preupdate_observation(trn01_callback_metrics_t *metrics,
                                                        uint32_t elapsed_service_cycles,
                                                        uint32_t frames,
                                                        uint32_t preupdate_observation_cycles);

/* Encode the fixed little-endian, 60-byte feature-report payload. */
size_t trn01_callback_metrics_encode(const trn01_callback_metrics_t *metrics,
                                    uint8_t *output, size_t output_capacity);
