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
#define CAPTURE_INTERFACE 1
#define TABLE_BITS 11u
#define TABLE_SIZE (1u << TABLE_BITS)
#define TABLE_MASK (TABLE_SIZE - 1u)
#define STEP_FRAMES (SAMPLE_RATE / 4u)
#define CHORD_FRAMES (STEP_FRAMES * 8u)
#define CYCLE_FRAMES (CHORD_FRAMES * 4u)
#define PLUCK_ATTACK_FRAMES 96u
#define CALLBACK_BUDGET_CYCLES 2400000u

/* Cm(add9), Abmaj7, Fm9, G7(b9): a minor-key loop with an audible, resolved alarm. */
static const uint8_t pluck_notes[4][8] = {
    {48, 55, 62, 63, 67, 70, 65, 74},
    {56, 63, 70, 72, 67, 75, 72, 70},
    {53, 60, 67, 68, 72, 75, 67, 72},
    {55, 62, 65, 71, 68, 74, 71, 67},
};
static const uint8_t bass_roots[4] = {36, 32, 29, 31};
static const uint8_t alarm_b9[4] = {49, 57, 54, 56};
static const uint8_t alarm_resolve[4] = {48, 56, 53, 55};
static const uint16_t pluck_decay_frames[8] = {7200, 8160, 9120, 7680, 10080, 8640, 10560, 8160};
static const float pan_l[4] = {0.78f, 0.54f, 0.67f, 0.55f};
static const float pan_r[4] = {0.54f, 0.78f, 0.55f, 0.67f};

static float sine_table[TABLE_SIZE];
static float frequencies[128];
static uint32_t pluck_phase;
static uint32_t pluck_step;
static uint32_t bass_phase;
static uint32_t bass_step;
static uint32_t fifth_phase;
static uint32_t fifth_step;
static uint32_t alarm_phase;
static uint32_t alarm_start_step;
static uint32_t alarm_end_step;
static uint32_t bell_phase;
static uint32_t bell_step;
static uint32_t lfo_phase;
static uint32_t lfo_step;
static uint32_t noise_state;
static float glitch_hold;
static uint64_t frame_cursor;
static int64_t last_callback_end_us;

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
    bass_step = phase_step(frequencies[bass_roots[0]]);
    fifth_step = phase_step(frequencies[bass_roots[0] + 7u]);
    alarm_start_step = phase_step(frequencies[alarm_b9[0]]);
    alarm_end_step = phase_step(frequencies[alarm_resolve[0]]);
    bell_step = phase_step(frequencies[bass_roots[0] + 31u]);
    lfo_step = phase_step(0.73f);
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
    bass_step = phase_step(frequencies[bass_roots[chord]]);
    fifth_step = phase_step(frequencies[bass_roots[chord] + 7u]);
    alarm_start_step = phase_step(frequencies[alarm_b9[chord]]);
    alarm_end_step = phase_step(frequencies[alarm_resolve[chord]]);
    bell_step = phase_step(frequencies[bass_roots[chord] + 31u]);
}

static inline int16_t pcm16(float x)
{
    /* The mix is deliberately kept below full scale; this is only a final guard. */
    if (x > 0.55f) x = 0.55f;
    if (x < -0.55f) x = -0.55f;
    return (int16_t)(x * 32767.0f);
}

