#include <stdint.h>
#include <string.h>

#include "esp_err.h"
#include "esp_log.h"
#if CONFIG_TRN01_CALLBACK_METRICS
#include <stdatomic.h>
#include "esp_cpu.h"
#include "trn01_callback_metrics.h"
#endif
#include "freertos/FreeRTOS.h"
#include "freertos/portmacro.h"
#include "freertos/task.h"
#include "tusb.h"
#include "usb_device_uac.h"
#include "trn01_audio_core.h"
#include "trn01_dsp.h"
#include "trn01_instrument.h"

#define TRN01_SAMPLE_RATE       CONFIG_UAC_SAMPLE_RATE
#define TRN01_RING_CAPACITY_FRAMES 1024u
#define TRN01_HID_STATUS_LEN    48
#if CONFIG_TRN01_CALLBACK_METRICS
#define TRN01_HID_PERF_LEN      TRN01_CALLBACK_METRIC_REPORT_BYTES
#endif
#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
#define TRN01_HID_BOUNDARY_LEN  TRN01_CALLBACK_BOUNDARY_REPORT_BYTES
#endif

enum {
    MODE_GENERATED = 0,
    MODE_IDENTITY = 1,
    MODE_SOFT_CLIP = 2,
    MODE_DELAY = 3,
    MODE_SYNTH = 4,
};

enum {
    ROUTE_IDENTITY = 0,
    ROUTE_SWAP = 1,
    ROUTE_LEFT_TO_BOTH = 2,
    ROUTE_RIGHT_TO_BOTH = 3,
    ROUTE_MONO_SUM = 4,
    ROUTE_COUNT,
};

enum {
    HID_CMD_SET_MODE = 1,
    HID_CMD_SET_ROUTE = 2,
    HID_CMD_SET_GAIN = 3,
    HID_CMD_SET_MUTE = 4,
    HID_CMD_RESET_COUNTERS = 5,
};

typedef struct {
    uint32_t playback_frames;
    uint32_t capture_frames;
    uint32_t generated_frames;
    uint32_t underflow_frames;
    uint32_t dropped_frames;
    uint32_t invalid_bytes;
    uint32_t stale_frames;
    uint16_t ring_min_frames;
    uint16_t ring_max_frames;
    uint8_t mode;
    uint8_t route;
    uint8_t gain_level;
    uint8_t muted;
    uint8_t usb_flags;
    uint8_t version;
    uint16_t command_sequence;
    uint16_t applied_sequence;
    uint16_t status_sequence;
    uint16_t lifecycle_generation;
    uint16_t ring_now_frames;
} __attribute__((packed)) trn01_status_t;

_Static_assert(sizeof(trn01_status_t) == TRN01_HID_STATUS_LEN, "HID status wire size must match report descriptor");
_Static_assert(TRN01_RING_CAPACITY_FRAMES == 1024, "TRN-01 ring capacity is a 1024-frame power of two");
#if CONFIG_TRN01_CALLBACK_METRICS
_Static_assert(TRN01_HID_PERF_LEN + 1u <= CFG_TUD_HID_EP_BUFSIZE,
               "TRN-01 performance feature report must fit the configured HID report buffer");
_Static_assert(CONFIG_UAC_MIC_TASK_CORE == 1,
               "Cycle-counter performance measurements require the microphone callback task pinned to core 1");
#endif
#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
_Static_assert(TRN01_HID_BOUNDARY_LEN + 1u <= CFG_TUD_HID_EP_BUFSIZE,
               "TRN-01 callback-boundary feature report must fit the configured HID report buffer");
_Static_assert(CONFIG_UAC_MIC_TASK_CORE == 1,
               "Callback-boundary cycle measurements require the microphone task pinned to core 1");
#endif

