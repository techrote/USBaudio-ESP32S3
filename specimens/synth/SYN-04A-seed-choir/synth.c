/* SYN-04A Seed Choir. Original implementation for this repository.
 * A 16-cell periodic cellular population organizes a bounded grain choir.
 * Elementary cellular rules choose candidates; density, metrical accents and
 * a small pitch walk turn them into finite musical events. Each grain uses
 * three recursive quadrature oscillators plus softly coloured breath noise.
 * It has no dependency on the other instruments' oscillators or envelopes. */
#include "synth.h"

#include <math.h>
#include <string.h>

#define TAU_F 6.2831853071795864769f
#define PRESET_COUNT 4u

typedef struct {
    const char *name;
    float ratios[3], weights[3];
    float attack, decay, sustain, release, noise, noise_filter;
    uint32_t grid_frames, gate_frames;
    uint8_t rule, density, scale, register_shift;
} SeedPreset;

static const SeedPreset presets[PRESET_COUNT] = {
    {"Pentatonic Dew", {1.0f, 2.001f, 3.997f}, {0.66f, 0.24f, 0.10f},
     0.0025f, 0.19f, 0.0f, 0.12f, 0.025f, 0.35f, 6000u, 14000u, 90u, 90u, 0u, 12u},
    {"Cellular Choir", {1.0f, 1.006f, 3.0f}, {0.50f, 0.32f, 0.18f},
     0.12f, 0.70f, 0.62f, 0.85f, 0.10f, 0.06f, 12000u, 90000u, 110u, 83u, 1u, 0u},
    {"Dust Loom", {1.0f, 2.731f, 5.123f}, {0.58f, 0.29f, 0.13f},
     0.0008f, 0.050f, 0.0f, 0.035f, 0.34f, 0.58f, 4000u, 6000u, 30u, 110u, 2u, 0u},
    {"Orbital Crickets", {1.0f, 1.013f, 4.371f}, {0.43f, 0.34f, 0.23f},
     0.018f, 0.37f, 0.15f, 0.30f, 0.045f, 0.17f, 8000u, 22000u, 150u, 76u, 0u, 24u}
};

typedef struct {
    float sin_phase[3], cos_phase[3], sin_rotation[3], cos_rotation[3], weights[3];
    float env, attack_step, decay_factor, release_factor, sustain, velocity;
    float noise, pan_l, pan_r, last_l, last_r, tail_l, tail_r;
    uint64_t order;
    uint32_t life, gate_left, tail_left, noise_rng;
    uint8_t note, active, stage, pending_release;
} Grain;

typedef struct {
    Grain grains[SEED_CHOIR_VOICES];
    uint32_t seed, event_rng, phase_rng;
    uint64_t step, order, events;
    uint32_t grid_countdown;
    uint16_t cells;
    unsigned preset;
    float gain, gain_target, brightness, decay_scale, spread;
    uint8_t density, chaos, root, walk, sustain_pedal, demo_running;
} ChoirState;

static ChoirState state;

static uint32_t advance_rng(uint32_t *rng)
{
    uint32_t x = *rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    *rng = x;
    return x;
}

static uint32_t nonzero_seed(uint32_t seed) { return seed == 0u ? 0xa341316cu : seed; }

static float random_bipolar(uint32_t *rng)
{
    return (float)(advance_rng(rng) >> 8) * (2.0f / 16777215.0f) - 1.0f;
}

static void stop_grains(void)
{
    memset(state.grains, 0, sizeof(state.grains));
    state.order = 0u;
}

static void reset_population(void)
{
    state.grid_countdown = 0u;
    state.step = 0u;
    state.events = 0u;
    state.event_rng = nonzero_seed(state.seed ^ 0x9e3779b9u);
    state.phase_rng = nonzero_seed(state.seed ^ 0x243f6a88u);
    state.cells = (uint16_t)(advance_rng(&state.event_rng) | 0x0101u);
    state.walk = 4u;
}

void synth_init(uint32_t seed)
{
    memset(&state, 0, sizeof(state));
    state.seed = nonzero_seed(seed);
    state.gain = state.gain_target = 0.82f;
    state.decay_scale = 1.0f;
    state.spread = 0.88f;
    state.root = 48u;
    state.density = presets[0].density;
    state.chaos = 32u;
    reset_population();
}

