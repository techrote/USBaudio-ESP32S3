#include <algorithm>
#include <cstdint>
#include <cstring>

#include "sdkconfig.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "tusb.h"
#include "usb_device_uac.h"
#include "sequence.hpp"
#include "hid_status.hpp"
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
#include "hid_queue_diagnostics.hpp"
#endif

static_assert(CONFIG_UAC_SAMPLE_RATE == utl01::kSampleRate, "UTL-01 is fixed at 48 kHz");
static_assert(CONFIG_UAC_BIT_RESOLUTION == 16, "UTL-01 is fixed at PCM16");
static_assert(CONFIG_UAC_SPEAKER_CHANNEL_NUM == 2 && CONFIG_UAC_MIC_CHANNEL_NUM == 2,
              "UTL-01 is fixed at stereo duplex");
static_assert(utl01::kHidStatusPayloadBytes == 63, "UTL-01 HID status descriptor size must match");
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
static_assert(utl01::kHidQueueDiagnosticsPayloadBytes == 63,
              "UTL-01 queue diagnostics Feature descriptor size must match");
#endif

extern "C" esp_err_t utl01_identity_init(void);
extern "C" const uint32_t utl01_usb_budget[8];

static constexpr const char *TAG = "utl01";
static portMUX_TYPE capture_lock = portMUX_INITIALIZER_UNLOCKED;
static portMUX_TYPE playback_lock = portMUX_INITIALIZER_UNLOCKED;
static utl01::Tracker playback_tracker;
struct TrackerSnapshot {
    uint32_t generation;
    bool valid;
    uint32_t last_callback_uptime_ms;
    uint64_t frames;
    uint64_t indexed_frames;
    uint64_t startup_silence_frames;
    uint64_t startup_prefill_exceeded_frames;
    uint64_t invalid_codeword_frames;
    uint64_t sequence_mismatch_frames;
    uint64_t missing_frames;
    uint64_t duplicated_frames;
    uint64_t reordered_frames;
    uint64_t wraps;
    uint64_t forward_gap_frames;
    uint64_t late_arrival_frames;
    uint64_t invalid_bytes;
    uint64_t callback_budget_overruns;
    uint32_t max_callback_us;
    uint32_t first_sequence;
    uint32_t last_sequence;
};
static TrackerSnapshot playback_snapshot{};
static uint16_t hid_report_sequence = 0;
static bool playback_reset_pending = false;
static bool playback_active = false;
static uint32_t playback_stream_generation = 0;
static uint32_t capture_next_sequence = 0;
static bool capture_reset_pending = false;
static bool capture_active = false;
static uint32_t capture_stream_generation = 0;
static uint32_t capture_callback_generation = 0;
static uint64_t capture_frames = 0;
static uint64_t capture_invalid_bytes = 0;
static uint64_t capture_callback_budget_overruns = 0;
static uint32_t capture_max_callback_us = 0;
static uint64_t playback_invalid_bytes = 0;
static uint64_t playback_callback_budget_overruns = 0;
static uint32_t playback_max_callback_us = 0;
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
struct PlaybackQueueCallbackDiagnostics {
    uint32_t callback_count;
    uint32_t callback_bytes;
    uint32_t first_discontinuity_callback;
    uint32_t first_discontinuity_expected;
    uint32_t first_discontinuity_received;
    uint16_t first_discontinuity_frame_offset;
    uint8_t last_callback_byte_length;
    bool first_discontinuity_valid;
};
static PlaybackQueueCallbackDiagnostics playback_queue_callback_diagnostics{};
#endif

static int16_t read_i16_le(const uint8_t *p) {
    return int16_t(uint16_t(p[0]) | (uint16_t(p[1]) << 8));
}

static void write_i16_le(uint8_t *p, int16_t value) {
    const uint16_t bits = uint16_t(value);
    p[0] = uint8_t(bits);
    p[1] = uint8_t(bits >> 8);
}