static const char *TAG = "trn01";
static portMUX_TYPE s_state_lock = portMUX_INITIALIZER_UNLOCKED;
static trn01_frame_ring_t s_loopback;
static uint8_t s_loopback_pcm[TRN01_RING_CAPACITY_FRAMES * TRN01_FRAME_BYTES];
static uint32_t s_loopback_epochs[TRN01_RING_CAPACITY_FRAMES];
static trn01_lifecycle_t s_lifecycle;
#if CONFIG_TRN01_CALLBACK_METRICS
static trn01_callback_metrics_t s_callback_metrics;
#endif
#if CONFIG_TRN01_CALLBACK_INTERVAL_METRICS
static trn01_callback_interval_metrics_t s_callback_interval_metrics;
#endif
#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
static trn01_callback_boundary_metrics_t s_callback_boundary_metrics;
#endif
#if CONFIG_TRN01_CALLBACK_METRICS
static _Atomic uint32_t s_callback_metrics_reset_generation;
#endif

static uint32_t s_playback_frames;
static uint32_t s_capture_frames;
static uint32_t s_generated_frames;
static uint32_t s_underflow_frames;
static uint32_t s_dropped_frames;
static uint32_t s_invalid_bytes;
static uint32_t s_stale_frames;
static uint16_t s_ring_min_frames = UINT16_MAX;
static uint16_t s_ring_max_frames;
#if CONFIG_TRN01_RENDER_SYN_R1 || CONFIG_TRN01_RENDER_SYN_R2 || CONFIG_TRN01_RENDER_SYN_R3
static uint8_t s_mode = MODE_SYNTH;
#else
static uint8_t s_mode = MODE_GENERATED;
#endif
static uint8_t s_route = ROUTE_IDENTITY;
static uint8_t s_gain_level = 100;  // 0 dB in the Espressif component's -50..0 dB range
static uint32_t s_gain_q16 = TRN01_GAIN_UNITY_Q16;
static bool s_muted;
static bool s_usb_mounted;
static bool s_usb_suspended;
static uint16_t s_command_sequence;
static uint16_t s_applied_sequence;
static uint16_t s_status_sequence;

static uint32_t s_generator_left = 0x1ACEB00C;
static uint32_t s_generator_right = 0x91E10DA5;
static uint32_t s_generator_epoch = UINT32_MAX;
static trn01_synth_state_t s_synth;
static uint32_t s_synth_epoch = UINT32_MAX;
static uint32_t s_delay_epoch = UINT32_MAX;

static void reset_selected_synth(void)
{
#if CONFIG_TRN01_RENDER_SYN_R1
    trn01_r1_reset();
#elif CONFIG_TRN01_RENDER_SYN_R2
    trn01_r2_reset();
#elif CONFIG_TRN01_RENDER_SYN_R3
    trn01_r3_reset();
#else
    trn01_synth_reset(&s_synth);
#endif
}

static esp_err_t render_selected_synth(uint8_t *buffer, size_t bytes)
{
#if CONFIG_TRN01_RENDER_SYN_R1
    size_t rendered = 0;
    const esp_err_t result = trn01_r1_render(buffer, bytes, &rendered, NULL);
#elif CONFIG_TRN01_RENDER_SYN_R2
    size_t rendered = 0;
    const esp_err_t result = trn01_r2_render(buffer, bytes, &rendered, NULL);
#elif CONFIG_TRN01_RENDER_SYN_R3
    size_t rendered = 0;
    const esp_err_t result = trn01_r3_render(buffer, bytes, &rendered, NULL);
#else
    trn01_synth_render(&s_synth, buffer, (uint32_t)(bytes / TRN01_FRAME_BYTES));
    return ESP_OK;
#endif
#if CONFIG_TRN01_RENDER_SYN_R1 || CONFIG_TRN01_RENDER_SYN_R2 || CONFIG_TRN01_RENDER_SYN_R3
    if (result != ESP_OK) {
        return result;
    }
    return rendered == bytes ? ESP_OK : ESP_ERR_INVALID_SIZE;
#endif
}

static uint16_t next_command_sequence(uint16_t sequence)
{
    sequence++;
    return sequence == 0 ? 1 : sequence;
}

