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
#ifndef SYN_R3_DIAGNOSTIC_SEQUENCE
#define TABLE_BITS 11u
#define TABLE_SIZE (1u << TABLE_BITS)
#define TABLE_MASK (TABLE_SIZE - 1u)
#define BPM 195u
#define STEP_PHASE_INCREMENT ((uint32_t)(((uint64_t)BPM * 4u * 4294967296ull) / (60ull * SAMPLE_RATE)))
#define PATTERN_STEPS 64u
#define KICK_SWEEP_FRAMES 1900u
#define KICK_DECAY_FRAMES 6000u
#define BASS_DECAY_FRAMES 4300u
#define LEAD_DECAY_FRAMES 5200u
#define SNARE_DECAY_FRAMES 3300u
#define HAT_DECAY_FRAMES 1150u
#define ARC_DECAY_FRAMES 2500u
#define ALARM_GLIDE_FRAMES 2800u
#define ALARM_DECAY_FRAMES 3900u
#define KICK_SWEEP_TABLE 256u
#endif
#define CALLBACK_BUDGET_CYCLES 2400000u

#ifndef SYN_R3_DIAGNOSTIC_SEQUENCE
/* Four bars: Fm, Db, Eb, C7(b9). The C bar turns back into the F minor tonic. */
static const uint8_t bass_roots[4] = {41, 37, 39, 36};
static const uint8_t alarm_b9[4] = {66, 62, 64, 61};
static const uint8_t alarm_resolve[4] = {65, 61, 63, 60};
static const uint8_t lead_notes[4][16] = {
    {65, 0, 68, 0, 72, 0, 75, 68, 77, 0, 75, 0, 72, 68, 70, 0},
    {61, 0, 65, 68, 68, 0, 72, 68, 73, 0, 72, 0, 68, 65, 67, 0},
    {63, 0, 67, 70, 70, 0, 74, 70, 75, 0, 74, 0, 70, 67, 68, 0},
    {60, 0, 64, 67, 70, 0, 73, 70, 72, 0, 70, 67, 73, 71, 64, 0},
};
static const float pan_l[4] = {0.76f, 0.56f, 0.66f, 0.58f};
static const float pan_r[4] = {0.56f, 0.76f, 0.58f, 0.66f};

static float sine_table[TABLE_SIZE];
static float frequencies[128];
static uint32_t kick_sweep_step[KICK_SWEEP_TABLE];

static uint32_t tick_phase;
static uint32_t step_index;
static bool step_initialized;
static unsigned current_chord;

static uint32_t kick_phase;
static uint32_t kick_age;

static uint32_t bass_phase_a;
static uint32_t bass_phase_b;
static uint32_t bass_phase_oct;
static uint32_t sub_phase;
static uint32_t bass_step_a;
static uint32_t bass_step_b;
static uint32_t bass_step_oct;
static uint32_t sub_step;
static uint32_t bass_age;
static uint32_t lead_phase;
static uint32_t lead_step;
static uint32_t lead_age;
static uint32_t snare_phase;
static uint32_t snare_step;
static uint32_t snare_age;
static uint32_t hat_age;
static uint32_t arc_phase_a;
static uint32_t arc_phase_b;
static uint32_t arc_step_a;
static uint32_t arc_step_b;
static uint32_t arc_age;
static uint32_t alarm_phase;
static uint32_t alarm_start_step;
static uint32_t alarm_end_step;
static uint32_t alarm_age;
static uint32_t noise_state;
static uint32_t lfo_phase;
static uint32_t lfo_step;
#endif
static int64_t last_callback_end_us;

#ifdef SYN_R3_DIAGNOSTIC_SEQUENCE
static uint32_t diagnostic_frame_index;

static uint8_t diagnostic_crc8(uint32_t sequence)
{
    uint8_t crc = 0xa7u;
    for (unsigned byte_index = 0; byte_index < 3u; ++byte_index) {
        crc ^= (uint8_t)(sequence >> (byte_index * 8u));
        for (unsigned bit = 0; bit < 8u; ++bit) {
            crc = (crc & 0x80u) != 0u ? (uint8_t)((crc << 1u) ^ 0x07u) : (uint8_t)(crc << 1u);
        }
    }
    return crc;
}
#endif