static esp_err_t playback_cb(uint8_t *buffer, size_t length, void *) {
    const int64_t start_us = esp_timer_get_time();
    uint32_t generation;
    bool active;
    bool reset_tracker;
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
    uint32_t callback_index;
    bool first_discontinuity_already_recorded;
    bool first_discontinuity_found = false;
    uint32_t first_discontinuity_expected = 0;
    uint32_t first_discontinuity_received = 0;
    uint16_t first_discontinuity_frame_offset = 0;
#endif
    portENTER_CRITICAL(&playback_lock);
    generation = playback_stream_generation;
    active = playback_active;
    reset_tracker = playback_reset_pending;
    if (reset_tracker) {
        playback_reset_pending = false;
        playback_invalid_bytes = 0;
        playback_callback_budget_overruns = 0;
        playback_max_callback_us = 0;
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
        playback_queue_callback_diagnostics = PlaybackQueueCallbackDiagnostics{};
#endif
    }
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
    callback_index = playback_queue_callback_diagnostics.callback_count == UINT32_MAX
                         ? UINT32_MAX
                         : playback_queue_callback_diagnostics.callback_count + 1u;
    first_discontinuity_already_recorded =
        playback_queue_callback_diagnostics.first_discontinuity_valid;
#endif
    portEXIT_CRITICAL(&playback_lock);
    if (!active) return ESP_OK;
    if (reset_tracker) playback_tracker = utl01::Tracker{};

    const size_t frame_bytes = 4;
    const size_t frames = length / frame_bytes;
    const size_t invalid = length % frame_bytes;
    for (size_t i = 0; i < frames; ++i) {
        const utl01::Frame frame{
            read_i16_le(buffer + i * frame_bytes),
            read_i16_le(buffer + i * frame_bytes + 2),
        };
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
        if (!first_discontinuity_already_recorded && !first_discontinuity_found &&
            playback_tracker.synchronized) {
            const utl01::Decoded decoded = utl01::decode(frame);
            if (decoded.valid && decoded.sequence != playback_tracker.expected_sequence) {
                first_discontinuity_found = true;
                first_discontinuity_expected = playback_tracker.expected_sequence;
                first_discontinuity_received = decoded.sequence;
                first_discontinuity_frame_offset = static_cast<uint16_t>(
                    std::min<size_t>(i, UINT16_MAX));
            }
        }
#endif
        playback_tracker.accept(frame);
    }
    const uint32_t elapsed = uint32_t(esp_timer_get_time() - start_us);
    portENTER_CRITICAL(&playback_lock);
    if (playback_stream_generation == generation && playback_active) {
        playback_snapshot.generation = generation;
        playback_snapshot.valid = true;
        playback_snapshot.last_callback_uptime_ms =
            static_cast<uint32_t>(esp_timer_get_time() / 1000);
        playback_snapshot.frames = playback_tracker.frames;
        playback_snapshot.indexed_frames = playback_tracker.indexed_frames;
        playback_snapshot.startup_silence_frames = playback_tracker.startup_silence_frames;
        playback_snapshot.startup_prefill_exceeded_frames = playback_tracker.startup_prefill_exceeded_frames;
        playback_snapshot.invalid_codeword_frames = playback_tracker.invalid_codeword_frames;
        playback_snapshot.sequence_mismatch_frames = playback_tracker.sequence_mismatch_frames;
        playback_snapshot.missing_frames = playback_tracker.missing_frames;
        playback_snapshot.duplicated_frames = playback_tracker.duplicated_frames;
        playback_snapshot.reordered_frames = playback_tracker.reordered_frames;
        playback_snapshot.wraps = playback_tracker.wraps;
        playback_snapshot.forward_gap_frames = playback_tracker.forward_gap_frames;
        playback_snapshot.late_arrival_frames = playback_tracker.late_arrival_frames;
        playback_invalid_bytes += invalid;
        playback_max_callback_us = std::max(playback_max_callback_us, elapsed);
        if (frames && elapsed > (frames * 1000000u) / utl01::kSampleRate)
            ++playback_callback_budget_overruns;
        playback_snapshot.invalid_bytes = playback_invalid_bytes;
        playback_snapshot.callback_budget_overruns = playback_callback_budget_overruns;
        playback_snapshot.max_callback_us = playback_max_callback_us;
        playback_snapshot.first_sequence = playback_tracker.first_sequence;
        playback_snapshot.last_sequence = playback_tracker.last_sequence;
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
        if (playback_queue_callback_diagnostics.callback_count != UINT32_MAX) {
            ++playback_queue_callback_diagnostics.callback_count;
        }
        const uint32_t callback_bytes = static_cast<uint32_t>(
            std::min<size_t>(length, UINT32_MAX));
        if (UINT32_MAX - playback_queue_callback_diagnostics.callback_bytes < callback_bytes) {
            playback_queue_callback_diagnostics.callback_bytes = UINT32_MAX;
        } else {
            playback_queue_callback_diagnostics.callback_bytes += callback_bytes;
        }
        playback_queue_callback_diagnostics.last_callback_byte_length =
            static_cast<uint8_t>(std::min<size_t>(length, UINT8_MAX));
        if (first_discontinuity_found &&
            !playback_queue_callback_diagnostics.first_discontinuity_valid) {
            playback_queue_callback_diagnostics.first_discontinuity_valid = true;
            playback_queue_callback_diagnostics.first_discontinuity_callback = callback_index;
            playback_queue_callback_diagnostics.first_discontinuity_expected = first_discontinuity_expected;
            playback_queue_callback_diagnostics.first_discontinuity_received = first_discontinuity_received;
            playback_queue_callback_diagnostics.first_discontinuity_frame_offset =
                first_discontinuity_frame_offset;
        }
#endif
    }
    portEXIT_CRITICAL(&playback_lock);
    return ESP_OK;
}

