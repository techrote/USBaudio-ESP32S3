/* SYN-03B String Field. Original implementation for this repository.
 * A fractional-delay, passive one-loop string model. There is no shared voice
 * engine or runtime dependency. A convex two-tap loop filter models losses.
 * The fractional coefficient solves its fundamental phase exactly, rather than
 * assuming the interpolator's phase delay equals its coefficient. */
#include "synth.h"

#include <math.h>
#include <string.h>

#define STRING_DELAY 2048u
#define STRING_MASK (STRING_DELAY - 1u)
#define TAU_F 6.2831853071795864769f
#define PRESET_COUNT 5u

typedef struct {
    const char *name;
    float t60, damping, pick, noise, body, release_seconds;
    uint8_t octave, step_density;
} StringPreset;

static const StringPreset presets[PRESET_COUNT] = {
    {"Nylon Courtyard", 3.8f, 0.46f, 0.24f, 0.12f, 0.36f, 0.22f, 0u, 2u},
    {"Steel Constellation", 6.5f, 0.15f, 0.13f, 0.32f, 0.12f, 0.40f, 12u, 1u},
    {"Muted Cedar", 1.0f, 0.58f, 0.37f, 0.10f, 0.52f, 0.055f, 0u, 1u},
    {"Glass Wire", 4.6f, 0.08f, 0.09f, 0.06f, 0.05f, 0.30f, 12u, 2u},
    {"Low Harp", 7.0f, 0.30f, 0.31f, 0.08f, 0.50f, 0.55f, 0u, 3u}
};

typedef struct {
    float delay[STRING_DELAY];
    float fraction, loss, damping, previous, lowpass;
    float amplitude, release_factor, attack, attack_step;
    float pan_l, pan_r, last_l, last_r, tail_l, tail_r, energy;
    uint32_t write, integer_delay, life, tail_left;
    uint64_t order;
    uint8_t note, active, released, pending_release;
} StringVoice;

typedef struct {
    StringVoice voices[STRING_FIELD_VOICES];
    uint32_t rng, initial_seed;
    uint64_t order, demo_step;
    uint32_t demo_countdown;
    unsigned preset;
    float gain, gain_target, brightness, decay_scale;
    uint8_t sustain, integer_only, demo_running;
} StringState;

static StringState state;

static uint32_t random_u32(void)
{
    uint32_t x = state.rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    state.rng = x;
    return x;
}

static float noise_sample(void)
{
    return (float)(random_u32() >> 8) * (2.0f / 16777215.0f) - 1.0f;
}

static float note_frequency(uint8_t note)
{
    return 440.0f * exp2f(((float)note - 69.0f) / 12.0f);
}

static void silence_voices(void)
{
    memset(state.voices, 0, sizeof(state.voices));
    state.order = 0;
}

void synth_init(uint32_t seed)
{
    memset(&state, 0, sizeof(state));
    state.initial_seed = seed == 0u ? 0x6d2b79f5u : seed;
    state.rng = state.initial_seed;
    state.gain = state.gain_target = 0.82f;
    state.decay_scale = 1.0f;
}

unsigned synth_preset_count(void) { return PRESET_COUNT; }

const char *synth_preset_name(unsigned preset)
{
    return preset < PRESET_COUNT ? presets[preset].name : "Invalid preset";
}

void synth_set_preset(unsigned preset)
{
    if (preset >= PRESET_COUNT) return;
    silence_voices();
    state.preset = preset;
    state.demo_step = 0u;
    state.demo_countdown = 0u;
    state.rng = state.initial_seed;
    state.sustain = 0u;
    state.brightness = 0.0f;
    state.decay_scale = 1.0f;
    state.integer_only = 0u;
}

static StringVoice *choose_voice(void)
{
    StringVoice *oldest = &state.voices[0];
    StringVoice *released = NULL;
    for (unsigned i = 0; i < STRING_FIELD_VOICES; ++i) {
        StringVoice *v = &state.voices[i];
        if (!v->active) return v;
        if (v->order < oldest->order) oldest = v;
        if (v->released && (released == NULL || v->amplitude < released->amplitude)) released = v;
    }
    return released != NULL ? released : oldest;
}

