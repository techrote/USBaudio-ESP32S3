#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

#include "esp_cpu.h"
#include "esp_err.h"
#include "esp_timer.h"
#include "usb_device_uac.h"
#include "uac_config.h"

#define SAMPLE_RATE 48000u
#define VOICE_COUNT 8u
#define CAPTURE_INTERFACE 1
#define TABLE_BITS 11u
#define TABLE_SIZE (1u << TABLE_BITS)
#define TABLE_MASK (TABLE_SIZE - 1u)
#define PHRASE_FRAMES SAMPLE_RATE
#define RAMP_FRAMES 2400u
#define CALLBACK_BUDGET_CYCLES 2400000u
#define PHASE_PER_RAD 683565276.0f

static const uint8_t chord_notes[4][VOICE_COUNT] = {
    {48, 55, 60, 64, 67, 71, 76, 79},
    {45, 52, 57, 60, 64, 67, 72, 76},
    {41, 48, 53, 57, 60, 64, 69, 72},
    {43, 50, 55, 59, 62, 65, 67, 71},
};
static const float mod_ratios[4] = {1.0f, 2.0f, 3.0f, 1.5f};
static const float mod_indices[4] = {0.7f, 1.8f, 2.8f, 1.1f};
static const float stereo_pan[VOICE_COUNT] = {-0.9f, -0.64f, -0.38f, -0.12f, 0.12f, 0.38f, 0.64f, 0.9f};

static float sine_table[TABLE_SIZE];
static float frequencies[128];
static uint32_t carrier_phase[VOICE_COUNT];
static uint32_t mod_phase[VOICE_COUNT];
static uint32_t carrier_step[VOICE_COUNT];
static uint32_t mod_step[VOICE_COUNT];
static int32_t mod_depth_phase[4];
static float gain_l[VOICE_COUNT];
static float gain_r[VOICE_COUNT];
static float stream_gain;
static uint64_t frame_cursor;
static int64_t last_callback_end_us;

// Kept in RAM for the optional later HID diagnostic image; no console I/O occurs in the audio path.
static volatile uint32_t callback_count;
static volatile uint32_t callback_max_cycles;
static volatile uint32_t callback_max_us;
static volatile uint32_t callback_late_blocks;
static volatile uint32_t callback_bad_buffers;

static uint32_t phase_step(float hz)
{
    const double scaled = ((double)hz * 4294967296.0) / (double)SAMPLE_RATE;
    return (uint32_t)(scaled + 0.5);
}

static void synth_init(void)
{
    for (unsigned i = 0; i < TABLE_SIZE; ++i) {
        sine_table[i] = sinf((float)(6.2831853071795864769 * i / TABLE_SIZE));
    }
    for (unsigned n = 0; n < 128; ++n) {
        frequencies[n] = 440.0f * powf(2.0f, ((float)n - 69.0f) / 12.0f);
    }
    for (unsigned i = 0; i < 4; ++i) {
        mod_depth_phase[i] = (int32_t)(mod_indices[i] * PHASE_PER_RAD);
    }
    for (unsigned i = 0; i < VOICE_COUNT; ++i) {
        const float pan = stereo_pan[i];
        gain_l[i] = sqrtf(0.5f * (1.0f - pan));
        gain_r[i] = sqrtf(0.5f * (1.0f + pan));
    }
}

static inline float table_sine(uint32_t phase)
{
    const unsigned index = phase >> (32u - TABLE_BITS);
    const uint32_t fraction_bits = phase & ((1u << (32u - TABLE_BITS)) - 1u);
    const float fraction = (float)fraction_bits * (1.0f / 2097152.0f);
    const float a = sine_table[index];
    const float b = sine_table[(index + 1u) & TABLE_MASK];
    return a + (b - a) * fraction;
}

static void set_chord(unsigned chord)
{
    const float ratio = mod_ratios[chord];
    for (unsigned i = 0; i < VOICE_COUNT; ++i) {
        const float hz = frequencies[chord_notes[chord][i]];
        carrier_step[i] = phase_step(hz);
        mod_step[i] = phase_step(hz * ratio);
    }
}