static void make_hid_status(uint8_t *buffer) {
    TrackerSnapshot snapshot{};
    bool active;
    uint32_t current_generation;
    uint16_t report_sequence;
    portENTER_CRITICAL(&playback_lock);
    snapshot = playback_snapshot;
    active = playback_active;
    current_generation = playback_stream_generation;
    report_sequence = hid_report_sequence++;
    portEXIT_CRITICAL(&playback_lock);

    utl01::HidPlaybackStatus status{};
    status.active = active;
    status.tracker_synchronized = snapshot.indexed_frames != 0;
    status.snapshot_matches_current_generation = snapshot.valid &&
                                                  snapshot.generation == current_generation;
    status.callback_seen = snapshot.valid;
    status.report_sequence = report_sequence;
    status.current_generation = current_generation;
    status.snapshot_generation = snapshot.generation;
    status.uptime_ms = static_cast<uint32_t>(esp_timer_get_time() / 1000);
    status.last_callback_uptime_ms = snapshot.last_callback_uptime_ms;
    status.indexed_frames = snapshot.indexed_frames;
    status.wraps = snapshot.wraps;
    status.first_sequence = snapshot.first_sequence;
    status.last_sequence = snapshot.last_sequence;
    status.startup_prefill_exceeded_frames = snapshot.startup_prefill_exceeded_frames;
    status.invalid_codeword_frames = snapshot.invalid_codeword_frames;
    status.sequence_mismatch_frames = snapshot.sequence_mismatch_frames;
    status.missing_frames = snapshot.missing_frames;
    status.duplicated_frames = snapshot.duplicated_frames;
    status.reordered_frames = snapshot.reordered_frames;
    status.callback_budget_overruns = snapshot.callback_budget_overruns;
    status.invalid_bytes = snapshot.invalid_bytes;
    utl01::encode_hid_playback_status(status, buffer);
}

