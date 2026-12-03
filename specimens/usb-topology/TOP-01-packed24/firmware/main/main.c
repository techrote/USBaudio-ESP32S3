#include <math.h>
#include <stdatomic.h>
#include <stdint.h>
#include <string.h>

#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "tusb.h"
#include "top01_audio_core.h"
#include "uac_config.h"
#include "usb_descriptors.h"
#include "usb_device_uac.h"

#define TOP01_CHANNELS 2u
#define TOP01_SLOT_BYTES CONFIG_UAC_BYTES_PER_SAMPLE
#define TOP01_FRAME_BYTES (TOP01_CHANNELS * TOP01_SLOT_BYTES)
#define TOP01_RING_FRAMES 1024u
#if CONFIG_TOP01_CAPTURE_SEQUENCE
#define TOP01_SEQUENCE_ENABLED 1u
#else
#define TOP01_SEQUENCE_ENABLED 0u
#endif

static const char *TAG = "top01";
static top01_frame_ring_t s_ring;
static top01_lifecycle_t s_lifecycle;
static uint8_t s_ring_pcm[TOP01_RING_FRAMES * TOP01_FRAME_BYTES];
static uint32_t s_ring_generation[TOP01_RING_FRAMES];
static _Atomic uint32_t s_playback_frames;
static _Atomic uint32_t s_capture_frames;
static _Atomic uint32_t s_generated_frames;
static _Atomic uint32_t s_underflow_frames;
static _Atomic uint32_t s_overflow_frames;
static _Atomic uint32_t s_stale_frames;
static _Atomic uint32_t s_invalid_bytes;
static _Atomic uint32_t s_callback_max_us;
static _Atomic uint32_t s_callback_count;
static _Atomic uint32_t s_gain_q16 = 65536u;
static _Atomic bool s_muted;
#if CONFIG_TOP01_CAPTURE_SEQUENCE
static uint32_t s_sequence_generation = UINT32_MAX;
static uint32_t s_sequence_frame;
#endif

static uint32_t update_max(_Atomic uint32_t *target, uint32_t value)
{
    uint32_t old = atomic_load_explicit(target, memory_order_relaxed);
    while (old < value && !atomic_compare_exchange_weak_explicit(target, &old, value,
            memory_order_relaxed, memory_order_relaxed)) {
    }
    return old;
}

static void account_callback_time(int64_t start_us)
{
    const int64_t elapsed = esp_timer_get_time() - start_us;
    const uint32_t us = elapsed > UINT32_MAX ? UINT32_MAX : (uint32_t)elapsed;
    (void)atomic_fetch_add_explicit(&s_callback_count, 1u, memory_order_relaxed);
    (void)update_max(&s_callback_max_us, us);
}

#if !CONFIG_TOP01_CAPTURE_SEQUENCE
static void apply_controls(uint8_t *pcm, uint32_t frames)
{
    if (atomic_load_explicit(&s_muted, memory_order_relaxed)) {
        memset(pcm, 0, (size_t)frames * TOP01_FRAME_BYTES);
        return;
    }
    const uint32_t gain = atomic_load_explicit(&s_gain_q16, memory_order_relaxed);
    if (gain == 65536u) {
        return;
    }
    for (uint32_t frame = 0; frame < frames; ++frame) {
        for (uint32_t channel = 0; channel < TOP01_CHANNELS; ++channel) {
            uint8_t *sample = pcm + (size_t)frame * TOP01_FRAME_BYTES + channel * TOP01_SLOT_BYTES;
            int32_t value = top01_pcm24_slot_read(sample, TOP01_SLOT_BYTES);
            int64_t scaled = (int64_t)value * gain;
            scaled += scaled >= 0 ? 32768 : -32768;
            top01_pcm24_slot_write(sample, TOP01_SLOT_BYTES, (int32_t)(scaled / 65536));
        }
    }
}
#endif

