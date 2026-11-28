/* SYN-03A Modal Glass. Original implementation and material presets.
 * Four independent objects, up to 16 complex damped modes each, SoA state.
 * No oscillator table, sample memory, delay line, heap, or PSRAM dependency. */
#include "synth.h"
#include <math.h>
#include <string.h>

#define MG_TAU 6.2831853071795864769f
#define MG_STEP_FRAMES 14400u
typedef struct {
    const char *name;
    unsigned distribution;
    float t60, damping_exponent, tilt, strike, spread, inharmonicity;
} Material;
static const Material materials[] = {
    {"Glass Drops", 0, 3.5f,.55f,1.3f,.27f,.85f,0},
    {"Copper Bowl", 1, 5.5f,.36f,1.0f,.39f,.75f,.009f},
    {"Wood Blocks", 2, .48f,.65f,1.8f,.18f,.5f,0},
    {"Plucked Wire", 3, 2.8f,.8f,1.35f,.19f,.65f,.00035f},
    {"Impossible Plates", 4, 4.2f,.3f,.85f,.32f,1.0f,.045f},
    {"Single Mode Reference", 5, 2.0f,0,1,.5f,0,0}
};
typedef struct {
    float x[MODAL_GLASS_MODES], y[MODAL_GLASS_MODES];
    float a[MODAL_GLASS_MODES], b[MODAL_GLASS_MODES];
    float pan_l[MODAL_GLASS_MODES], pan_r[MODAL_GLASS_MODES];
    float previous_l, previous_r, steal_l, steal_r;
    uint32_t age, samples;
    uint8_t note, active, held, released, count, steal_count;
} Object;
typedef struct {
    Object object[MODAL_GLASS_VOICES];
    unsigned preset, mode_count;
    uint32_t age, seed, demo_sample;
    float decay_scale, strike_override, gain, gain_target;
    float last_l, last_r, switch_l, switch_r;
    uint8_t sustain, switch_count, demo_running;
} Glass;
static Glass glass;

static float clampf(float x, float low, float high) {
    return x < low ? low : (x > high ? high : x);
}
static uint32_t random_word(void) {
    uint32_t x = glass.seed;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    glass.seed = x;
    return x;
}

void modal_glass_coefficients(float hz, float t60, float *a, float *b) {
    if (!a || !b) return;
    if (!isfinite(hz) || !isfinite(t60) || hz < 1 || hz >= 22000 || t60 <= 0) {
        *a = *b = 0; return;
    }
    t60 = clampf(t60, .015f, 12.0f);
    double r = exp(-6.907755278982137 / ((double)t60 * SYNTH_SAMPLE_RATE));
    double w = 6.2831853071795864769 * hz / SYNTH_SAMPLE_RATE;
    *a = (float)(r * cos(w)); *b = (float)(r * sin(w));
}

float modal_glass_tick(float *x, float *y, float a, float b) {
    float out = *x;
    float nx = a * *x - b * *y;
    *y = b * *x + a * *y;
    *x = nx;
    return out;
}

unsigned synth_preset_count(void) {
    return (unsigned)(sizeof(materials) / sizeof(materials[0]));
}
const char *synth_preset_name(unsigned p) {
    return p < synth_preset_count() ? materials[p].name : "Invalid preset";
}
size_t synth_state_bytes(void) { return sizeof(glass); }
unsigned synth_active_voices(void) {
    unsigned n = 0;
    for (unsigned i = 0; i < MODAL_GLASS_VOICES; ++i) n += glass.object[i].active != 0;
    return n;
}
void synth_panic(void) {
    memset(glass.object, 0, sizeof(glass.object));
    glass.sustain = 0;
    glass.last_l = glass.last_r = glass.switch_l = glass.switch_r = 0;
    glass.switch_count = 0;
    glass.demo_running = 0;
}
void synth_init(uint32_t seed) {
    memset(&glass, 0, sizeof(glass));
    glass.seed = seed ? seed : 1;
    glass.mode_count = MODAL_GLASS_MODES;
    glass.decay_scale = 1;
    glass.strike_override = -1;
    glass.gain = glass.gain_target = .8f;
}
void synth_set_preset(unsigned p) {
    if (p >= synth_preset_count()) return;
    float l = glass.last_l, r = glass.last_r;
    synth_panic(); glass.preset = p;
    glass.switch_l = l; glass.switch_r = r;
    glass.switch_count = (l != 0 || r != 0) ? 64 : 0;
    glass.strike_override = -1; glass.decay_scale = 1;
}