static void update_ring_watermarks(void)
{
    const uint32_t used = trn01_frame_ring_used(&s_loopback);
    const uint16_t frames = used > UINT16_MAX ? UINT16_MAX : (uint16_t)used;
    portENTER_CRITICAL(&s_state_lock);
    if (frames < s_ring_min_frames) {
        s_ring_min_frames = frames;
    }
    if (frames > s_ring_max_frames) {
        s_ring_max_frames = frames;
    }
    portEXIT_CRITICAL(&s_state_lock);
}

static int16_t next_generated_sample(uint32_t *state)
{
    uint32_t x = *state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    *state = x;
    return (int16_t)((int16_t)(x >> 16) / 8);  // deterministic, approximately -18 dBFS
}

#if CONFIG_TRN01_CALLBACK_METRICS
static void record_callback_metrics(uint32_t callback_start_cycles, uint8_t callback_start_core,
                                    uint32_t lifecycle_generation,
                                    uint32_t metrics_reset_generation_at_start,
                                    uint32_t frames)
{
    const uint32_t work_end_cycles = esp_cpu_get_cycle_count();
    const uint32_t work_cycles = work_end_cycles - callback_start_cycles;
    const uint8_t end_core = (uint8_t)xPortGetCoreID();

    portENTER_CRITICAL(&s_state_lock);
    const uint32_t reset_generation_now = atomic_load_explicit(
        &s_callback_metrics_reset_generation, memory_order_relaxed);
    if (trn01_callback_metrics_generation_matches(metrics_reset_generation_at_start,
                                                   reset_generation_now)) {
        trn01_callback_metrics_record_work(&s_callback_metrics, work_cycles, frames,
                                           callback_start_core, end_core);
        if (callback_start_core == end_core && callback_start_core < 2u) {
            const uint32_t preupdate_observation_cycles = esp_cpu_get_cycle_count() - work_end_cycles;
            trn01_callback_metrics_record_preupdate_observation(
                &s_callback_metrics, work_cycles, frames, preupdate_observation_cycles);
        }
#if CONFIG_TRN01_CALLBACK_INTERVAL_METRICS
        // Keep report 3's pre-update observation boundary unchanged; report 4 is collected afterward.
        trn01_callback_interval_metrics_record_start(&s_callback_interval_metrics,
                                                      callback_start_cycles,
                                                      lifecycle_generation,
                                                      callback_start_core,
                                                      metrics_reset_generation_at_start,
                                                      reset_generation_now);
#endif
    }
    portEXIT_CRITICAL(&s_state_lock);
}
#endif

#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
uint64_t trn01_callback_boundary_begin(void)
{
    uint32_t lifecycle_generation;
    uint32_t reset_generation;
    portENTER_CRITICAL(&s_state_lock);
    lifecycle_generation = s_lifecycle.generation;
    reset_generation = atomic_load_explicit(&s_callback_metrics_reset_generation, memory_order_relaxed);
    portEXIT_CRITICAL(&s_state_lock);
    return ((uint64_t)reset_generation << 32) | lifecycle_generation;
}

void trn01_callback_boundary_record(uint64_t token, uint32_t start_cycles,
                                    uint32_t end_cycles, uint8_t start_core_id,
                                    uint8_t end_core_id, int callback_result)
{
    const uint32_t lifecycle_generation_at_start = (uint32_t)token;
    const uint32_t reset_generation_at_start = (uint32_t)(token >> 32);
    portENTER_CRITICAL(&s_state_lock);
    const uint32_t lifecycle_generation_now = s_lifecycle.generation;
    const uint32_t reset_generation_now = atomic_load_explicit(
        &s_callback_metrics_reset_generation, memory_order_relaxed);
    trn01_callback_boundary_metrics_record(&s_callback_boundary_metrics,
        start_cycles, end_cycles, start_core_id, end_core_id,
        lifecycle_generation_at_start, lifecycle_generation_now,
        reset_generation_at_start, reset_generation_now,
        callback_result != ESP_OK);
    portEXIT_CRITICAL(&s_state_lock);
}
#endif