unsigned synth_preset_count(void) { return PRESET_COUNT; }

const char *synth_preset_name(unsigned preset)
{
    return preset < PRESET_COUNT ? presets[preset].name : "Invalid preset";
}

void synth_set_preset(unsigned preset)
{
    if (preset >= PRESET_COUNT) return;
    state.preset = preset;
    state.density = presets[preset].density;
    state.chaos = 32u;
    state.brightness = 0.0f;
    state.decay_scale = 1.0f;
    state.sustain_pedal = 0u;
    stop_grains();
    reset_population();
}

static Grain *choose_grain(void)
{
    Grain *oldest = &state.grains[0];
    Grain *quiet = NULL;
    for (unsigned i = 0; i < SEED_CHOIR_VOICES; ++i) {
        Grain *g = &state.grains[i];
        if (!g->active) return g;
        if (g->order < oldest->order) oldest = g;
        if (g->stage == 3u && (quiet == NULL || g->env * g->velocity < quiet->env * quiet->velocity)) quiet = g;
    }
    return quiet != NULL ? quiet : oldest;
}

static void start_grain(uint8_t note, uint8_t velocity, uint32_t gate_frames)
{
    if (note < 24u || note > 108u || velocity == 0u || velocity > 127u) return;
    const SeedPreset *p = &presets[state.preset];
    Grain *g = choose_grain();
    const float tail_l = g->active ? g->last_l : 0.0f;
    const float tail_r = g->active ? g->last_r : 0.0f;
    memset(g, 0, sizeof(*g));
    g->tail_l = tail_l;
    g->tail_r = tail_r;
    g->tail_left = tail_l == 0.0f && tail_r == 0.0f ? 0u : 96u;
    g->note = note;
    g->active = 1u;
    g->order = ++state.order;
    g->gate_left = gate_frames;
    g->noise_rng = nonzero_seed(advance_rng(&state.phase_rng));
    const float frequency = 440.0f * exp2f(((float)note - 69.0f) / 12.0f);
    for (unsigned i = 0; i < 3u; ++i) {
        const float partial = frequency * p->ratios[i];
        /* Fade the highest partial near Nyquist rather than folding it back.
         * This is a partial admission limit, not a general anti-aliasing claim. */
        const float taper = partial <= 18000.0f ? 1.0f : (partial >= 21600.0f ? 0.0f : (21600.0f - partial) / 3600.0f);
        g->weights[i] = p->weights[i] * taper;
        const float angle = TAU_F * fminf(partial, 21600.0f) / (float)SYNTH_SAMPLE_RATE;
        g->sin_rotation[i] = sinf(angle);
        g->cos_rotation[i] = cosf(angle);
        const float phase = random_bipolar(&state.phase_rng) * 3.14159265358979323846f;
        g->sin_phase[i] = sinf(phase);
        g->cos_phase[i] = cosf(phase);
    }
    g->attack_step = 1.0f / (p->attack * (float)SYNTH_SAMPLE_RATE);
    g->decay_factor = expf(-1.0f / (p->decay * state.decay_scale * (float)SYNTH_SAMPLE_RATE));
    g->release_factor = expf(-1.0f / (p->release * state.decay_scale * (float)SYNTH_SAMPLE_RATE));
    g->sustain = p->sustain;
    g->velocity = (float)velocity / 127.0f;
    const float position = 0.5f + 0.45f * state.spread * random_bipolar(&state.phase_rng);
    g->pan_l = sqrtf(1.0f - position);
    g->pan_r = sqrtf(position);
}

void synth_note_on(uint8_t note, uint8_t velocity)
{
    if (velocity == 0u) synth_note_off(note);
    else start_grain(note, velocity, 0u);
}

void synth_note_off(uint8_t note)
{
    if (note > 127u) return;
    for (unsigned i = 0; i < SEED_CHOIR_VOICES; ++i) {
        Grain *g = &state.grains[i];
        if (g->active && g->note == note) {
            if (state.sustain_pedal) g->pending_release = 1u;
            else g->stage = 3u;
        }
    }
}

void synth_panic(void)
{
    stop_grains();
    state.demo_running = 0u;
    state.sustain_pedal = 0u;
}