static float mode_ratio(const Material *m, unsigned mode) {
    float n = (float)(mode + 1u);
    if (m->distribution == 0) {
        /* Free bar-like partial spacing, first mode normalized exactly. */
        return mode == 0 ? 1 : ((n + .5f)*(n + .5f)) / 2.25f;
    }
    if (m->distribution == 1) return n * sqrtf(1.0f + m->inharmonicity*n*n) / sqrtf(1.0f + m->inharmonicity);
    if (m->distribution == 2) {
        static const float wood[16] = {1,3.99f,9.3f,16.1f,24.5f,34.6f,46.5f,60.1f,75.5f,92.7f,111.5f,132,154,177,201,228};
        return wood[mode];
    }
    if (m->distribution == 3) return n * sqrtf(1 + m->inharmonicity*n*n) / sqrtf(1 + m->inharmonicity);
    if (m->distribution == 4) {
        static const float plate[16] = {1,1.594f,2.135f,2.295f,2.917f,3.598f,4.11f,4.704f,5.24f,5.88f,6.53f,7.21f,8.01f,8.84f,9.69f,10.57f};
        return plate[mode] * (1 + m->inharmonicity * (float)mode / 16.0f);
    }
    return 1;
}

void synth_note_on(uint8_t note, uint8_t velocity) {
    if (note > 127 || velocity > 127) return;
    if (!velocity) { synth_note_off(note); return; }
    unsigned slot = 0;
    float smallest_energy = INFINITY;
    int found = 0;
    for (unsigned i = 0; i < MODAL_GLASS_VOICES; ++i) {
        if (!glass.object[i].active) { slot = i; found = 1; break; }
    }
    /* Energy-based stealing preserves long, audibly ringing objects. */
    if (!found) for (unsigned i = 0; i < MODAL_GLASS_VOICES; ++i) {
        Object *o = &glass.object[i];
        float energy = 0;
        for (unsigned j = 0; j < o->count; ++j) energy += o->x[j]*o->x[j] + o->y[j]*o->y[j];
        if (energy < smallest_energy) { smallest_energy = energy; slot = i; }
    }
    Object *o = &glass.object[slot];
    float old_l = o->previous_l, old_r = o->previous_r;
    uint8_t was_active = o->active;
    memset(o, 0, sizeof(*o));
    o->steal_l = old_l; o->steal_r = old_r; o->steal_count = was_active ? 64 : 0;
    o->note = note; o->held = o->active = 1; o->age = ++glass.age;
    const Material *m = &materials[glass.preset];
    unsigned desired_modes = m->distribution == 5 ? 1 : glass.mode_count;
    float hz = 440 * exp2f(((float)note - 69) / 12);
    float strike = glass.strike_override < 0 ? m->strike : glass.strike_override;
    float velocity_gain = (float)velocity / 127;
    velocity_gain *= .5f + .5f * velocity_gain;
    float sum_weight = 0;
    float weight[MODAL_GLASS_MODES];
    for (unsigned j = 0; j < desired_modes; ++j) {
        float ratio = mode_ratio(m, j), f = hz * ratio;
        if (f >= 18000) break;
        /* Finite modal bank with deliberate Nyquist guard, no frequency fold. */
        float t60 = m->t60 * glass.decay_scale / powf(ratio, m->damping_exponent);
        modal_glass_coefficients(f, t60, &o->a[j], &o->b[j]);
        float w = sinf(3.14159265358979323846f * (float)(j + 1u) * strike);
        w /= powf((float)(j + 1u), m->tilt);
        if (m->distribution == 5) w = 1;
        weight[j] = w;
        sum_weight += fabsf(w);
        float pan = .5f + m->spread * (.45f * ((float)(random_word() & 65535u)/65535.0f - .5f));
        o->pan_l[j] = sqrtf(1 - pan); o->pan_r[j] = sqrtf(pan);
        ++o->count;
    }
    if (!o->count || sum_weight < 1e-6f) { o->active = 0; return; }
    /* L1 normalization bounds each object's complex amplitudes by 0.18. */
    float scale = .18f * velocity_gain / sum_weight;
    for (unsigned j = 0; j < o->count; ++j) o->y[j] = -scale * weight[j];
}

