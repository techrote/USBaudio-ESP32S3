// Provisional UAC adapter for this independent effects specimen.
// Transport descriptor lineage: TRN-01 at 4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073.
// The Espressif component remains pinned and unmodified. Physical USB NOT-RUN.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "tusb.h"
#include "usb_device_uac.h"
#include "stream_state.hpp"
#include "../../dsp.hpp"

#ifndef FX_DEFAULT_PRESET
#define FX_DEFAULT_PRESET 0
#endif
static_assert(FX_DEFAULT_PRESET >= 0 && FX_DEFAULT_PRESET < 3, "Preset must be 0, 1 or 2");
static_assert(CONFIG_UAC_SAMPLE_RATE == 48000 && CONFIG_UAC_BIT_RESOLUTION == 16,
              "This specimen is qualified computationally only at 48k PCM16");
static_assert(CONFIG_UAC_SPEAKER_CHANNEL_NUM == 2 && CONFIG_UAC_MIC_CHANNEL_NUM == 2,
              "Stereo only");

static fx10::Engine engine;
static fx_transport::State state;
static fx_transport::GainRamp gain;
static portMUX_TYPE state_lock = portMUX_INITIALIZER_UNLOCKED;
static uint32_t applied_epoch = 0;
static int16_t input_block[2*48], output_block[2*48];
extern "C" esp_err_t fx_identity_init(void);
extern "C" const uint32_t fx_usb_budget[8];
// Exposed constant for target ELF resource audit. This is sizeof(target Engine).
extern "C" __attribute__((used)) const volatile uint32_t fx_engine_state_bytes = sizeof(engine);
extern "C" __attribute__((used)) const volatile uint32_t fx_transport_state_bytes = sizeof(state);
extern "C" __attribute__((used)) const volatile uint32_t fx_working_buffer_bytes = sizeof(input_block) + sizeof(output_block);

static esp_err_t playback(uint8_t *buf, size_t len, void *) {
    portENTER_CRITICAL(&state_lock);
    state.push(buf, len);
    portEXIT_CRITICAL(&state_lock);
    return ESP_OK;
}

static esp_err_t capture(uint8_t *buf, size_t len, size_t *read, void *) {
    const int64_t start = esp_timer_get_time();
    std::memset(buf, 0, len);
    *read = len - len % 4;
    const size_t requested = *read / 4;
    uint32_t epoch, target_gain;
    uint8_t preset;
    bool bypass, muted, active;
    portENTER_CRITICAL(&state_lock);
    state.invalid_bytes += uint32_t(len % 4);
    epoch = state.epoch;
    preset = state.preset; bypass = state.bypass;
    target_gain = state.gain_q15; muted = state.muted;
    active = state.ready();
    // One complete callback is primed before consuming, reducing startup underrun.
    if (active && !state.primed && state.count >= requested) state.primed = true;
    active = active && state.primed;
    state.capture_frames += uint32_t(requested);
    portEXIT_CRITICAL(&state_lock);

    // The capture task alone mutates/resets the DSP. USB/HID tasks only post epochs.
    if (epoch != applied_epoch) {
        engine.set_preset(preset);
        engine.set_bypass(bypass);
        engine.reset();
        applied_epoch = epoch;
    }
    gain.target(target_gain);
    if (active) {
        for (size_t pos = 0; pos < requested; pos += 48) {
            const size_t n = std::min(size_t(48), requested-pos);
            std::fill(input_block, input_block + 2*n, int16_t(0));
            portENTER_CRITICAL(&state_lock);
            const size_t got = state.epoch == epoch ? state.pop(input_block, n) : 0;
            state.underflow_frames += uint32_t(n-got);
            portEXIT_CRITICAL(&state_lock);
            engine.process(input_block, output_block, n);
            for (size_t i = 0; i < n; ++i) {
                const uint32_t g = gain.next();
                for (size_t ch = 0; ch < 2; ++ch) {
                    const int16_t sample = muted ? 0 : fx_transport::scale_pcm(output_block[2*i+ch], g);
                    const uint16_t bits = uint16_t(sample);
                    buf[4*(pos+i)+2*ch] = uint8_t(bits);
                    buf[4*(pos+i)+2*ch+1] = uint8_t(bits >> 8);
                }
            }
        }
    }
    const uint32_t elapsed = uint32_t(esp_timer_get_time() - start);
    portENTER_CRITICAL(&state_lock);
    // A control/lifecycle transition during processing must not publish old audio.
    if (state.epoch != epoch) std::memset(buf, 0, *read);
    state.max_callback_us = std::max(state.max_callback_us, elapsed);
    if (elapsed > (requested * 1000000u) / 48000u) ++state.deadline_misses;
    portEXIT_CRITICAL(&state_lock);
    return ESP_OK;
}

static void mute_cb(uint32_t value, void *) {
    portENTER_CRITICAL(&state_lock); state.muted = value != 0; portEXIT_CRITICAL(&state_lock);
}
static void volume_cb(uint32_t value, void *) {
    value = std::min(value, uint32_t(100));
    const uint32_t target = value == 100 ? 32768 :
        uint32_t(32768.0f * std::pow(10.0f, (-50.0f + 0.5f*float(value))/20.0f) + 0.5f);
    portENTER_CRITICAL(&state_lock); state.gain_q15 = target; portEXIT_CRITICAL(&state_lock);
}