void synth_control(uint8_t cc, uint8_t value)
{
    if (cc > 127u || value > 127u) return;
    if (cc == 1u) state.chaos = value;
    else if (cc == 7u) state.gain_target = (float)value / 127.0f;
    else if (cc == 10u) state.spread = (float)value / 127.0f;
    else if (cc == 16u) state.root = (uint8_t)(36u + value % 25u);
    else if (cc == 17u) state.density = value;
    else if (cc == 71u) state.decay_scale = 0.30f + 1.70f * (float)value / 127.0f;
    else if (cc == 74u) state.brightness = ((float)value - 64.0f) / 128.0f;
    else if (cc == 64u) {
        state.sustain_pedal = value >= 64u;
        if (!state.sustain_pedal) {
            for (unsigned i = 0; i < SEED_CHOIR_VOICES; ++i) {
                if (state.grains[i].pending_release) state.grains[i].stage = 3u;
                state.grains[i].pending_release = 0u;
            }
        }
    } else if (cc == 120u) synth_panic();
    else if (cc == 123u) {
        state.demo_running = 0u;
        for (unsigned i = 0; i < SEED_CHOIR_VOICES; ++i) state.grains[i].stage = 3u;
    }
}

static void render_frame(float *left, float *right)
{
    float l = 0.0f, r = 0.0f;
    const SeedPreset *p = &presets[state.preset];
    float noise_weight = p->noise + state.brightness * 0.12f;
    if (noise_weight < 0.0f) noise_weight = 0.0f;
    if (noise_weight > 0.5f) noise_weight = 0.5f;
    state.gain += (state.gain_target - state.gain) * (1.0f / 960.0f);
    for (unsigned j = 0; j < SEED_CHOIR_VOICES; ++j) {
        Grain *g = &state.grains[j];
        if (!g->active) continue;
        if (g->gate_left != 0u && --g->gate_left == 0u) g->stage = 3u;
        if (g->stage == 0u) {
            g->env += g->attack_step;
            if (g->env >= 1.0f) { g->env = 1.0f; g->stage = 1u; }
        } else if (g->stage == 1u) {
            g->env = g->sustain + (g->env - g->sustain) * g->decay_factor;
            if (g->sustain > 0.0f && g->env - g->sustain < 0.00001f) g->stage = 2u;
        } else if (g->stage == 3u) g->env *= g->release_factor;
        if (g->env < 0.000001f && g->stage != 0u) {
            if (g->tail_left == 0u) {
                g->active = 0u;
                continue;
            }
            g->env = 0.0f;
        }
        float tonal = 0.0f;
        for (unsigned i = 0; i < 3u; ++i) {
            const float s = g->sin_phase[i] * g->cos_rotation[i] + g->cos_phase[i] * g->sin_rotation[i];
            const float c = g->cos_phase[i] * g->cos_rotation[i] - g->sin_phase[i] * g->sin_rotation[i];
            g->sin_phase[i] = s;
            g->cos_phase[i] = c;
            tonal += s * g->weights[i];
        }
        /* Independent quadrature rotations accumulate float roundoff. Exact
         * radial renormalization every 256 samples bounds that drift. */
        if ((g->life & 255u) == 255u) {
            for (unsigned i = 0; i < 3u; ++i) {
                const float s = g->sin_phase[i], c = g->cos_phase[i];
                const float inverse_radius = 1.0f / sqrtf(s * s + c * c);
                g->sin_phase[i] *= inverse_radius;
                g->cos_phase[i] *= inverse_radius;
            }
        }
        g->noise += p->noise_filter * (random_bipolar(&g->noise_rng) - g->noise);
        const float sample = ((1.0f - noise_weight) * tonal + noise_weight * g->noise) * g->env * g->velocity;
        float vl = sample * g->pan_l, vr = sample * g->pan_r;
        if (g->tail_left != 0u) {
            const float fade = (float)g->tail_left / 96.0f;
            vl = vl * (1.0f - fade) + g->tail_l * fade;
            vr = vr * (1.0f - fade) + g->tail_r * fade;
            --g->tail_left;
        }
        g->last_l = vl;
        g->last_r = vr;
        l += vl;
        r += vr;
        ++g->life;
    }
    /* At most eight grains, each normalized to <=1 (apart from tiny bounded
     * rotation roundoff). Convex stereo replacement fades cannot accumulate
     * old tails even under one-frame retriggers: conservative peak < .321. */
    *left = l * 0.04f * state.gain;
    *right = r * 0.04f * state.gain;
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

static void evolve_cells(void)
{
    const uint8_t rule = presets[state.preset].rule;
    uint16_t next = 0u;
    for (unsigned i = 0; i < 16u; ++i) {
        const unsigned left = (state.cells >> ((i + 15u) & 15u)) & 1u;
        const unsigned middle = (state.cells >> i) & 1u;
        const unsigned right = (state.cells >> ((i + 1u) & 15u)) & 1u;
        const unsigned neighborhood = (left << 2u) | (middle << 1u) | right;
        next = (uint16_t)(next | (uint16_t)(((rule >> neighborhood) & 1u) << i));
    }
    /* A bounded deterministic disturbance avoids an absorbing empty lattice. */
    const uint32_t r = advance_rng(&state.event_rng);
    if ((r & 127u) < state.chaos || next == 0u) next = (uint16_t)(next ^ (uint16_t)(1u << ((r >> 8u) & 15u)));
    state.cells = next;
}

static void generation_step(void)
{
    static const uint8_t scales[3][7] = {
        {0u, 2u, 4u, 7u, 9u, 12u, 14u},
        {0u, 2u, 3u, 5u, 7u, 10u, 12u},
        {0u, 3u, 5u, 6u, 7u, 10u, 12u}
    };
    static const uint8_t progression[8] = {0u, 0u, 5u, 5u, 9u, 9u, 7u, 7u};
    const SeedPreset *p = &presets[state.preset];
    const unsigned cell = (unsigned)(state.step & 15u);
    if (cell == 0u && state.step != 0u) evolve_cells();
    const uint32_t r = advance_rng(&state.event_rng);
    const unsigned occupied = (state.cells >> cell) & 1u;
    const unsigned accent = cell % 4u == 0u;
    const unsigned chance = (r >> 16u) & 127u;
    const uint8_t root = (uint8_t)(state.root + progression[(state.step / 32u) & 7u]);
    /* Density zero is exact silence, including metrical accents. No step can
     * emit more than two events; the second is a restrained low anchor. */
    if (state.density != 0u && chance < state.density && (occupied || accent)) {
        const int direction = ((r >> 5u) & 1u) != 0u ? 1 : -1;
        int walk = (int)state.walk + direction;
        if ((r & 127u) < state.chaos) walk += direction;
        if (walk < 0) walk = -walk;
        if (walk > 6) walk = 12 - walk;
        state.walk = (uint8_t)walk;
        uint8_t note = (uint8_t)(root + scales[p->scale][state.walk] + p->register_shift);
        if (note > 108u) note = (uint8_t)(note - 12u);
        const uint8_t velocity = (uint8_t)(accent ? 92u + ((r >> 24u) & 15u) : 56u + ((r >> 24u) & 31u));
        start_grain(note, velocity, p->gate_frames);
        ++state.events;
        if (cell == 0u && state.density >= 40u) {
            start_grain((uint8_t)(root - 12u), 74u, p->gate_frames + p->gate_frames / 2u);
            ++state.events;
        }
    }
    ++state.step;
}

void synth_demo_render(float *interleaved_stereo, size_t frames)
{
    if (interleaved_stereo == NULL) return;
    const uint32_t grid = presets[state.preset].grid_frames;
    for (size_t i = 0; i < frames; ++i) {
        if (state.demo_running) {
            if (state.grid_countdown == 0u) {
                generation_step();
                state.grid_countdown = grid - 1u;
            } else --state.grid_countdown;
        }
        render_frame(&interleaved_stereo[2u * i], &interleaved_stereo[2u * i + 1u]);
    }
}

size_t synth_state_bytes(void) { return sizeof(state); }

unsigned synth_active_voices(void)
{
    unsigned count = 0u;
    for (unsigned i = 0; i < SEED_CHOIR_VOICES; ++i) count += state.grains[i].active != 0u;
    return count;
}

uint64_t synth_generated_events(void) { return state.events; }
uint16_t synth_cell_state(void) { return state.cells; }
uint32_t synth_grid_frames(void) { return presets[state.preset].grid_frames; }