static esp_err_t playback_sink_cb(uint8_t *buffer, size_t length, void *ctx)
{
    (void)ctx;
    const int64_t started = esp_timer_get_time();
    if (buffer == NULL || length % TOP01_FRAME_BYTES != 0) {
        (void)atomic_fetch_add_explicit(&s_invalid_bytes, (uint32_t)length, memory_order_relaxed);
        account_callback_time(started);
        return ESP_OK;
    }
    const uint32_t frames = (uint32_t)(length / TOP01_FRAME_BYTES);
    (void)atomic_fetch_add_explicit(&s_playback_frames, frames, memory_order_relaxed);
#if !CONFIG_TOP01_CAPTURE_SEQUENCE
    const uint32_t generation = top01_lifecycle_generation(&s_lifecycle);
    const uint32_t accepted = top01_frame_ring_write(&s_ring, buffer, frames, generation);
    (void)atomic_fetch_add_explicit(&s_overflow_frames, frames - accepted, memory_order_relaxed);
#endif
    account_callback_time(started);
    return ESP_OK;
}

static esp_err_t capture_source_cb(uint8_t *buffer, size_t length, size_t *bytes_read, void *ctx)
{
    (void)ctx;
    const int64_t started = esp_timer_get_time();
    if (buffer == NULL || bytes_read == NULL || length % TOP01_FRAME_BYTES != 0) {
        if (buffer != NULL) {
            memset(buffer, 0, length);
        }
        if (bytes_read != NULL) {
            *bytes_read = length;
        }
        (void)atomic_fetch_add_explicit(&s_invalid_bytes, (uint32_t)length, memory_order_relaxed);
        account_callback_time(started);
        return ESP_OK;
    }

    const uint32_t frames = (uint32_t)(length / TOP01_FRAME_BYTES);
    const uint32_t generation = top01_lifecycle_generation(&s_lifecycle);
    if (!top01_lifecycle_capture_ready(&s_lifecycle)) {
        memset(buffer, 0, length);
    } else {
#if CONFIG_TOP01_CAPTURE_SEQUENCE
        if (s_sequence_generation != generation) {
            s_sequence_frame = 0;
            s_sequence_generation = generation;
        }
        for (uint32_t i = 0; i < frames; ++i) {
            top01_sequence_frame(s_sequence_frame++,
                                 buffer + (size_t)i * TOP01_FRAME_BYTES,
                                 TOP01_SLOT_BYTES);
        }
        (void)atomic_fetch_add_explicit(&s_generated_frames, frames, memory_order_relaxed);
#else
        const top01_read_result_t result = top01_frame_ring_read(&s_ring, buffer, frames, generation);
        (void)atomic_fetch_add_explicit(&s_underflow_frames, result.underflow_frames, memory_order_relaxed);
        (void)atomic_fetch_add_explicit(&s_stale_frames, result.stale_frames, memory_order_relaxed);
        apply_controls(buffer, frames);
#endif
    }
    (void)atomic_fetch_add_explicit(&s_capture_frames, frames, memory_order_relaxed);
    *bytes_read = length;
    account_callback_time(started);
    return ESP_OK;
}

static void set_uac_mute(uint32_t mute, void *ctx)
{
    (void)ctx;
    atomic_store_explicit(&s_muted, mute != 0, memory_order_relaxed);
}

static void set_uac_volume(uint32_t volume, void *ctx)
{
    (void)ctx;
    if (volume > 100u) {
        volume = 100u;
    }
    const float db = -50.0f + 0.5f * (float)volume;
    const float linear = powf(10.0f, db / 20.0f);
    uint32_t gain = (uint32_t)(linear * 65536.0f + 0.5f);
    if (volume == 100u) {
        gain = 65536u;
    }
    atomic_store_explicit(&s_gain_q16, gain, memory_order_relaxed);
}

static void stream_state_cb(uac_stream_direction_t direction, bool active,
                            uint8_t alternate_setting, void *ctx)
{
    (void)ctx;
    if (direction == UAC_STREAM_PLAYBACK) {
        top01_lifecycle_stream(&s_lifecycle, true, active && alternate_setting != 0);
    } else if (direction == UAC_STREAM_CAPTURE) {
        top01_lifecycle_stream(&s_lifecycle, false, active && alternate_setting != 0);
    }
    ESP_LOGI(TAG, "%s alt=%u active=%u generation=%lu",
             direction == UAC_STREAM_PLAYBACK ? "playback" : "capture",
             (unsigned)alternate_setting, active ? 1u : 0u,
             (unsigned long)top01_lifecycle_generation(&s_lifecycle));
}

