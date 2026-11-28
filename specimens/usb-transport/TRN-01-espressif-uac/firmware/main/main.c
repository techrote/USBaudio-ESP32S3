#include <math.h>
#include <stdint.h>
#include <string.h>

#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/portmacro.h"
#include "freertos/stream_buffer.h"
#include "freertos/task.h"
#include "tusb.h"
#include "usb_device_uac.h"

#define TRN01_SAMPLE_RATE       CONFIG_UAC_SAMPLE_RATE
#define TRN01_CHANNELS          2
#define TRN01_BYTES_PER_SAMPLE  2
#define TRN01_FRAME_BYTES       (TRN01_CHANNELS * TRN01_BYTES_PER_SAMPLE)
#define TRN01_RING_MS           20
#define TRN01_RING_CAPACITY     ((TRN01_SAMPLE_RATE * TRN01_FRAME_BYTES * TRN01_RING_MS) / 1000)
#define TRN01_HID_STATUS_LEN    40

enum {
    MODE_GENERATED = 0,
    MODE_IDENTITY = 1,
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
    uint16_t ring_min_frames;
    uint16_t ring_max_frames;
    uint8_t mode;
    uint8_t route;
    uint8_t gain_level;
    uint8_t muted;
    uint8_t usb_flags;
    uint8_t version;
} __attribute__((packed)) trn01_status_t;

static const char *TAG = "trn01";
static portMUX_TYPE s_state_lock = portMUX_INITIALIZER_UNLOCKED;
static StaticStreamBuffer_t s_loopback_control;
static StreamBufferHandle_t s_loopback;
static uint8_t s_loopback_storage[TRN01_RING_CAPACITY];

static uint32_t s_playback_frames;
static uint32_t s_capture_frames;
static uint32_t s_generated_frames;
static uint32_t s_underflow_frames;
static uint32_t s_dropped_frames;
static uint32_t s_invalid_bytes;
static uint16_t s_ring_min_frames = UINT16_MAX;
static uint16_t s_ring_max_frames;
static uint8_t s_mode = MODE_GENERATED;
static uint8_t s_route = ROUTE_IDENTITY;
static uint8_t s_gain_level = 100;  // 0 dB in the Espressif component's -50..0 dB range
static uint32_t s_gain_q15 = 32767;
static bool s_muted;
static bool s_usb_mounted;
static bool s_usb_suspended;
static int64_t s_last_playback_us;
static int64_t s_last_capture_us;

static uint32_t s_generator_left = 0x1ACEB00C;
static uint32_t s_generator_right = 0x91E10DA5;

static uint32_t gain_level_to_q15(uint8_t level)
{
    if (level > 100) {
        level = 100;
    }
    const float db = -50.0f + ((float)level * 0.5f);
    return (uint32_t)(32767.0f * powf(10.0f, db / 20.0f) + 0.5f);
}