static esp_err_t playback_sink_cb(uint8_t *buf, size_t len, void *cb_ctx)
{
    (void)cb_ctx;
    size_t remainder = 0;
    const size_t aligned_len = trn01_aligned_bytes(len, &remainder);
    const uint32_t frames = (uint32_t)(aligned_len / TRN01_FRAME_BYTES);
    uint8_t mode;
    uint32_t epoch;
    portENTER_CRITICAL(&s_state_lock);
    s_playback_frames += frames;  // Component callback delivery, not confirmed host packet count.
    s_invalid_bytes += (uint32_t)remainder;
    mode = s_mode;
    epoch = s_lifecycle.generation;
    portEXIT_CRITICAL(&s_state_lock);

    if (mode != MODE_GENERATED && mode != MODE_SYNTH && frames > 0) {
        const uint32_t written = trn01_frame_ring_write(&s_loopback, buf, frames, epoch);
        portENTER_CRITICAL(&s_state_lock);
        s_dropped_frames += frames - written;
        portEXIT_CRITICAL(&s_state_lock);
        update_ring_watermarks();
    }
    return ESP_OK;
}

static esp_err_t capture_source_cb(uint8_t *buf, size_t len, size_t *bytes_read, void *cb_ctx)
{
    (void)cb_ctx;
#if CONFIG_TRN01_CALLBACK_METRICS
    const uint32_t metrics_reset_generation_at_start = atomic_load_explicit(
        &s_callback_metrics_reset_generation, memory_order_acquire);
    const uint8_t callback_start_core = (uint8_t)xPortGetCoreID();
    const uint32_t callback_start_cycles = esp_cpu_get_cycle_count();
#endif
    size_t remainder = 0;
    const size_t aligned_len = trn01_aligned_bytes(len, &remainder);
    const uint32_t frames = (uint32_t)(aligned_len / TRN01_FRAME_BYTES);

    uint8_t mode;
    uint8_t route;
    uint32_t gain_q16;
    uint32_t epoch;
    bool muted;
    portENTER_CRITICAL(&s_state_lock);
    mode = s_mode;
    route = s_route;
    gain_q16 = s_gain_q16;
    muted = s_muted;
    epoch = s_lifecycle.generation;
    s_capture_frames += (uint32_t)frames;
    if (mode == MODE_GENERATED || mode == MODE_SYNTH) {
        s_generated_frames += (uint32_t)frames;
    }
    s_invalid_bytes += (uint32_t)remainder;
    portEXIT_CRITICAL(&s_state_lock);

    memset(buf, 0, len);
    if (mode == MODE_GENERATED) {
        if (s_generator_epoch != epoch) {
            s_generator_left = 0x1ACEB00C;
            s_generator_right = 0x91E10DA5;
            s_generator_epoch = epoch;
        }
        for (uint32_t i = 0; i < frames; ++i) {
            const int16_t left = next_generated_sample(&s_generator_left);
            const int16_t right = next_generated_sample(&s_generator_right);
            memcpy(&buf[i * TRN01_FRAME_BYTES], &left, sizeof(left));
            memcpy(&buf[i * TRN01_FRAME_BYTES + sizeof(left)], &right, sizeof(right));
        }
    } else if (mode == MODE_SYNTH) {
        if (s_synth_epoch != epoch) {
            reset_selected_synth();
            s_synth_epoch = epoch;
        }
        const esp_err_t render_result = render_selected_synth(buf, aligned_len);
        if (render_result != ESP_OK) {
            memset(buf, 0, len);
            *bytes_read = len;
#if CONFIG_TRN01_CALLBACK_METRICS
            record_callback_metrics(callback_start_cycles, callback_start_core, epoch,
                                    metrics_reset_generation_at_start, frames);
#endif
            return render_result;
        }
    } else {
        uint32_t stale = 0;
        const uint32_t received = trn01_frame_ring_read(&s_loopback, buf, frames,
                                                        epoch, &stale);
        if (received < frames || stale > 0) {
            portENTER_CRITICAL(&s_state_lock);
            s_underflow_frames += frames - received;
            s_stale_frames += stale;
            portEXIT_CRITICAL(&s_state_lock);
        }
        update_ring_watermarks();
    }

    if (mode == MODE_SOFT_CLIP) {
        trn01_soft_clip_stereo(buf, frames);
    } else if (mode == MODE_DELAY) {
        if (s_delay_epoch != epoch) {
            trn01_delay_reset();
            s_delay_epoch = epoch;
        }
        trn01_delay_stereo(buf, frames);
    }

    trn01_process_stereo(buf, frames, (trn01_route_t)route, gain_q16, muted);

    // A concurrent stream stop, suspend, disconnect, or mode switch invalidates this block.
    portENTER_CRITICAL(&s_state_lock);
    const bool stale_block = epoch != s_lifecycle.generation;
    portEXIT_CRITICAL(&s_state_lock);
    if (stale_block) {
        memset(buf, 0, len);
        portENTER_CRITICAL(&s_state_lock);
        s_stale_frames += frames;
        portEXIT_CRITICAL(&s_state_lock);
    }
    *bytes_read = len;
#if CONFIG_TRN01_CALLBACK_METRICS
    record_callback_metrics(callback_start_cycles, callback_start_core, epoch,
                            metrics_reset_generation_at_start, frames);
#endif
    return ESP_OK;
}

