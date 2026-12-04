#pragma once

#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>

#define TRN01_CALLBACK_METRIC_BUCKETS 8u
#define TRN01_CALLBACK_METRIC_REPORT_ID 3u
#define TRN01_CALLBACK_METRIC_REPORT_VERSION 1u
#define TRN01_CALLBACK_METRIC_REPORT_BYTES 60u
#define TRN01_CALLBACK_METRIC_SERVICE_BUDGET_SATURATED_FLAG 0x20u
#define TRN01_CALLBACK_METRIC_PREUPDATE_OBSERVATION_SATURATED_FLAG 0x40u
#define TRN01_CALLBACK_METRIC_CROSS_CORE_FLAG 0x80u
#define TRN01_CALLBACK_METRIC_COUNTERS_SATURATED_FLAG 0x10u

#define TRN01_CALLBACK_INTERVAL_BUCKETS 8u
#define TRN01_CALLBACK_INTERVAL_REPORT_ID 4u
#define TRN01_CALLBACK_INTERVAL_REPORT_VERSION 2u
#define TRN01_CALLBACK_INTERVAL_REPORT_BYTES 60u
#define TRN01_CALLBACK_INTERVAL_SATURATED_FLAG 0x10u
#define TRN01_CALLBACK_INTERVAL_AMBIGUOUS_FLAG 0x20u
#define TRN01_CALLBACK_INTERVAL_CROSS_CORE_FLAG 0x80u

#define TRN01_CALLBACK_BOUNDARY_BUCKETS 8u
#define TRN01_CALLBACK_BOUNDARY_REPORT_ID 5u
#define TRN01_CALLBACK_BOUNDARY_REPORT_VERSION 1u
#define TRN01_CALLBACK_BOUNDARY_REPORT_BYTES 60u
#define TRN01_CALLBACK_BOUNDARY_SATURATED_FLAG 0x10u
#define TRN01_CALLBACK_BOUNDARY_AMBIGUOUS_FLAG 0x20u
#define TRN01_CALLBACK_BOUNDARY_GENERATION_MISMATCH_FLAG 0x40u
#define TRN01_CALLBACK_BOUNDARY_CROSS_CORE_FLAG 0x80u

/* Histogram bins are upper bounds on callback utilization in permille. */
extern const uint16_t trn01_callback_utilization_upper_permille[TRN01_CALLBACK_METRIC_BUCKETS];
/* Bins are upper bounds on callback start-to-start interval / nominal interval in permille. */
extern const uint16_t trn01_callback_interval_upper_permille[TRN01_CALLBACK_INTERVAL_BUCKETS];
/* Caller-boundary elapsed-time bins use upper bounds as permille of the nominal interval. */
extern const uint16_t trn01_callback_boundary_upper_permille[TRN01_CALLBACK_BOUNDARY_BUCKETS];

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

typedef struct {
    uint32_t sample_rate_hz;
    uint32_t cpu_mhz;
    uint32_t nominal_interval_us;
    uint32_t nominal_interval_cycles;
    uint32_t interval_bucket_upper_cycles[TRN01_CALLBACK_INTERVAL_BUCKETS - 1u];
    uint32_t interval_count;
    uint32_t min_interarrival_cycles;
    uint32_t max_interarrival_cycles;
    uint32_t max_absolute_deviation_cycles;
    uint32_t interval_histogram[TRN01_CALLBACK_INTERVAL_BUCKETS];
    uint32_t last_callback_start_cycles;
    uint32_t last_lifecycle_generation;
    uint8_t last_core_id;
    uint8_t core_mask_and_flags;
    bool has_last_callback;
} trn01_callback_interval_metrics_t;

typedef struct {
    uint32_t sample_rate_hz;
    uint32_t cpu_mhz;
    uint32_t nominal_interval_us;
    uint32_t nominal_interval_cycles;
    uint32_t valid_sample_count;
    uint32_t error_return_count;
    uint32_t min_elapsed_cycles;
    uint32_t max_elapsed_cycles;
    uint32_t elapsed_histogram[TRN01_CALLBACK_BOUNDARY_BUCKETS];
    uint8_t core_mask_and_flags;
} trn01_callback_boundary_metrics_t;

void trn01_callback_metrics_init(trn01_callback_metrics_t *metrics,
                                uint32_t sample_rate_hz, uint32_t cpu_mhz);
void trn01_callback_metrics_reset(trn01_callback_metrics_t *metrics);

void trn01_callback_interval_metrics_init(trn01_callback_interval_metrics_t *metrics,
                                          uint32_t sample_rate_hz, uint32_t cpu_mhz,
                                          uint32_t nominal_interval_us);
void trn01_callback_interval_metrics_reset(trn01_callback_interval_metrics_t *metrics);
bool trn01_callback_metrics_generation_matches(uint32_t generation_at_start,
                                               uint32_t generation_now);

void trn01_callback_boundary_metrics_init(trn01_callback_boundary_metrics_t *metrics,
                                          uint32_t sample_rate_hz, uint32_t cpu_mhz,
                                          uint32_t nominal_interval_us);
void trn01_callback_boundary_metrics_reset(trn01_callback_boundary_metrics_t *metrics);
/* Caller-boundary samples include preemption. Lifecycle/reset mismatches and cross-core deltas are excluded. */
void trn01_callback_boundary_metrics_record(trn01_callback_boundary_metrics_t *metrics,
                                            uint32_t start_cycles, uint32_t end_cycles,
                                            uint8_t start_core_id, uint8_t end_core_id,
                                            uint32_t lifecycle_generation_at_start,
                                            uint32_t lifecycle_generation_now,
                                            uint32_t reset_generation_at_start,
                                            uint32_t reset_generation_now,
                                            bool callback_returned_error);
size_t trn01_callback_boundary_metrics_encode(const trn01_callback_boundary_metrics_t *metrics,
                                             uint8_t *output, size_t output_capacity);
/* Called under the transport state lock. CCOUNT intervals are accepted only across the same core and lifecycle generation. */
void trn01_callback_interval_metrics_record_start(trn01_callback_interval_metrics_t *metrics,
                                                  uint32_t start_cycles,
                                                  uint32_t lifecycle_generation,
                                                  uint8_t start_core_id,
                                                  uint32_t reset_generation_at_start,
                                                  uint32_t reset_generation_now);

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

/* Encode the fixed little-endian, 60-byte callback interval Feature report payload. */
size_t trn01_callback_interval_metrics_encode(const trn01_callback_interval_metrics_t *metrics,
                                             uint8_t *output, size_t output_capacity);