static inline int16_t pcm16(float x)
{
    if (x > 0.55f) x = 0.55f;
    if (x < -0.55f) x = -0.55f;
    return (int16_t)(x * 32767.0f);
}

static esp_err_t capture_source(uint8_t *buffer, size_t required, size_t *received, void *ctx)
{
    (void)ctx;
    if (buffer == NULL || received == NULL || (required % 4u) != 0u) {
        ++callback_bad_buffers;
        if (received != NULL) *received = 0;
        return ESP_ERR_INVALID_SIZE;
    }

    const uint32_t start_cycles = esp_cpu_get_cycle_count();
    const int64_t start_us = esp_timer_get_time();
    if (last_callback_end_us == 0 || start_us - last_callback_end_us > 25000) {
        frame_cursor = 0;
        for (unsigned i = 0; i < VOICE_COUNT; ++i) {
            carrier_phase[i] = 0;
            mod_phase[i] = 0;
        }
    }
    const size_t frames = required / 4u;

    for (size_t frame = 0; frame < frames; ++frame, ++frame_cursor) {
        const unsigned chord = (unsigned)((frame_cursor / PHRASE_FRAMES) & 3u);
        const unsigned phrase_pos = (unsigned)(frame_cursor % PHRASE_FRAMES);
        if (phrase_pos == 0u) {
            set_chord(chord);
        }
        float envelope = 1.0f;
        if (phrase_pos < RAMP_FRAMES) {
            envelope = (float)phrase_pos / (float)RAMP_FRAMES;
        } else if (phrase_pos > PHRASE_FRAMES - RAMP_FRAMES) {
            envelope = (float)(PHRASE_FRAMES - phrase_pos) / (float)RAMP_FRAMES;
        }
        float left = 0.0f;
        float right = 0.0f;
        for (unsigned voice = 0; voice < VOICE_COUNT; ++voice) {
            const float modulator = table_sine(mod_phase[voice]);
            const int32_t phase_offset = (int32_t)(modulator * (float)mod_depth_phase[chord]);
            const float sample = table_sine(carrier_phase[voice] + (uint32_t)phase_offset);
            carrier_phase[voice] += carrier_step[voice];
            mod_phase[voice] += mod_step[voice];
            const float voice_sample = sample * envelope * stream_gain;
            left += voice_sample * gain_l[voice];
            right += voice_sample * gain_r[voice];
        }
        const int16_t l = pcm16(left);
        const int16_t r = pcm16(right);
        const size_t offset = frame * 4u;
        buffer[offset] = (uint8_t)(l & 0xff);
        buffer[offset + 1u] = (uint8_t)(((uint16_t)l >> 8) & 0xff);
        buffer[offset + 2u] = (uint8_t)(r & 0xff);
        buffer[offset + 3u] = (uint8_t)(((uint16_t)r >> 8) & 0xff);
    }

    const uint32_t elapsed_cycles = esp_cpu_get_cycle_count() - start_cycles;
    const uint32_t elapsed_us = (uint32_t)(esp_timer_get_time() - start_us);
    last_callback_end_us = esp_timer_get_time();
    ++callback_count;
    if (elapsed_cycles > callback_max_cycles) callback_max_cycles = elapsed_cycles;
    if (elapsed_us > callback_max_us) callback_max_us = elapsed_us;
    if (elapsed_cycles > CALLBACK_BUDGET_CYCLES) ++callback_late_blocks;
    *received = required;
    return ESP_OK;
}

void app_main(void)
{
    synth_init();
    stream_gain = 0.38f / (float)VOICE_COUNT;
    uac_device_config_t config = {
        .output_cb = NULL,
        .input_cb = capture_source,
        .set_mute_cb = NULL,
        .set_volume_cb = NULL,
        .cb_ctx = NULL,
        .spk_itf_num = -1,
        .mic_itf_num = CAPTURE_INTERFACE,
    };
    ESP_ERROR_CHECK(uac_device_init(&config));
}