#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
static void make_hid_queue_diagnostics(
    uint8_t (&buffer)[utl01::kHidQueueDiagnosticsPayloadBytes]) {
    PlaybackQueueCallbackDiagnostics callback_snapshot{};
    portENTER_CRITICAL(&playback_lock);
    callback_snapshot = playback_queue_callback_diagnostics;
    portEXIT_CRITICAL(&playback_lock);

    uac_speaker_queue_stats_t queue{};
    const bool queue_available = uac_device_get_speaker_queue_stats(&queue) == ESP_OK;
    utl01::HidQueueDiagnostics status{};
    if (queue_available) {
        status.flags |= utl01::kQueueDiagFlagAvailable;
        if (queue.fifo_capacity_bytes != 0) {
            status.flags |= utl01::kQueueDiagFlagFifoObservationAvailable;
        }
        status.queued_packets = static_cast<uint8_t>(std::min<uint32_t>(queue.queued_packets, UINT8_MAX));
        status.queue_high_water_packets = static_cast<uint8_t>(
            std::min<uint32_t>(queue.high_water_packets, UINT8_MAX));
        status.full_events = queue.full_events;
        status.stale_packets = queue.stale_packets;
        status.invalid_packets = queue.invalid_packets;
        status.fifo_overflow_observations = queue.fifo_overflow_observations;
        status.fifo_high_water_bytes = static_cast<uint16_t>(
            std::min<uint32_t>(queue.fifo_high_water_bytes, UINT16_MAX));
        status.fifo_capacity_bytes = static_cast<uint16_t>(
            std::min<uint32_t>(queue.fifo_capacity_bytes, UINT16_MAX));
        status.enqueued_packets = queue.enqueued_packets;
        status.dequeued_packets = queue.dequeued_packets;
        status.enqueued_bytes = queue.enqueued_bytes;
        status.dequeued_bytes = queue.dequeued_bytes;
        if (queue.full_events == UINT32_MAX || queue.stale_packets == UINT32_MAX ||
            queue.invalid_packets == UINT32_MAX || queue.fifo_overflow_observations == UINT32_MAX ||
            queue.enqueued_packets == UINT32_MAX || queue.dequeued_packets == UINT32_MAX ||
            queue.enqueued_bytes == UINT32_MAX || queue.dequeued_bytes == UINT32_MAX) {
            status.flags |= utl01::kQueueDiagFlagCounterSaturated;
        }
    }
    status.playback_callback_count = callback_snapshot.callback_count;
    status.playback_callback_bytes = callback_snapshot.callback_bytes;
    status.first_discontinuity_callback = callback_snapshot.first_discontinuity_callback;
    status.first_discontinuity_expected = callback_snapshot.first_discontinuity_expected;
    status.first_discontinuity_received = callback_snapshot.first_discontinuity_received;
    status.first_discontinuity_frame_offset = callback_snapshot.first_discontinuity_frame_offset;
    status.last_callback_byte_length = callback_snapshot.last_callback_byte_length;
    if (callback_snapshot.callback_count == UINT32_MAX ||
        callback_snapshot.callback_bytes == UINT32_MAX) {
        status.flags |= utl01::kQueueDiagFlagCounterSaturated;
    }
    if (callback_snapshot.first_discontinuity_valid) {
        status.flags |= utl01::kQueueDiagFlagFirstDiscontinuity;
    }
    utl01::encode_hid_queue_diagnostics(status, buffer);
}
#endif

extern "C" uint16_t tud_hid_get_report_cb(uint8_t instance, uint8_t report_id,
                                            hid_report_type_t report_type,
                                            uint8_t *buffer, uint16_t requested_length) {
    if (instance != 0 || !buffer) return 0;
    if (report_id == utl01::kHidStatusReportId && report_type == HID_REPORT_TYPE_INPUT) {
        uint8_t report[utl01::kHidStatusPayloadBytes];
        make_hid_status(report);
        const uint16_t count = static_cast<uint16_t>(
            std::min<size_t>(requested_length, sizeof(report)));
        std::memcpy(buffer, report, count);
        return count;
    }
#if defined(CONFIG_UTL01_QUEUE_DIAGNOSTICS)
    if (report_id == utl01::kHidQueueDiagnosticsReportId &&
        report_type == HID_REPORT_TYPE_FEATURE) {
        uint8_t report[utl01::kHidQueueDiagnosticsPayloadBytes];
        make_hid_queue_diagnostics(report);
        const uint16_t count = static_cast<uint16_t>(
            std::min<size_t>(requested_length, sizeof(report)));
        std::memcpy(buffer, report, count);
        return count;
    }
#endif
    return 0;
}