static inline uint32_t next_noise(void)
{
    /* A deterministic xorshift source used only for very short glitch bursts. */
    uint32_t x = noise_state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    noise_state = x;
    return x;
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
        pluck_phase = bass_phase = fifth_phase = alarm_phase = bell_phase = lfo_phase = 0;
        noise_state = 0x6d2b79f5u;
        glitch_hold = 0.0f;
        set_chord(0);
    }

    const size_t frames = required / 4u;
    for (size_t frame = 0; frame < frames; ++frame, ++frame_cursor) {
        const unsigned chord = (unsigned)((frame_cursor / CHORD_FRAMES) & 3u);
        const unsigned chord_pos = (unsigned)(frame_cursor % CHORD_FRAMES);
        const unsigned step = chord_pos / STEP_FRAMES;
        const unsigned step_pos = chord_pos % STEP_FRAMES;
        const unsigned cycle_pos = (unsigned)(frame_cursor % CYCLE_FRAMES);
        if (cycle_pos == 0u || chord_pos == 0u) {
            set_chord(chord);
        }
        if (step_pos == 0u) {
            pluck_step = phase_step(frequencies[pluck_notes[chord][step]]);
            pluck_phase = 0;
            if (step == 3u) {
                alarm_phase = 0;
            }
        }

        float attack = (float)step_pos / (float)PLUCK_ATTACK_FRAMES;
        if (attack > 1.0f) attack = 1.0f;
        float decay = 1.0f - (float)step_pos / (float)pluck_decay_frames[step];
        if (decay < 0.0f) decay = 0.0f;
        const float pluck_env = attack * decay * decay;

        const float fundamental = table_sine(pluck_phase);
        const float second = table_sine(pluck_phase * 2u + 0x15555555u);
        const float third = table_sine(pluck_phase * 3u);
        const float pluck = (fundamental + 0.24f * second + 0.09f * third) * pluck_env * 0.31f;
        pluck_phase += pluck_step;

        const float slow_wobble = table_sine(lfo_phase);
        const float bass = table_sine(bass_phase) * (0.052f + 0.004f * slow_wobble);
        const float fifth = table_sine(fifth_phase) * 0.018f;
        bass_phase += bass_step;
        fifth_phase += fifth_step;
        lfo_phase += lfo_step;

        float alarm = 0.0f;
        if (step == 3u && step_pos < 7200u) {
            const float glide = (float)step_pos / 4800.0f;
            const float bend = glide < 1.0f ? glide : 1.0f;
            const float ramp = step_pos < 144u ? (float)step_pos / 144.0f : 1.0f;
            const float tail = 1.0f - (float)step_pos / 7200.0f;
            const int64_t diff = (int64_t)(uint64_t)alarm_end_step - (int64_t)(uint64_t)alarm_start_step;
            const uint32_t current_alarm_step = (uint32_t)((int64_t)(uint64_t)alarm_start_step + (int64_t)((float)diff * bend));
            const float alarm_tone = table_sine(alarm_phase) + 0.16f * table_sine(alarm_phase * 2u);
            alarm = alarm_tone * ramp * tail * 0.075f;
            alarm_phase += current_alarm_step;
        }

        /* Tiny metallic partials and quantized static give the patch its appliance fault. */
        float bell = 0.0f;
        if (step == 3u && step_pos < 4800u) {
            const float bell_env = (1.0f - (float)step_pos / 4800.0f);
            bell = table_sine(bell_phase) * bell_env * 0.026f;
            bell_phase += bell_step;
        }
        float glitch = 0.0f;
        if ((step == 1u || step == 5u) && step_pos < 288u) {
            if ((step_pos & 7u) == 0u) {
                const uint32_t held = (next_noise() >> 25) & 0x7fu;
                glitch_hold = ((float)held - 63.5f) * (1.0f / 63.5f);
            }
            const unsigned bit_phase = step_pos & 31u;
            const float window = bit_phase < 12u ? 1.0f : (bit_phase < 20u ? 0.45f : 0.0f);
            glitch = glitch_hold * window * 0.035f;
        }

        const float mono = pluck + bass + fifth + alarm + bell + glitch;
        /* A little asymmetric softening rounds transients without expensive tanh. */
        const float shaped = mono * (1.0f - 0.10f * (mono < 0.0f ? -mono : mono));
        const float left = shaped * pan_l[chord];
        const float right = shaped * pan_r[chord];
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
    noise_state = 0x6d2b79f5u;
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