static void set_uac_mute(uint32_t mute, void *cb_ctx)
{
    (void)cb_ctx;
    portENTER_CRITICAL(&s_state_lock);
    s_muted = (mute != 0);
    portEXIT_CRITICAL(&s_state_lock);
}

static void set_uac_volume(uint32_t volume, void *cb_ctx)
{
    (void)cb_ctx;
    if (volume > 100) {
        volume = 100;
    }
    const uint32_t gain_q16 = trn01_gain_level_to_q16((uint8_t)volume);
    portENTER_CRITICAL(&s_state_lock);
    s_gain_level = (uint8_t)volume;
    s_gain_q16 = gain_q16;
    portEXIT_CRITICAL(&s_state_lock);
}

static void reset_counters(void)
{
    const uint32_t used = trn01_frame_ring_used(&s_loopback);
    const uint16_t now = used > UINT16_MAX ? UINT16_MAX : (uint16_t)used;
    portENTER_CRITICAL(&s_state_lock);
    s_playback_frames = 0;
    s_capture_frames = 0;
    s_generated_frames = 0;
    s_underflow_frames = 0;
    s_dropped_frames = 0;
    s_invalid_bytes = 0;
    s_stale_frames = 0;
    s_ring_min_frames = now;
    s_ring_max_frames = now;
#if CONFIG_TRN01_CALLBACK_METRICS
    (void)atomic_fetch_add_explicit(&s_callback_metrics_reset_generation, 1u, memory_order_release);
    trn01_callback_metrics_reset(&s_callback_metrics);
#if CONFIG_TRN01_CALLBACK_INTERVAL_METRICS
    trn01_callback_interval_metrics_reset(&s_callback_interval_metrics);
#endif
#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
    trn01_callback_boundary_metrics_reset(&s_callback_boundary_metrics);
#endif
#endif
    portEXIT_CRITICAL(&s_state_lock);
}