static volatile uint32_t callback_count;
static volatile uint32_t callback_max_cycles;
static volatile uint32_t callback_max_us;
static volatile uint32_t callback_late_blocks;
static volatile uint32_t callback_bad_buffers;

#ifndef SYN_R3_DIAGNOSTIC_SEQUENCE
static uint32_t phase_step(float hz)
{
    const double scaled = ((double)hz * 4294967296.0) / (double)SAMPLE_RATE;
    return (uint32_t)(scaled + 0.5);
}

static void set_chord(unsigned chord)
{
    const float root_hz = frequencies[bass_roots[chord]];
    bass_step_a = phase_step(root_hz);
    bass_step_b = phase_step(root_hz * 1.0058f);
    bass_step_oct = phase_step(root_hz * 2.0f);
    sub_step = phase_step(frequencies[bass_roots[chord] - 12u]);
    arc_step_a = phase_step(frequencies[bass_roots[chord] + 36u]);
    arc_step_b = phase_step(frequencies[bass_roots[chord] + 42u]);
    alarm_start_step = phase_step(frequencies[alarm_b9[chord]]);
    alarm_end_step = phase_step(frequencies[alarm_resolve[chord]]);
    current_chord = chord;
}

static void synth_init(void)
{
    for (unsigned i = 0; i < TABLE_SIZE; ++i) {
        sine_table[i] = sinf((float)(6.2831853071795864769 * i / TABLE_SIZE));
    }
    for (unsigned n = 0; n < 128; ++n) {
        frequencies[n] = 440.0f * powf(2.0f, ((float)n - 69.0f) / 12.0f);
    }
    for (unsigned i = 0; i < KICK_SWEEP_TABLE; ++i) {
        const float t = (float)i / (float)(KICK_SWEEP_TABLE - 1u);
        kick_sweep_step[i] = phase_step(154.0f - 109.0f * t);
    }
    lfo_step = phase_step(0.39f);
    snare_step = phase_step(188.0f);
    set_chord(0);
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

static inline float rough_saw(uint32_t phase)
{
    return (float)(phase >> 17) * (1.0f / 16384.0f) - 1.0f;
}

static inline uint32_t next_noise(void)
{
    uint32_t x = noise_state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    noise_state = x;
    return x;
}

static void trigger_step(unsigned chord, unsigned in_bar)
{
    if (chord != current_chord) {
        set_chord(chord);
    }

    /* Four-to-the-floor, with an extra sixteenth pickup every other bar. */
    if ((in_bar & 3u) == 0u || (in_bar == 15u && (chord & 1u) == 0u)) {
        kick_age = 0;
        kick_phase = 0;
    }
    if ((in_bar & 1u) == 0u) {
        bass_age = 0;
    }
    if (in_bar == 4u || in_bar == 12u) {
        snare_age = 0;
        snare_phase = 0;
    }
    if (in_bar == 2u || in_bar == 6u || in_bar == 10u || in_bar == 14u) {
        hat_age = 0;
    }
    if (in_bar == 7u || in_bar == 15u) {
        arc_age = 0;
        arc_phase_a = 0;
        arc_phase_b = 0;
    }
    if (in_bar == 15u) {
        alarm_age = 0;
        alarm_phase = 0;
    }
    if (lead_notes[chord][in_bar] != 0u) {
        lead_age = 0;
        lead_phase = 0;
        lead_step = phase_step(frequencies[lead_notes[chord][in_bar]]);
    }
}

static inline float bounded_output(float x)
{
    if (x > 0.88f) x = 0.88f;
    if (x < -0.88f) x = -0.88f;
    return x;
}

static inline int16_t pcm16(float x)
{
    x = bounded_output(x);
    return (int16_t)(x * 32767.0f);
}

static inline float distort_and_crush(float x)
{
    /* Zaag-style hard drive followed by a deliberate 6-bit amplitude crush. */
    float driven = x * 5.2f;
    if (driven > 1.0f) driven = 1.0f;
    if (driven < -1.0f) driven = -1.0f;
    const int32_t quantized = (int32_t)(driven * 31.0f);
    return (float)quantized * (1.0f / 31.0f);
}
#endif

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
#ifndef SYN_R3_DIAGNOSTIC_SEQUENCE
    if (last_callback_end_us == 0 || start_us - last_callback_end_us > 25000) {
        tick_phase = 0;
        step_index = 0;
        step_initialized = false;
        kick_phase = kick_age = bass_phase_a = bass_phase_b = bass_phase_oct = sub_phase = 0;
        lead_phase = lead_age = snare_phase = snare_age = hat_age = 0;
        arc_phase_a = arc_phase_b = arc_age = alarm_phase = alarm_age = lfo_phase = 0;
        noise_state = 0xa341316cu;
        set_chord(0);
    }
#endif

    const size_t frames = required / 4u;
#ifdef SYN_R3_DIAGNOSTIC_SEQUENCE
    for (size_t frame = 0; frame < frames; ++frame) {
        const uint32_t sequence = diagnostic_frame_index & 0x00ffffffu;
        const uint32_t word = sequence | ((uint32_t)diagnostic_crc8(sequence) << 24u);
        const int16_t left = (int16_t)(uint16_t)word;
        const int16_t right = (int16_t)(uint16_t)(word >> 16u);
        const size_t offset = frame * 4u;
        buffer[offset] = (uint8_t)((uint16_t)left & 0xffu);
        buffer[offset + 1u] = (uint8_t)(((uint16_t)left >> 8u) & 0xffu);
        buffer[offset + 2u] = (uint8_t)((uint16_t)right & 0xffu);
        buffer[offset + 3u] = (uint8_t)(((uint16_t)right >> 8u) & 0xffu);
        diagnostic_frame_index = (diagnostic_frame_index + 1u) & 0x00ffffffu;
    }
#else
    for (size_t frame = 0; frame < frames; ++frame) {
        if (!step_initialized) {
            trigger_step(0u, 0u);
            step_initialized = true;
        }

        const unsigned chord = step_index / 16u;
        if (chord != current_chord) {
            set_chord(chord);
        }

        float kick = 0.0f;
        if (kick_age < KICK_DECAY_FRAMES) {
            uint32_t sweep_index = (kick_age * (KICK_SWEEP_TABLE - 1u)) / KICK_SWEEP_FRAMES;
            if (sweep_index >= KICK_SWEEP_TABLE) sweep_index = KICK_SWEEP_TABLE - 1u;
            const float env = 1.0f - (float)kick_age / (float)KICK_DECAY_FRAMES;
            const float kick_tone = table_sine(kick_phase);
            const float click = kick_age < 200u ? (((float)((next_noise() >> 17) & 0x7fffu) / 16383.5f) - 1.0f) : 0.0f;
            kick = (kick_tone * 0.93f + click * 0.28f) * env * env;
            kick_phase += kick_sweep_step[sweep_index];
            ++kick_age;
        }

        float bass = 0.0f;
        if (bass_age < BASS_DECAY_FRAMES) {
            float env = 1.0f - (float)bass_age / (float)BASS_DECAY_FRAMES;
            env *= env;
            const float stack = 0.43f * rough_saw(bass_phase_a) +
                                0.36f * rough_saw(bass_phase_b) +
                                0.21f * rough_saw(bass_phase_oct);
            bass = stack * env * 0.68f + table_sine(sub_phase) * env * 0.19f;
            ++bass_age;
        }
        bass_phase_a += bass_step_a;
        bass_phase_b += bass_step_b;
        bass_phase_oct += bass_step_oct;
        sub_phase += sub_step;

        float lead = 0.0f;
        if (lead_age < LEAD_DECAY_FRAMES && lead_step != 0u) {
            float env = 1.0f - (float)lead_age / (float)LEAD_DECAY_FRAMES;
            env *= env;
            const float note = 0.68f * rough_saw(lead_phase) + 0.32f * table_sine(lead_phase);
            lead = note * env * 0.43f;
            lead_phase += lead_step;
            ++lead_age;
        }

        float snare = 0.0f;
        if (snare_age < SNARE_DECAY_FRAMES) {
            const float env = 1.0f - (float)snare_age / (float)SNARE_DECAY_FRAMES;
            const float white = ((float)((next_noise() >> 17) & 0x7fffu) / 16383.5f) - 1.0f;
            snare = (white * 0.72f + table_sine(snare_phase) * 0.28f) * env * 0.46f;
            snare_phase += snare_step;
            ++snare_age;
        }

        float hat = 0.0f;
        if (hat_age < HAT_DECAY_FRAMES) {
            const float env = 1.0f - (float)hat_age / (float)HAT_DECAY_FRAMES;
            const float white = ((float)((next_noise() >> 17) & 0x7fffu) / 16383.5f) - 1.0f;
            hat = white * env * 0.085f;
            ++hat_age;
        }

        float arc = 0.0f;
        if (arc_age < ARC_DECAY_FRAMES) {
            const float env = 1.0f - (float)arc_age / (float)ARC_DECAY_FRAMES;
            const float hash = ((float)((next_noise() >> 17) & 0x7fffu) / 16383.5f) - 1.0f;
            const float screech = 0.56f * rough_saw(arc_phase_a) +
                                  0.29f * table_sine(arc_phase_b) +
                                  0.15f * hash;
            arc = screech * env * 0.48f;
            arc_phase_a += arc_step_a;
            arc_phase_b += arc_step_b;
            ++arc_age;
        }

        float alarm = 0.0f;
        if (alarm_age < ALARM_DECAY_FRAMES) {
            const float glide = (float)alarm_age / (float)ALARM_GLIDE_FRAMES;
            const float amount = glide < 1.0f ? glide : 1.0f;
            const int32_t diff = (int32_t)(alarm_end_step - alarm_start_step);
            const uint32_t current_step = (uint32_t)((int64_t)(uint64_t)alarm_start_step + (int64_t)((float)diff * amount));
            const float env = 1.0f - (float)alarm_age / (float)ALARM_DECAY_FRAMES;
            alarm = (table_sine(alarm_phase) + 0.19f * rough_saw(alarm_phase * 2u)) * env * 0.23f;
            alarm_phase += current_step;
            ++alarm_age;
        }

        const float wobble = table_sine(lfo_phase);
        lfo_phase += lfo_step;
        const float center = kick * 0.78f + bass + snare + hat + alarm + arc;
        const float left_mix = distort_and_crush(center + lead * pan_l[current_chord] + wobble * 0.012f);
        const float right_mix = distort_and_crush(center + lead * pan_r[current_chord] - wobble * 0.012f);
        const int16_t l = pcm16(left_mix * 0.84f);
        const int16_t r = pcm16(right_mix * 0.84f);
        const size_t offset = frame * 4u;
        buffer[offset] = (uint8_t)(l & 0xff);
        buffer[offset + 1u] = (uint8_t)(((uint16_t)l >> 8) & 0xff);
        buffer[offset + 2u] = (uint8_t)(r & 0xff);
        buffer[offset + 3u] = (uint8_t)(((uint16_t)r >> 8) & 0xff);

        const uint32_t prior_phase = tick_phase;
        tick_phase += STEP_PHASE_INCREMENT;
        if (tick_phase < prior_phase) {
            step_index = (step_index + 1u) & (PATTERN_STEPS - 1u);
            trigger_step(step_index / 16u, step_index & 15u);
        }
    }
#endif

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
#ifndef SYN_R3_DIAGNOSTIC_SEQUENCE
    synth_init();
    noise_state = 0xa341316cu;
#endif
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