void synth_note_on(uint8_t note, uint8_t velocity)
{
    if (note < STRING_FIELD_MIN_NOTE || note > STRING_FIELD_MAX_NOTE || velocity > 127u) return;
    if (velocity == 0u) { synth_note_off(note); return; }
    const StringPreset *p = &presets[state.preset];
    StringVoice *v = choose_voice();
    const float tail_l = v->active ? v->last_l : 0.0f;
    const float tail_r = v->active ? v->last_r : 0.0f;
    memset(v, 0, sizeof(*v));
    v->tail_l = tail_l;
    v->tail_r = tail_r;
    v->tail_left = tail_l == 0.0f && tail_r == 0.0f ? 0u : 96u;
    v->note = note;
    v->active = 1u;
    v->order = ++state.order;
    const float frequency = note_frequency(note);
    const float omega = TAU_F * frequency / (float)SYNTH_SAMPLE_RATE;
    const float period = (float)SYNTH_SAMPLE_RATE / frequency;
    float damping = p->damping - state.brightness * 0.10f;
    if (damping < 0.02f) damping = 0.02f;
    if (damping > 0.72f) damping = 0.72f;
    v->damping = damping;
    const float filter_phase_delay = atan2f(damping * sinf(omega),
                                          1.0f - damping + damping * cosf(omega)) / omega;
    const float delay = period - filter_phase_delay;
    if (state.integer_only) {
        v->integer_delay = (uint32_t)floorf(delay + 0.5f);
        v->fraction = 0.0f;
    } else {
        v->integer_delay = (uint32_t)floorf(delay);
        const float fractional_phase = delay - (float)v->integer_delay;
        const float a = sinf(omega * fractional_phase);
        const float b = sinf(omega * (1.0f - fractional_phase));
        v->fraction = a / (a + b);
    }
    /* All supported pitches fit; retain a defensive bound if the range changes. */
    if (v->integer_delay < 2u) v->integer_delay = 2u;
    if (v->integer_delay > STRING_DELAY - 2u) v->integer_delay = STRING_DELAY - 2u;
    v->loss = expf(-6.90775527898f / (p->t60 * state.decay_scale * frequency));
    v->amplitude = (float)velocity / 127.0f;
    v->release_factor = expf(-1.0f / (p->release_seconds * (float)SYNTH_SAMPLE_RATE));
    v->attack_step = 1.0f / 32.0f;
    const float position = 0.12f + 0.76f * (float)((note * 7u + (unsigned)v->order) % 17u) / 16.0f;
    v->pan_l = sqrtf(1.0f - position);
    v->pan_r = sqrtf(position);
    /* Triangle displacement plus a bounded noisy pick. The complete initial
     * read window is initialized, including the fractional neighbor. */
    const uint32_t n = v->integer_delay;
    for (uint32_t i = 0; i <= n + 1u; ++i) {
        const uint32_t location = (STRING_DELAY - n - 1u + i) & STRING_MASK;
        const float x = (float)((i + n - 1u) % n) / (float)n;
        const float triangle = x < p->pick ? x / p->pick : (1.0f - x) / (1.0f - p->pick);
        v->delay[location] = (1.0f - p->noise) * (2.0f * triangle - 1.0f) + p->noise * noise_sample();
    }
    v->energy = 0.1f;
}

void synth_note_off(uint8_t note)
{
    if (note > 127u) return;
    for (unsigned i = 0; i < STRING_FIELD_VOICES; ++i) {
        StringVoice *v = &state.voices[i];
        if (v->active && v->note == note) {
            if (state.sustain) v->pending_release = 1u;
            else v->released = 1u;
        }
    }
}

void synth_panic(void)
{
    silence_voices();
    state.sustain = 0u;
    state.demo_running = 0u;
}

void synth_control(uint8_t cc, uint8_t value)
{
    if (cc > 127u || value > 127u) return;
    if (cc == 7u) state.gain_target = (float)value / 127.0f;
    else if (cc == 74u) state.brightness = ((float)value - 64.0f) / 64.0f;
    else if (cc == 71u) state.decay_scale = 0.25f + 1.75f * (float)value / 127.0f;
    else if (cc == 80u) state.integer_only = value >= 64u;
    else if (cc == 64u) {
        state.sustain = value >= 64u;
        if (!state.sustain) {
            for (unsigned i = 0; i < STRING_FIELD_VOICES; ++i) {
                if (state.voices[i].pending_release) state.voices[i].released = 1u;
                state.voices[i].pending_release = 0u;
            }
        }
    } else if (cc == 120u) synth_panic();
    else if (cc == 123u) {
        state.demo_running = 0u;
        for (unsigned i = 0; i < STRING_FIELD_VOICES; ++i) state.voices[i].released = 1u;
    }
}