static void apply_hid_command(uint8_t command, uint8_t value, uint16_t sequence)
{
    if (sequence == 0) {
        return;
    }
    const uint32_t gain_q16 = (command == HID_CMD_SET_GAIN && value <= 100) ?
                              trn01_gain_level_to_q16(value) : 0;
    bool valid = false;
    bool counters_reset = false;
    portENTER_CRITICAL(&s_state_lock);
    if (sequence != next_command_sequence(s_command_sequence)) {
        portEXIT_CRITICAL(&s_state_lock);
        return;
    }
    switch (command) {
    case HID_CMD_SET_MODE:
        if (value <= MODE_SYNTH) {
            if (s_mode != value) {
                trn01_lifecycle_discontinuity(&s_lifecycle);
            }
            s_mode = value;
            valid = true;
        }
        break;
    case HID_CMD_SET_ROUTE:
        if (value < ROUTE_COUNT) {
            s_route = value;
            valid = true;
        }
        break;
    case HID_CMD_SET_GAIN:
        if (value <= 100) {
            s_gain_level = value;
            s_gain_q16 = gain_q16;
            valid = true;
        }
        break;
    case HID_CMD_SET_MUTE:
        if (value <= 1) {
            s_muted = (value != 0);
            valid = true;
        }
        break;
    case HID_CMD_RESET_COUNTERS:
        valid = true;
        counters_reset = true;
        break;
    default:
        break;
    }
    portEXIT_CRITICAL(&s_state_lock);

    if (!valid) {
        return;
    }
    if (counters_reset) {
        reset_counters();
    }
    portENTER_CRITICAL(&s_state_lock);
    s_command_sequence = sequence;
    s_applied_sequence = sequence;
    portEXIT_CRITICAL(&s_state_lock);
}

static void make_status_report(uint8_t report[TRN01_HID_STATUS_LEN])
{
    trn01_status_t status = {
        .version = 2,
        .ring_min_frames = UINT16_MAX,
    };
    portENTER_CRITICAL(&s_state_lock);
    status.playback_frames = s_playback_frames;
    status.capture_frames = s_capture_frames;
    status.generated_frames = s_generated_frames;
    status.underflow_frames = s_underflow_frames;
    status.dropped_frames = s_dropped_frames;
    status.invalid_bytes = s_invalid_bytes;
    status.stale_frames = s_stale_frames;
    status.ring_min_frames = s_ring_min_frames;
    status.ring_max_frames = s_ring_max_frames;
    status.mode = s_mode;
    status.route = s_route;
    status.gain_level = s_gain_level;
    status.muted = s_muted ? 1 : 0;
    status.command_sequence = s_command_sequence;
    status.applied_sequence = s_applied_sequence;
    status.status_sequence = (uint16_t)(s_status_sequence + 1u);
    s_status_sequence = status.status_sequence;
    status.lifecycle_generation = (uint16_t)s_lifecycle.generation;
    const bool usb_mounted = s_lifecycle.mounted;
    const bool usb_suspended = s_lifecycle.suspended;
    const bool playback_active = s_lifecycle.playback_active;
    const bool capture_active = s_lifecycle.capture_active;
    portEXIT_CRITICAL(&s_state_lock);

    status.usb_flags = (usb_mounted ? 1 : 0) | (usb_suspended ? 2 : 0) |
                       (playback_active ? 4 : 0) | (capture_active ? 8 : 0);

    const uint32_t used = trn01_frame_ring_used(&s_loopback);
    status.ring_now_frames = used > UINT16_MAX ? UINT16_MAX : (uint16_t)used;
    if (status.ring_min_frames == UINT16_MAX) {
        status.ring_min_frames = status.ring_now_frames;
    }
    memset(report, 0, TRN01_HID_STATUS_LEN);
    memcpy(report, &status, sizeof(status));
}