void synth_note_off(uint8_t note) {
    if (note > 127) return;
    for (unsigned i = 0; i < MODAL_GLASS_VOICES; ++i) {
        Object *o = &glass.object[i];
        if (o->active && o->note == note) {
            o->held = 0;
            if (!glass.sustain) o->released = 1;
        }
    }
}
void synth_control(uint8_t cc, uint8_t value) {
    if (value > 127) value = 127;
    if (cc == 7) glass.gain_target = (float)value / 127;
    else if (cc == 70) glass.mode_count = 4u + (12u * value) / 127u;
    else if (cc == 72) glass.decay_scale = .25f + 1.75f * (float)value / 127;
    else if (cc == 74) glass.strike_override = .08f + .84f * (float)value / 127;
    else if (cc == 64) {
        glass.sustain = value >= 64;
        if (!glass.sustain) for (unsigned i = 0; i < MODAL_GLASS_VOICES; ++i)
            if (!glass.object[i].held) glass.object[i].released = 1;
    } else if (cc == 120) synth_panic();
    else if (cc == 123) {
        glass.sustain = 0;
        for (unsigned i = 0; i < MODAL_GLASS_VOICES; ++i) {
            glass.object[i].held = 0; glass.object[i].released = 1;
        }
    }
}

static void render_one(float *left, float *right) {
    float l = 0, r = 0;
    glass.gain += (glass.gain_target - glass.gain) / 128.0f;
    for (unsigned i = 0; i < MODAL_GLASS_VOICES; ++i) {
        Object *o = &glass.object[i];
        if (!o->active) continue;
        float vl = 0, vr = 0;
        for (unsigned j = 0; j < o->count; ++j) {
            float sample = modal_glass_tick(&o->x[j], &o->y[j], o->a[j], o->b[j]);
            if (o->released) { o->x[j] *= .99935f; o->y[j] *= .99935f; }
            vl += sample * o->pan_l[j]; vr += sample * o->pan_r[j];
        }
        if (o->steal_count) {
            float a = (float)o->steal_count / 64;
            /* A convex handover bounds recursively displaced tails. */
            vl = (1-a)*vl + a*o->steal_l;
            vr = (1-a)*vr + a*o->steal_r; --o->steal_count;
        }
        o->previous_l = vl; o->previous_r = vr;
        l += vl; r += vr;
        /* Control-rate retirement prevents denormals and limits state lifetime.
         * No forced maximum duration is needed: all admitted poles decay. */
        if ((++o->samples & 255u) == 0) {
            float energy = 0;
            for (unsigned j = 0; j < o->count; ++j) {
                float mode_energy = o->x[j]*o->x[j] + o->y[j]*o->y[j];
                /* Fast high modes can reach subnormals while the fundamental
                 * still rings. Retire them independently, far below PCM16. */
                if (mode_energy < 1e-18f) o->x[j] = o->y[j] = 0;
                else energy += mode_energy;
            }
            if (energy < 1e-14f && !o->steal_count) {
                memset(o, 0, sizeof(*o));
            }
        }
    }
    l *= glass.gain; r *= glass.gain;
    if (glass.switch_count) {
        float a = (float)glass.switch_count / 64;
        l = (1-a)*l + a*glass.switch_l;
        r = (1-a)*r + a*glass.switch_r; --glass.switch_count;
    }
    glass.last_l = *left = clampf(l, -.8f, .8f);
    glass.last_r = *right = clampf(r, -.8f, .8f);
}
void synth_render(float *output, size_t frames) {
    if (!output) return;
    for (size_t f = 0; f < frames; ++f) render_one(&output[2*f], &output[2*f+1]);
}
void synth_demo_reset(uint32_t seed) {
    unsigned p = glass.preset;
    synth_init(seed); glass.preset = p; glass.demo_running = 1;
}
static void demo_event(uint32_t frame) {
    static const uint8_t sequence[16] = {60,67,72,63,70,67,75,72,58,65,70,62,69,74,65,77};
    unsigned step = frame / MG_STEP_FRAMES, phase = frame % MG_STEP_FRAMES;
    if (phase == 0) {
        synth_control(74, (uint8_t)(24u + (step * 31u) % 85u));
        synth_note_on(sequence[step & 15u], (uint8_t)(63u + (step * 23u) % 64u));
        if ((step & 7u) == 0) synth_note_on((uint8_t)(sequence[step & 15u] - 12u), 82);
    }
    /* Let the body ring for almost two beats, with occasional hand damping. */
    if (phase == 10000u && (step & 3u) == 3u)
        synth_note_off(sequence[(step - 1u) & 15u]);
}
void synth_demo_render(float *output, size_t frames) {
    if (!output) return;
    if (!glass.demo_running) { synth_render(output, frames); return; }
    for (size_t f = 0; f < frames; ++f) {
        demo_event(glass.demo_sample);
        render_one(&output[2*f], &output[2*f+1]);
        if (++glass.demo_sample == 64u * MG_STEP_FRAMES) glass.demo_sample = 0;
    }
}