void tud_mount_cb(void)
{
    top01_lifecycle_bus(&s_lifecycle, true, false);
    uac_device_set_bus_state(true, false);
}

void tud_umount_cb(void)
{
    uac_device_set_bus_state(false, false);
    top01_lifecycle_bus(&s_lifecycle, false, false);
}

void tud_suspend_cb(bool remote_wakeup_en)
{
    (void)remote_wakeup_en;
    uac_device_set_bus_state(true, true);
    top01_lifecycle_bus(&s_lifecycle, true, true);
}

void tud_resume_cb(void)
{
    top01_lifecycle_bus(&s_lifecycle, true, false);
    uac_device_set_bus_state(true, false);
}

static void telemetry_task(void *arg)
{
    (void)arg;
    for (;;) {
        vTaskDelay(pdMS_TO_TICKS(5000));
    ESP_LOGI(TAG, "window5s frames playback=%lu capture=%lu generated=%lu ring=%lu/%u underflow=%lu overflow=%lu stale=%lu invalid=%lu cb_max_us=%lu cb_count=%lu gen=%lu",
             (unsigned long)atomic_exchange_explicit(&s_playback_frames, 0u, memory_order_relaxed),
             (unsigned long)atomic_exchange_explicit(&s_capture_frames, 0u, memory_order_relaxed),
             (unsigned long)atomic_exchange_explicit(&s_generated_frames, 0u, memory_order_relaxed),
                 (unsigned long)top01_frame_ring_used(&s_ring), TOP01_RING_FRAMES,
             (unsigned long)atomic_exchange_explicit(&s_underflow_frames, 0u, memory_order_relaxed),
             (unsigned long)atomic_exchange_explicit(&s_overflow_frames, 0u, memory_order_relaxed),
             (unsigned long)atomic_exchange_explicit(&s_stale_frames, 0u, memory_order_relaxed),
             (unsigned long)atomic_exchange_explicit(&s_invalid_bytes, 0u, memory_order_relaxed),
             (unsigned long)atomic_exchange_explicit(&s_callback_max_us, 0u, memory_order_relaxed),
             (unsigned long)atomic_exchange_explicit(&s_callback_count, 0u, memory_order_relaxed),
                 (unsigned long)top01_lifecycle_generation(&s_lifecycle));
    }
}

void app_main(void)
{
    top01_lifecycle_init(&s_lifecycle);
    ESP_ERROR_CHECK(top01_frame_ring_init(&s_ring, s_ring_pcm, s_ring_generation,
                                          TOP01_RING_FRAMES, TOP01_FRAME_BYTES) ?
                    ESP_OK : ESP_ERR_INVALID_ARG);
    uac_device_config_t config = {
        .output_cb = playback_sink_cb,
        .input_cb = capture_source_cb,
        .set_mute_cb = set_uac_mute,
        .set_volume_cb = set_uac_volume,
        .stream_state_cb = stream_state_cb,
        .cb_ctx = NULL,
        .spk_itf_num = TOP01_ITF_AUDIO_PLAYBACK,
        .mic_itf_num = TOP01_ITF_AUDIO_CAPTURE,
    };
    ESP_ERROR_CHECK(uac_device_init(&config));
    const BaseType_t task = xTaskCreate(telemetry_task, "top01_stat", 3072, NULL, 2, NULL);
    ESP_ERROR_CHECK(task == pdPASS ? ESP_OK : ESP_FAIL);
    ESP_LOGI(TAG, "TOP-01 UAC2 full-speed 48 kHz stereo, %u-bit in %u-byte slots; sequence=%u",
             (unsigned)CONFIG_UAC_BIT_RESOLUTION, (unsigned)CONFIG_UAC_BYTES_PER_SAMPLE,
             TOP01_SEQUENCE_ENABLED);
}