uint16_t tud_hid_get_report_cb(uint8_t instance, uint8_t report_id, hid_report_type_t report_type,
                               uint8_t *buffer, uint16_t reqlen)
{
    (void)instance;
#if CONFIG_TRN01_CALLBACK_METRICS
    if (report_id == TRN01_CALLBACK_METRIC_REPORT_ID &&
        report_type == HID_REPORT_TYPE_FEATURE && buffer != NULL && reqlen > 0) {
        trn01_callback_metrics_t snapshot;
        uint8_t report[TRN01_HID_PERF_LEN];
        portENTER_CRITICAL(&s_state_lock);
        snapshot = s_callback_metrics;
        portEXIT_CRITICAL(&s_state_lock);
        const size_t encoded = trn01_callback_metrics_encode(&snapshot, report, sizeof(report));
        if (encoded == 0) {
            return 0;
        }
        const uint16_t length = reqlen < encoded ? reqlen : (uint16_t)encoded;
        memcpy(buffer, report, length);
        return length;
    }
#if CONFIG_TRN01_CALLBACK_INTERVAL_METRICS
    if (report_id == TRN01_CALLBACK_INTERVAL_REPORT_ID &&
        report_type == HID_REPORT_TYPE_FEATURE && buffer != NULL && reqlen > 0) {
        trn01_callback_interval_metrics_t snapshot;
        uint8_t report[TRN01_CALLBACK_INTERVAL_REPORT_BYTES];
        portENTER_CRITICAL(&s_state_lock);
        snapshot = s_callback_interval_metrics;
        portEXIT_CRITICAL(&s_state_lock);
        const size_t encoded = trn01_callback_interval_metrics_encode(&snapshot, report, sizeof(report));
        if (encoded == 0) {
            return 0;
        }
        const uint16_t length = reqlen < encoded ? reqlen : (uint16_t)encoded;
        memcpy(buffer, report, length);
        return length;
    }
#endif
#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
    if (report_id == TRN01_CALLBACK_BOUNDARY_REPORT_ID &&
        report_type == HID_REPORT_TYPE_FEATURE && buffer != NULL && reqlen > 0) {
        trn01_callback_boundary_metrics_t snapshot;
        uint8_t report[TRN01_HID_BOUNDARY_LEN];
        portENTER_CRITICAL(&s_state_lock);
        snapshot = s_callback_boundary_metrics;
        portEXIT_CRITICAL(&s_state_lock);
        const size_t encoded = trn01_callback_boundary_metrics_encode(&snapshot, report, sizeof(report));
        if (encoded == 0) {
            return 0;
        }
        const uint16_t length = reqlen < encoded ? reqlen : (uint16_t)encoded;
        memcpy(buffer, report, length);
        return length;
    }
#endif
#endif
    if (report_id != 2 || report_type != HID_REPORT_TYPE_INPUT || reqlen == 0) {
        return 0;
    }
    uint8_t report[TRN01_HID_STATUS_LEN];
    make_status_report(report);
    const uint16_t length = reqlen < sizeof(report) ? reqlen : sizeof(report);
    memcpy(buffer, report, length);
    return length;
}

void tud_hid_set_report_cb(uint8_t instance, uint8_t report_id, hid_report_type_t report_type,
                           uint8_t const *buffer, uint16_t bufsize)
{
    (void)instance;
    if (report_id == 1 && report_type == HID_REPORT_TYPE_OUTPUT && buffer != NULL && bufsize >= 4) {
        const uint16_t sequence = (uint16_t)buffer[2] | ((uint16_t)buffer[3] << 8);
        apply_hid_command(buffer[0], buffer[1], sequence);
    }
}