// Public hooks observe stream alternates; component originals are renamed by
// PRIVATE compile definitions without modifying pinned vendor source bytes.
extern "C" bool fx_component_set_itf_cb(uint8_t, tusb_control_request_t const *);
extern "C" bool fx_component_set_itf_close_ep_cb(uint8_t, tusb_control_request_t const *);
extern "C" bool tud_audio_set_itf_cb(uint8_t rhport, tusb_control_request_t const *r) {
    const unsigned itf = tu_u16_low(tu_le16toh(r->wIndex));
    const unsigned alt = tu_u16_low(tu_le16toh(r->wValue));
    portENTER_CRITICAL(&state_lock); state.interface_change(itf, alt); portEXIT_CRITICAL(&state_lock);
    return fx_component_set_itf_cb(rhport, r);
}
extern "C" bool tud_audio_set_itf_close_ep_cb(uint8_t rhport, tusb_control_request_t const *r) {
    const unsigned itf = tu_u16_low(tu_le16toh(r->wIndex));
    portENTER_CRITICAL(&state_lock); state.interface_change(itf, 0); portEXIT_CRITICAL(&state_lock);
    return fx_component_set_itf_close_ep_cb(rhport, r);
}
extern "C" void tud_mount_cb(void) {
    portENTER_CRITICAL(&state_lock); state.mount(true); portEXIT_CRITICAL(&state_lock);
}
extern "C" void tud_umount_cb(void) {
    portENTER_CRITICAL(&state_lock); state.mount(false); portEXIT_CRITICAL(&state_lock);
}
extern "C" void tud_suspend_cb(bool) {
    portENTER_CRITICAL(&state_lock); state.suspend(true); portEXIT_CRITICAL(&state_lock);
}
extern "C" void tud_resume_cb(void) {
    portENTER_CRITICAL(&state_lock); state.suspend(false); portEXIT_CRITICAL(&state_lock);
}

static void write32(uint8_t *p, uint32_t v) {
    for (unsigned i=0; i<4; ++i) p[i]=uint8_t(v >> (8*i));
}
static void make_status(uint8_t *p) {
    std::memset(p, 0, 40);
    portENTER_CRITICAL(&state_lock);
    p[0] = 1; p[1] = 10; p[2] = state.preset;
    p[3] = uint8_t(state.ready()) | (uint8_t(state.bypass)<<1) |
           (uint8_t(state.muted)<<2) | (uint8_t(state.primed)<<3);
    write32(p+4, state.playback_frames); write32(p+8, state.capture_frames);
    write32(p+12, state.underflow_frames); write32(p+16, state.dropped_frames);
    write32(p+20, state.invalid_bytes); write32(p+24, state.resets);
    write32(p+28, state.max_callback_us); write32(p+32, state.deadline_misses);
    p[36] = uint8_t(state.count); p[37] = uint8_t(state.count>>8);
    p[38] = uint8_t(state.high_water); p[39] = uint8_t(state.high_water>>8);
    portEXIT_CRITICAL(&state_lock);
}
extern "C" uint16_t tud_hid_get_report_cb(uint8_t, uint8_t id, hid_report_type_t type,
                                          uint8_t *buffer, uint16_t len) {
    if (id != 2 || type != HID_REPORT_TYPE_INPUT) return 0;
    uint8_t report[40]; make_status(report);
    const auto n = uint16_t(std::min(size_t(len), sizeof(report)));
    std::memcpy(buffer, report, n); return n;
}
extern "C" void tud_hid_set_report_cb(uint8_t, uint8_t id, hid_report_type_t type,
                                      uint8_t const *buffer, uint16_t len) {
    if (id != 1 || type != HID_REPORT_TYPE_FEATURE || len != 8 || !buffer) return;
    // Reserved bytes must be zero. Never treat arbitrary short reports as commands.
    for (unsigned i = 2; i < 8; ++i) if (buffer[i]) return;
    portENTER_CRITICAL(&state_lock); state.command(buffer[0], buffer[1]); portEXIT_CRITICAL(&state_lock);
}
static void status_task(void *) {
    uint8_t report[40];
    while (true) {
        if (tud_hid_ready()) { make_status(report); tud_hid_report(2, report, sizeof(report)); }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}
extern "C" void app_main(void) {
    ESP_ERROR_CHECK(fx_identity_init());
    ESP_ERROR_CHECK(fx_usb_budget[0] == 2 ? ESP_OK : ESP_FAIL);
    ESP_LOGI("fx", "Target bytes: DSP=%u transport=%u working=%u", unsigned(fx_engine_state_bytes), unsigned(fx_transport_state_bytes), unsigned(fx_working_buffer_bytes));
    state.preset = FX_DEFAULT_PRESET;
    engine.set_preset(FX_DEFAULT_PRESET);
    engine.reset();
    uac_device_config_t config{};
    config.output_cb = playback; config.input_cb = capture;
    config.set_mute_cb = mute_cb; config.set_volume_cb = volume_cb;
    config.spk_itf_num = 1; config.mic_itf_num = 2;
    ESP_ERROR_CHECK(uac_device_init(&config));
    ESP_ERROR_CHECK(xTaskCreate(status_task, "fx_status", 3072, nullptr, 4, nullptr) == pdPASS ? ESP_OK : ESP_FAIL);
    ESP_LOGI("fx", "FX-%02d UAC2 48k stereo PCM16, default preset %u, Engine %u bytes; physical unqualified",
             10, unsigned(FX_DEFAULT_PRESET), unsigned(sizeof(engine)));
}