static void render_frame(float *left, float *right)
{
    float l = 0.0f, r = 0.0f;
    const StringPreset *p = &presets[state.preset];
    state.gain += (state.gain_target - state.gain) * (1.0f / 960.0f);
    for (unsigned i = 0; i < STRING_FIELD_VOICES; ++i) {
        StringVoice *v = &state.voices[i];
        if (!v->active) continue;
        const uint32_t read = (v->write - v->integer_delay) & STRING_MASK;
        const float y = (1.0f - v->fraction) * v->delay[read]
                        + v->fraction * v->delay[(read - 1u) & STRING_MASK];
        const float filtered = (1.0f - v->damping) * y + v->damping * v->previous;
        v->previous = y;
        v->delay[v->write] = v->loss * filtered;
        v->write = (v->write + 1u) & STRING_MASK;
        v->lowpass += 0.075f * (y - v->lowpass);
        if (v->attack < 1.0f) {
            v->attack += v->attack_step;
            if (v->attack > 1.0f) v->attack = 1.0f;
        }
        if (v->released) v->amplitude *= v->release_factor;
        const float body = (1.0f - p->body) * y + p->body * v->lowpass;
        const float sample = body * v->amplitude * v->attack;
        float vl = sample * v->pan_l, vr = sample * v->pan_r;
        if (v->tail_left != 0u) {
            const float fade = (float)v->tail_left / 96.0f;
            vl = vl * (1.0f - fade) + v->tail_l * fade;
            vr = vr * (1.0f - fade) + v->tail_r * fade;
            --v->tail_left;
        }
        v->energy += 0.0005f * (y * y - v->energy);
        ++v->life;
        if ((v->amplitude < 0.000001f || (v->life > 48000u && v->energy < 1.0e-11f)) && v->tail_left == 0u) {
            v->active = 0u;
            vl = vr = 0.0f;
        }
        v->last_l = vl;
        v->last_r = vr;
        l += vl;
        r += vr;
    }
    /* Passive convex feedback + bounded excitation gives |voice| <= 1.
     * Stereo replacement tails use a convex crossfade, so repeated retriggers
     * cannot recursively amplify them. Six voices, scale .06: |output| <= .36.
     * No nonlinear output limiter is needed to conceal a growing loop. */
    *left = l * 0.06f * state.gain;
    *right = r * 0.06f * state.gain;
}

void synth_render(float *interleaved_stereo, size_t frames)
{
    if (interleaved_stereo == NULL) return;
    for (size_t i = 0; i < frames; ++i) render_frame(&interleaved_stereo[2u * i], &interleaved_stereo[2u * i + 1u]);
}

void synth_demo_reset(uint32_t seed)
{
    const unsigned preset = state.preset;
    synth_init(seed);
    synth_set_preset(preset);
    state.demo_running = 1u;
}

static void demo_event(void)
{
    static const uint8_t roots[8] = {48u, 53u, 45u, 55u, 48u, 52u, 53u, 55u};
    static const uint8_t melody[16] = {0u, 7u, 12u, 16u, 7u, 12u, 19u, 16u, 12u, 7u, 4u, 7u, 16u, 12u, 7u, 4u};
    const uint64_t step = state.demo_step++;
    const unsigned bar = (unsigned)((step / 16u) % 8u);
    const unsigned beat = (unsigned)(step % 16u);
    const StringPreset *p = &presets[state.preset];
    const uint8_t root = roots[bar];
    if (beat == 0u) {
        for (unsigned i = 0; i < STRING_FIELD_VOICES; ++i) state.voices[i].released = 1u;
        synth_note_on((uint8_t)(root - 12u), 100u);
        synth_note_on((uint8_t)(root + 7u), 66u);
    }
    if (beat % p->step_density == 0u) {
        const uint8_t note = (uint8_t)(root + melody[beat] + p->octave);
        synth_note_on(note, (uint8_t)(64u + ((beat * 11u + bar * 7u) % 43u)));
    }
    if (beat == 14u) synth_note_off((uint8_t)(root - 12u));
}

void synth_demo_render(float *interleaved_stereo, size_t frames)
{
    if (interleaved_stereo == NULL) return;
    for (size_t i = 0; i < frames; ++i) {
        if (state.demo_running) {
            if (state.demo_countdown == 0u) {
                demo_event();
                state.demo_countdown = 5999u;
            } else --state.demo_countdown;
        }
        render_frame(&interleaved_stereo[2u * i], &interleaved_stereo[2u * i + 1u]);
    }
}

size_t synth_state_bytes(void) { return sizeof(state); }

unsigned synth_active_voices(void)
{
    unsigned result = 0;
    for (unsigned i = 0; i < STRING_FIELD_VOICES; ++i) result += state.voices[i].active != 0u;
    return result;
}