static void hid_status_task(void *arg)
{
    (void)arg;
    uint8_t report[TRN01_HID_STATUS_LEN];
    while (1) {
        bool send_report;
        portENTER_CRITICAL(&s_state_lock);
        send_report = s_usb_mounted && !s_usb_suspended;
        portEXIT_CRITICAL(&s_state_lock);
        if (send_report && tud_hid_ready()) {
            make_status_report(report);
            (void)tud_hid_report(2, report, sizeof(report));
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

void tud_mount_cb(void)
{
    portENTER_CRITICAL(&s_state_lock);
    s_usb_mounted = true;
    s_usb_suspended = false;
    trn01_lifecycle_mount(&s_lifecycle);
    portEXIT_CRITICAL(&s_state_lock);
    uac_device_set_bus_state(true, false);
}

void tud_umount_cb(void)
{
    uac_device_set_bus_state(false, false);
    portENTER_CRITICAL(&s_state_lock);
    s_usb_mounted = false;
    s_usb_suspended = false;
    trn01_lifecycle_unmount(&s_lifecycle);
    portEXIT_CRITICAL(&s_state_lock);
}

void tud_suspend_cb(bool remote_wakeup_en)
{
    (void)remote_wakeup_en;
    uac_device_set_bus_state(true, true);
    portENTER_CRITICAL(&s_state_lock);
    s_usb_suspended = true;
    trn01_lifecycle_suspend(&s_lifecycle);
    portEXIT_CRITICAL(&s_state_lock);
}

void tud_resume_cb(void)
{
    portENTER_CRITICAL(&s_state_lock);
    s_usb_suspended = false;
    trn01_lifecycle_resume(&s_lifecycle);
    portEXIT_CRITICAL(&s_state_lock);
    uac_device_set_bus_state(true, false);
}

static void stream_state_cb(uac_stream_direction_t direction, bool active,
                            uint8_t alternate_setting, void *cb_ctx)
{
    (void)cb_ctx;
    portENTER_CRITICAL(&s_state_lock);
    if (direction == UAC_STREAM_PLAYBACK) {
        trn01_lifecycle_set_stream(&s_lifecycle, TRN01_STREAM_PLAYBACK,
                                   active && alternate_setting != 0);
    } else if (direction == UAC_STREAM_CAPTURE) {
        trn01_lifecycle_set_stream(&s_lifecycle, TRN01_STREAM_CAPTURE,
                                   active && alternate_setting != 0);
    }
    portEXIT_CRITICAL(&s_state_lock);
    ESP_LOGI(TAG, "%s alternate setting %u %s", direction == UAC_STREAM_PLAYBACK ? "playback" : "capture",
             (unsigned)alternate_setting, active ? "active" : "inactive");
}

void app_main(void)
{
    trn01_lifecycle_init(&s_lifecycle);
#if CONFIG_TRN01_CALLBACK_METRICS
    trn01_callback_metrics_init(&s_callback_metrics, TRN01_SAMPLE_RATE,
                                CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ);
#endif
#if CONFIG_TRN01_CALLBACK_INTERVAL_METRICS
    trn01_callback_interval_metrics_init(&s_callback_interval_metrics, TRN01_SAMPLE_RATE,
                                         CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ,
                                         CONFIG_UAC_MIC_INTERVAL_MS * 1000u);
#endif
#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
    trn01_callback_boundary_metrics_init(&s_callback_boundary_metrics, TRN01_SAMPLE_RATE,
                                         CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ,
                                         CONFIG_UAC_MIC_INTERVAL_MS * 1000u);
#endif
    ESP_ERROR_CHECK(trn01_frame_ring_init(&s_loopback, s_loopback_pcm,
                                          s_loopback_epochs, TRN01_RING_CAPACITY_FRAMES) ?
                    ESP_OK : ESP_ERR_NO_MEM);

    uac_device_config_t config = {
        .output_cb = playback_sink_cb,
        .input_cb = capture_source_cb,
        .set_mute_cb = set_uac_mute,
        .set_volume_cb = set_uac_volume,
        .stream_state_cb = stream_state_cb,
        .cb_ctx = NULL,
        .spk_itf_num = 1,
        .mic_itf_num = 2,
    };
    ESP_ERROR_CHECK(uac_device_init(&config));
    BaseType_t task_ok = xTaskCreate(hid_status_task, "trn01_hid", 3072, NULL, 4, NULL);
    ESP_ERROR_CHECK(task_ok == pdPASS ? ESP_OK : ESP_FAIL);

    ESP_LOGI(TAG, "UAC 2.0 full-speed stereo PCM16 %u Hz; OUT sink, IN generator/identity; frame ring %u frames; HID controls v2 active%s",
             (unsigned)TRN01_SAMPLE_RATE, (unsigned)TRN01_RING_CAPACITY_FRAMES,
#if CONFIG_TRN01_CALLBACK_METRICS
#if CONFIG_TRN01_CALLBACK_INTERVAL_METRICS
             "; callback Feature reports 3 and 4 enabled"
#else
             "; callback Feature report 3 enabled"
#endif
#else
             ""
#endif
    );
}