extern "C" void tud_hid_set_report_cb(uint8_t instance, uint8_t report_id,
                                      hid_report_type_t report_type,
                                      uint8_t const *buffer, uint16_t length) {
    // UTL-01 exposes read-only input status; ignore all host SET_REPORT requests.
    (void)instance;
    (void)report_id;
    (void)report_type;
    (void)buffer;
    (void)length;
}

static void hid_status_task(void *) {
    uint8_t report[utl01::kHidStatusPayloadBytes];
    while (true) {
        if (tud_hid_ready()) {
            make_hid_status(report);
            (void)tud_hid_report(utl01::kHidStatusReportId, report, sizeof(report));
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

static esp_err_t capture_cb(uint8_t *buffer, size_t length, size_t *read,
                            uint32_t lease_generation, void *) {
    const int64_t start_us = esp_timer_get_time();
    bool reset_sequence;
    bool active;
    uint32_t generation;
    portENTER_CRITICAL(&capture_lock);
    generation = capture_stream_generation;
    active = capture_active;
    reset_sequence = capture_reset_pending;
    const bool accepted_lease = utl01::begin_capture_callback(
        lease_generation, generation, active, capture_reset_pending, capture_next_sequence);
    if (accepted_lease && reset_sequence) {
        capture_frames = 0;
        capture_invalid_bytes = 0;
        capture_callback_budget_overruns = 0;
        capture_max_callback_us = 0;
    }
    portEXIT_CRITICAL(&capture_lock);
    if (!accepted_lease) {
        std::memset(buffer, 0, length);
        *read = 0;
        return ESP_OK;
    }

    std::memset(buffer, 0, length);
    const size_t frames = length / 4;
    const size_t invalid = length % 4;
    *read = frames * 4;

    uint32_t sequence = capture_next_sequence;
    for (size_t i = 0; i < frames; ++i) {
        const utl01::Frame frame = utl01::encode(sequence++);
        write_i16_le(buffer + 4 * i, frame.left);
        write_i16_le(buffer + 4 * i + 2, frame.right);
    }
    capture_next_sequence = sequence & utl01::kSequenceMask;

    const uint32_t elapsed = uint32_t(esp_timer_get_time() - start_us);
    portENTER_CRITICAL(&capture_lock);
    const bool current_generation = capture_stream_generation == generation &&
                                    capture_active && lease_generation == generation;
    if (current_generation) {
        capture_callback_generation = lease_generation;
        capture_frames += frames;
        capture_invalid_bytes += invalid;
        capture_max_callback_us = std::max(capture_max_callback_us, elapsed);
        if (frames && elapsed > (frames * 1000000u) / utl01::kSampleRate)
            ++capture_callback_budget_overruns;
    }
    portEXIT_CRITICAL(&capture_lock);
    if (!current_generation) {
        std::memset(buffer, 0, length);
        *read = 0;
    }
    return ESP_OK;
}

static void stream_interface_cb(uint8_t interface_number, uint8_t alternate_setting, void *) {
    if (interface_number == 1) {
        portENTER_CRITICAL(&playback_lock);
        ++playback_stream_generation;
        playback_active = alternate_setting != 0;
        playback_reset_pending = true;
        portEXIT_CRITICAL(&playback_lock);
        ESP_LOGI(TAG, "playback interface alt=%u generation=%u", unsigned(alternate_setting),
                 unsigned(playback_stream_generation));
    } else if (interface_number == 2) {
        portENTER_CRITICAL(&capture_lock);
        ++capture_stream_generation;
        capture_active = alternate_setting != 0;
        capture_reset_pending = true;
        portEXIT_CRITICAL(&capture_lock);
        ESP_LOGI(TAG, "capture interface alt=%u generation=%u", unsigned(alternate_setting),
                 unsigned(capture_stream_generation));
    }
}

static void report_task(void *) {
    while (true) {
        TrackerSnapshot playback;
        uint64_t p_invalid, p_budget_overruns;
        uint32_t p_max;
        uint64_t c_frames, c_invalid, c_budget_overruns;
        uint32_t c_max;
        uint32_t p_generation, c_generation, c_callback_generation;
        bool p_active, c_active;

        portENTER_CRITICAL(&playback_lock);
        playback = playback_snapshot;
        p_invalid = playback_invalid_bytes;
        p_budget_overruns = playback_callback_budget_overruns;
        p_max = playback_max_callback_us;
        p_generation = playback_stream_generation;
        p_active = playback_active;
        portEXIT_CRITICAL(&playback_lock);
        portENTER_CRITICAL(&capture_lock);
        c_frames = capture_frames;
        c_invalid = capture_invalid_bytes;
        c_budget_overruns = capture_callback_budget_overruns;
        c_max = capture_max_callback_us;
        c_generation = capture_stream_generation;
        c_callback_generation = capture_callback_generation;
        c_active = capture_active;
        portEXIT_CRITICAL(&capture_lock);

        ESP_LOGI(TAG,
                 "rx_interface_generation=%u rx_interface_active=%u rx_callback_generation=%u rx_frames=%llu rx_indexed_frames=%llu rx_startup_silence=%llu rx_prefill_overrun=%llu rx_invalid_codeword=%llu rx_sequence_mismatch=%llu rx_forward_gap=%llu rx_late_arrival=%llu rx_missing=%llu rx_duplicate=%llu rx_reordered=%llu rx_wraps=%llu rx_invalid_bytes=%llu rx_callback_budget_overrun=%llu rx_max_us=%u",
                 unsigned(p_generation), unsigned(p_active), unsigned(playback.generation),
                 (unsigned long long)playback.frames,
                 (unsigned long long)playback.indexed_frames,
                 (unsigned long long)playback.startup_silence_frames,
                 (unsigned long long)playback.startup_prefill_exceeded_frames,
                 (unsigned long long)playback.invalid_codeword_frames,
                 (unsigned long long)playback.sequence_mismatch_frames,
                 (unsigned long long)playback.forward_gap_frames,
                 (unsigned long long)playback.late_arrival_frames,
                 (unsigned long long)playback.missing_frames,
                 (unsigned long long)playback.duplicated_frames,
                 (unsigned long long)playback.reordered_frames,
                 (unsigned long long)playback.wraps,
                 (unsigned long long)p_invalid,
                 (unsigned long long)p_budget_overruns, unsigned(p_max));
        ESP_LOGI(TAG,
                 "tx_interface_generation=%u tx_interface_active=%u tx_callback_generation=%u tx_frames=%llu tx_invalid_bytes=%llu tx_callback_budget_overrun=%llu tx_max_us=%u",
                 unsigned(c_generation), unsigned(c_active), unsigned(c_callback_generation),
                 (unsigned long long)c_frames,
                 (unsigned long long)c_invalid,
                 (unsigned long long)c_budget_overruns, unsigned(c_max));
        vTaskDelay(pdMS_TO_TICKS(5000));
    }
}

extern "C" void app_main(void) {
    ESP_ERROR_CHECK(utl01_identity_init());
    ESP_ERROR_CHECK(utl01_usb_budget[0] == 2 ? ESP_OK : ESP_FAIL);
    ESP_ERROR_CHECK(utl01_usb_budget[5] == utl01::kHidStatusWireBytes ? ESP_OK : ESP_FAIL);

    uac_device_config_t config{};
    config.output_cb = playback_cb;
    config.input_cb = capture_cb;
    config.set_interface_cb = stream_interface_cb;
    config.spk_itf_num = 1;
    config.mic_itf_num = 2;
    ESP_ERROR_CHECK(uac_device_init(&config));
    ESP_ERROR_CHECK(xTaskCreate(report_task, "utl01_report", 3072, nullptr, 3, nullptr) == pdPASS
                        ? ESP_OK
                        : ESP_FAIL);
    ESP_ERROR_CHECK(xTaskCreate(hid_status_task, "utl01_hid_status", 3072, nullptr, 3, nullptr) == pdPASS
                        ? ESP_OK
                        : ESP_FAIL);
    ESP_LOGI(TAG, "UTL-01 UAC2 48 kHz stereo PCM16 sequence generator/sink; "
                  "playback callback status is available over optional read-only HID report 2; "
                  "stream counters are reset on AS alternate-setting generations");
}