static void update_ring_watermarks(void)
{
    const uint16_t frames = (uint16_t)(xStreamBufferBytesAvailable(s_loopback) / TRN01_FRAME_BYTES);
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

static esp_err_t playback_sink_cb(uint8_t *buf, size_t len, void *cb_ctx)
{
    (void)cb_ctx;
    const size_t aligned_len = len - (len % TRN01_FRAME_BYTES);
    uint8_t mode;
    portENTER_CRITICAL(&s_state_lock);
    s_last_playback_us = esp_timer_get_time();
    s_playback_frames += (uint32_t)(aligned_len / TRN01_FRAME_BYTES);
    if (aligned_len != len) {
        s_invalid_bytes += (uint32_t)(len - aligned_len);
    }
    mode = s_mode;
    portEXIT_CRITICAL(&s_state_lock);

    if (mode == MODE_IDENTITY && aligned_len > 0) {
        const size_t written = xStreamBufferSend(s_loopback, buf, aligned_len, 0);
        portENTER_CRITICAL(&s_state_lock);
        s_dropped_frames += (uint32_t)((aligned_len - written) / TRN01_FRAME_BYTES);
        portEXIT_CRITICAL(&s_state_lock);
        update_ring_watermarks();
    }
    return ESP_OK;
}

static void apply_route_and_gain(uint8_t *buf, size_t frames, uint8_t route, uint32_t gain_q15, bool muted)
{
    int16_t *samples = (int16_t *)buf;
    for (size_t i = 0; i < frames; ++i) {
        int32_t left = samples[2 * i];
        int32_t right = samples[2 * i + 1];
        switch (route) {
        case ROUTE_SWAP: {
            const int32_t tmp = left;
            left = right;
            right = tmp;
            break;
        }
        case ROUTE_LEFT_TO_BOTH:
            right = left;
            break;
        case ROUTE_RIGHT_TO_BOTH:
            left = right;
            break;
        case ROUTE_MONO_SUM: {
            const int32_t mono = (left + right) / 2;
            left = mono;
            right = mono;
            break;
        }
        default:
            break;
        }
        if (muted) {
            left = 0;
            right = 0;
        } else {
            left = (left * (int32_t)gain_q15) >> 15;
            right = (right * (int32_t)gain_q15) >> 15;
        }
        samples[2 * i] = (int16_t)left;
        samples[2 * i + 1] = (int16_t)right;
    }
}

static esp_err_t capture_source_cb(uint8_t *buf, size_t len, size_t *bytes_read, void *cb_ctx)
{
    (void)cb_ctx;
    const size_t frames = len / TRN01_FRAME_BYTES;
    if ((len % TRN01_FRAME_BYTES) != 0) {
        portENTER_CRITICAL(&s_state_lock);
        s_invalid_bytes += (uint32_t)(len % TRN01_FRAME_BYTES);
        portEXIT_CRITICAL(&s_state_lock);
    }

    uint8_t mode;
    uint8_t route;
    uint32_t gain_q15;
    bool muted;
    portENTER_CRITICAL(&s_state_lock);
    mode = s_mode;
    route = s_route;
    gain_q15 = s_gain_q15;
    muted = s_muted;
    s_last_capture_us = esp_timer_get_time();
    s_capture_frames += (uint32_t)frames;
    if (mode == MODE_GENERATED) {
        s_generated_frames += (uint32_t)frames;
    }
    portEXIT_CRITICAL(&s_state_lock);

    if (mode == MODE_GENERATED) {
        int16_t *samples = (int16_t *)buf;
        for (size_t i = 0; i < frames; ++i) {
            samples[2 * i] = next_generated_sample(&s_generator_left);
            samples[2 * i + 1] = next_generated_sample(&s_generator_right);
        }
    } else {
        memset(buf, 0, len);
        const size_t received = xStreamBufferReceive(s_loopback, buf, len, 0);
        const size_t available_frames = received / TRN01_FRAME_BYTES;
        if ((received % TRN01_FRAME_BYTES) != 0) {
            portENTER_CRITICAL(&s_state_lock);
            s_invalid_bytes += (uint32_t)(received % TRN01_FRAME_BYTES);
            portEXIT_CRITICAL(&s_state_lock);
        }
        if (available_frames < frames) {
            portENTER_CRITICAL(&s_state_lock);
            s_underflow_frames += (uint32_t)(frames - available_frames);
            portEXIT_CRITICAL(&s_state_lock);
        }
        update_ring_watermarks();
    }

    apply_route_and_gain(buf, frames, route, gain_q15, muted);
    *bytes_read = len;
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
    const uint32_t gain_q15 = gain_level_to_q15((uint8_t)volume);
    portENTER_CRITICAL(&s_state_lock);
    s_gain_level = (uint8_t)volume;
    s_gain_q15 = gain_q15;
    portEXIT_CRITICAL(&s_state_lock);
}

static void reset_counters(void)
{
    const uint16_t now = (uint16_t)(xStreamBufferBytesAvailable(s_loopback) / TRN01_FRAME_BYTES);
    portENTER_CRITICAL(&s_state_lock);
    s_playback_frames = 0;
    s_capture_frames = 0;
    s_generated_frames = 0;
    s_underflow_frames = 0;
    s_dropped_frames = 0;
    s_invalid_bytes = 0;
    s_ring_min_frames = now;
    s_ring_max_frames = now;
    portEXIT_CRITICAL(&s_state_lock);
}

static void apply_hid_command(uint8_t command, uint8_t value)
{
    const uint32_t gain_q15 = (command == HID_CMD_SET_GAIN && value <= 100) ? gain_level_to_q15(value) : 0;
    portENTER_CRITICAL(&s_state_lock);
    switch (command) {
    case HID_CMD_SET_MODE:
        if (value <= MODE_IDENTITY) {
            s_mode = value;
        }
        break;
    case HID_CMD_SET_ROUTE:
        if (value < ROUTE_COUNT) {
            s_route = value;
        }
        break;
    case HID_CMD_SET_GAIN:
        if (value <= 100) {
            s_gain_level = value;
            s_gain_q15 = gain_q15;
        }
        break;
    case HID_CMD_SET_MUTE:
        s_muted = (value != 0);
        break;
    default:
        break;
    }
    portEXIT_CRITICAL(&s_state_lock);

    if (command == HID_CMD_RESET_COUNTERS) {
        reset_counters();
    }
}

static void make_status_report(uint8_t report[TRN01_HID_STATUS_LEN])
{
    trn01_status_t status = {
        .version = 1,
        .ring_min_frames = UINT16_MAX,
    };
    portENTER_CRITICAL(&s_state_lock);
    status.playback_frames = s_playback_frames;
    status.capture_frames = s_capture_frames;
    status.generated_frames = s_generated_frames;
    status.underflow_frames = s_underflow_frames;
    status.dropped_frames = s_dropped_frames;
    status.invalid_bytes = s_invalid_bytes;
    status.ring_min_frames = s_ring_min_frames;
    status.ring_max_frames = s_ring_max_frames;
    status.mode = s_mode;
    status.route = s_route;
    status.gain_level = s_gain_level;
    status.muted = s_muted ? 1 : 0;
    const int64_t last_playback_us = s_last_playback_us;
    const int64_t last_capture_us = s_last_capture_us;
    const bool usb_mounted = s_usb_mounted;
    const bool usb_suspended = s_usb_suspended;
    portEXIT_CRITICAL(&s_state_lock);

    const int64_t now_us = esp_timer_get_time();
    status.usb_flags = (usb_mounted ? 1 : 0) | (usb_suspended ? 2 : 0) |
                       ((last_playback_us > 0 && now_us - last_playback_us < 500000) ? 4 : 0) |
                       ((last_capture_us > 0 && now_us - last_capture_us < 500000) ? 8 : 0);

    const uint16_t ring_now = (uint16_t)(xStreamBufferBytesAvailable(s_loopback) / TRN01_FRAME_BYTES);
    if (status.ring_min_frames == UINT16_MAX) {
        status.ring_min_frames = ring_now;
    }
    memset(report, 0, TRN01_HID_STATUS_LEN);
    memcpy(report, &status, sizeof(status));
    report[sizeof(status)] = (uint8_t)(ring_now & 0xFF);
    report[sizeof(status) + 1] = (uint8_t)(ring_now >> 8);
}

uint16_t tud_hid_get_report_cb(uint8_t instance, uint8_t report_id, hid_report_type_t report_type,
                               uint8_t *buffer, uint16_t reqlen)
{
    (void)instance;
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
    if (report_id == 1 && report_type == HID_REPORT_TYPE_OUTPUT && buffer != NULL && bufsize >= 2) {
        apply_hid_command(buffer[0], buffer[1]);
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
    portEXIT_CRITICAL(&s_state_lock);
}

void tud_umount_cb(void)
{
    portENTER_CRITICAL(&s_state_lock);
    s_usb_mounted = false;
    s_usb_suspended = false;
    s_last_playback_us = 0;
    s_last_capture_us = 0;
    portEXIT_CRITICAL(&s_state_lock);
}

void tud_suspend_cb(bool remote_wakeup_en)
{
    (void)remote_wakeup_en;
    portENTER_CRITICAL(&s_state_lock);
    s_usb_suspended = true;
    portEXIT_CRITICAL(&s_state_lock);
}

void tud_resume_cb(void)
{
    portENTER_CRITICAL(&s_state_lock);
    s_usb_suspended = false;
    portEXIT_CRITICAL(&s_state_lock);
}

void app_main(void)
{
    s_loopback = xStreamBufferCreateStatic(sizeof(s_loopback_storage), 1,
                                           s_loopback_storage, &s_loopback_control);
    ESP_ERROR_CHECK(s_loopback == NULL ? ESP_ERR_NO_MEM : ESP_OK);

    uac_device_config_t config = {
        .output_cb = playback_sink_cb,
        .input_cb = capture_source_cb,
        .set_mute_cb = set_uac_mute,
        .set_volume_cb = set_uac_volume,
        .cb_ctx = NULL,
        .spk_itf_num = 1,
        .mic_itf_num = 2,
    };
    ESP_ERROR_CHECK(uac_device_init(&config));
    BaseType_t task_ok = xTaskCreate(hid_status_task, "trn01_hid", 3072, NULL, 4, NULL);
    ESP_ERROR_CHECK(task_ok == pdPASS ? ESP_OK : ESP_FAIL);

    ESP_LOGI(TAG, "UAC 2.0 full-speed stereo PCM16 %u Hz; OUT sink, IN generator/identity; HID controls active",
             (unsigned)TRN01_SAMPLE_RATE);
}
