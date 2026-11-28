/* SYN-02A Phase Garden. Original code and original patches; no ROM data.
 * Four-operator phase modulation, not integration of frequency deviation.
 * This engine has no dependency on the other synthesis specimens. */
#include "synth.h"
#include <math.h>
#include <string.h>

#ifndef PG_USE_LIBM_SINE
#define PG_USE_LIBM_SINE 0
#endif
#ifndef PG_TABLE_BITS
#define PG_TABLE_BITS 10u
#endif
#if PG_TABLE_BITS < 6 || PG_TABLE_BITS > 14
#error "PG_TABLE_BITS must be between 6 and 14"
#endif
#define PG_TABLE_SIZE (1u << PG_TABLE_BITS)
#define PG_TAU 6.2831853071795864769f
#define PG_PHASE_SCALE (1.0f / 4294967296.0f)
#define PG_STEP_FRAMES 12000u

typedef struct {
    const char *name;
    unsigned algorithm;
    float ratio[4], index[4], attack[4], decay[4], sustain[4], release[4];
    float feedback, fixed_hz, vibrato;
} Patch;

/* Operator numbering: 0 is the principal carrier; 3 is the highest operator.
 * Index is radians. Envelope decay/release times are e-folding seconds. */
static const Patch patches[] = {
    {"Velvet Keys", 0, {1, 1, 2, 3}, {1, 2.7f, 0.8f, 1.8f},
     {.003f,.002f,.008f,.002f}, {.85f,.28f,.7f,.17f}, {.30f,.03f,.14f,0},
     {.24f,.12f,.28f,.08f}, .08f,0,.0012f},
    {"Bronze Chimes", 1, {1,2.756f,1.41421f,7.07f}, {1,3.5f,2.1f,1.5f},
     {.0015f,.001f,.001f,.001f}, {1.4f,.48f,.9f,.25f}, {0,0,0,0},
     {.8f,.35f,.6f,.25f}, .025f,0,0},
    {"Root Drive", 2, {1,1,.5f,2}, {1,3.8f,1,1.4f},
     {.002f,.001f,.003f,.002f}, {.16f,.10f,.20f,.12f}, {.65f,.10f,.4f,.05f},
     {.08f,.06f,.08f,.05f}, .24f,0,0},
    {"Alloy Kit", 3, {1,1.732f,3.14159f,1}, {1,5,3,2.2f},
     {.0008f,.0005f,.0007f,.0005f}, {.20f,.12f,.08f,.06f}, {0,0,0,0},
     {.12f,.06f,.05f,.04f}, .35f,1739,0},
    {"Orbital Choir", 3, {1,2,3,.5f}, {1,1.8f,1.2f,2.3f},
     {.16f,.10f,.22f,.12f}, {1.6f,1.1f,1.9f,1.2f}, {.6f,.42f,.36f,.18f},
     {.7f,.5f,.8f,.6f}, .1f,0,.0028f},
    {"Sine Reference", 0, {1,0,0,0}, {1,0,0,0},
     {.002f,.002f,.002f,.002f}, {.1f,.1f,.1f,.1f}, {1,0,0,0},
     {.08f,.08f,.08f,.08f}, 0,0,0}
};

typedef struct {
    uint32_t phase[4], increment[4];
    float envelope[4], attack_step[4], decay_mul[4], release_mul[4];
    float feedback_state, velocity, pan_l, pan_r, alias_scale;
    float previous_l, previous_r, steal_l, steal_r;
    uint32_t age;
    uint8_t note, active, held, released, steal_count;
} Voice;

typedef struct {
    Voice voice[PHASE_GARDEN_VOICES];
#if !PG_USE_LIBM_SINE
    float sine[PG_TABLE_SIZE + 1];
#endif
    unsigned preset;
    uint32_t age, seed, demo_sample, lfo_phase;
    float index_scale, index_target, gain, gain_target;
    float last_l, last_r, switch_l, switch_r;
    uint8_t sustain, switch_count, demo_running;
} Garden;
static Garden garden;

static float clampf(float x, float lo, float hi) {
    return x < lo ? lo : (x > hi ? hi : x);
}

float phase_garden_sine_cycles(float cycles) {
    if (!isfinite(cycles)) return 0;
    /* Production modulation is bounded to a few cycles; protect the public
     * comparison kernel against out-of-range float-to-integer conversion. */
    if (cycles > 8192.0f || cycles < -8192.0f) cycles = fmodf(cycles, 1.0f);
    cycles -= (float)(int32_t)cycles;
    if (cycles < 0) cycles += 1.0f;
#if PG_USE_LIBM_SINE
    return sinf(PG_TAU * cycles);
#else
    float f = cycles * (float)PG_TABLE_SIZE;
    unsigned i = (unsigned)f;
    if (i >= PG_TABLE_SIZE) return 0;
    float a = garden.sine[i];
    return a + (f - (float)i) * (garden.sine[i + 1] - a);
#endif
}

static uint32_t random_word(void) {
    uint32_t x = garden.seed;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    garden.seed = x;
    return x;
}

unsigned synth_preset_count(void) {
    return (unsigned)(sizeof(patches) / sizeof(patches[0]));
}
const char *synth_preset_name(unsigned p) {
    return p < synth_preset_count() ? patches[p].name : "Invalid preset";
}
size_t synth_state_bytes(void) { return sizeof(garden); }
unsigned synth_active_voices(void) {
    unsigned n = 0;
    for (unsigned i = 0; i < PHASE_GARDEN_VOICES; ++i) n += garden.voice[i].active != 0;
    return n;
}

void synth_panic(void) {
    memset(garden.voice, 0, sizeof(garden.voice));
    garden.sustain = 0;
    garden.last_l = garden.last_r = garden.switch_l = garden.switch_r = 0;
    garden.switch_count = 0;
    garden.demo_running = 0;
}

void synth_init(uint32_t seed) {
    memset(&garden, 0, sizeof(garden));
    garden.seed = seed ? seed : 1;
    garden.index_scale = garden.index_target = 1;
    garden.gain = garden.gain_target = .8f;
#if !PG_USE_LIBM_SINE
    for (unsigned i = 0; i <= PG_TABLE_SIZE; ++i)
        garden.sine[i] = (float)sin((6.2831853071795864769 * (double)i) / PG_TABLE_SIZE);
    garden.sine[0] = garden.sine[PG_TABLE_SIZE] = 0;
#endif
}

void synth_set_preset(unsigned p) {
    if (p >= synth_preset_count()) return;
    float left = garden.last_l, right = garden.last_r;
    synth_panic();
    garden.preset = p;
    /* A bounded 64-sample continuation of the last output avoids a hard edge
     * while dropping every old operator/envelope state. Panic stays immediate. */
    garden.switch_l = left; garden.switch_r = right;
    garden.switch_count = (left != 0 || right != 0) ? 64 : 0;
    garden.index_scale = garden.index_target = 1;
}

static void release_voice(Voice *v) { v->held = 0; v->released = 1; }

void synth_note_on(uint8_t note, uint8_t velocity) {
    if (note > 127 || velocity > 127) return;
    if (!velocity) { synth_note_off(note); return; }
    const Patch *p = &patches[garden.preset];
    unsigned slot = 0;
    uint32_t oldest = UINT32_MAX;
    int found = 0;
    for (unsigned i = 0; i < PHASE_GARDEN_VOICES; ++i) {
        if (garden.voice[i].active && garden.voice[i].note == note) { slot = i; found = 1; break; }
    }
    if (!found) for (unsigned i = 0; i < PHASE_GARDEN_VOICES; ++i) {
        if (!garden.voice[i].active) { slot = i; found = 1; break; }
    }
    if (!found) for (unsigned i = 0; i < PHASE_GARDEN_VOICES; ++i) {
        if (garden.voice[i].age < oldest) { oldest = garden.voice[i].age; slot = i; }
    }
    Voice *v = &garden.voice[slot];
    float old_l = v->previous_l, old_r = v->previous_r;
    uint8_t was_active = v->active;
    memset(v, 0, sizeof(*v));
    v->steal_l = old_l; v->steal_r = old_r; v->steal_count = was_active ? 64 : 0;
    v->note = note; v->active = v->held = 1; v->age = ++garden.age;
    v->velocity = (float)velocity / 127.0f;
    v->velocity *= .6f + .4f * v->velocity;
    float pan = .18f + .64f * (float)(random_word() & 65535u) / 65535.0f;
    v->pan_l = sqrtf(1 - pan); v->pan_r = sqrtf(pan);
    float hz = 440.0f * exp2f(((float)note - 69.0f) / 12.0f);
    v->alias_scale = fminf(1.0f, 2400.0f / hz);
    for (unsigned op = 0; op < 4; ++op) {
        float f = (op == 3 && p->fixed_hz > 0) ? p->fixed_hz : hz * p->ratio[op];
        if (f >= 18000) { v->increment[op] = 0; } /* Suppress, never retune. */
        else v->increment[op] = (uint32_t)((double)f * (4294967296.0 / SYNTH_SAMPLE_RATE) + .5);
        v->attack_step[op] = 1.0f / (p->attack[op] * SYNTH_SAMPLE_RATE);
        v->decay_mul[op] = expf(-1.0f / (p->decay[op] * SYNTH_SAMPLE_RATE));
        v->release_mul[op] = expf(-1.0f / (p->release[op] * SYNTH_SAMPLE_RATE));
    }
}

void synth_note_off(uint8_t note) {
    if (note > 127) return;
    for (unsigned i = 0; i < PHASE_GARDEN_VOICES; ++i) {
        Voice *v = &garden.voice[i];
        if (v->active && v->note == note) {
            v->held = 0;
            if (!garden.sustain) v->released = 1;
        }
    }
}

void synth_control(uint8_t cc, uint8_t value) {
    if (value > 127) value = 127;
    if (cc == 1) garden.index_target = .2f + 1.8f * (float)value / 127.0f;
    else if (cc == 7) garden.gain_target = (float)value / 127.0f;
    else if (cc == 64) {
        garden.sustain = value >= 64;
        if (!garden.sustain) for (unsigned i = 0; i < PHASE_GARDEN_VOICES; ++i)
            if (!garden.voice[i].held) garden.voice[i].released = 1;
    } else if (cc == 120) synth_panic();
    else if (cc == 123) {
        garden.sustain = 0;
        for (unsigned i = 0; i < PHASE_GARDEN_VOICES; ++i) release_voice(&garden.voice[i]);
    }
}

static float envelope_step(Voice *v, unsigned op, const Patch *p) {
    float e = v->envelope[op];
    /* The sign of attack_step records completion without another state array. */
    if (v->released) e *= v->release_mul[op];
    else if (v->attack_step[op] > 0) {
        e += v->attack_step[op];
        if (e >= 1) { e = 1; v->attack_step[op] = -v->attack_step[op]; }
    } else e = p->sustain[op] + (e - p->sustain[op]) * v->decay_mul[op];
    if (e < 1e-7f) e = 0;
    v->envelope[op] = e;
    return e;
}

static float operator_sample(Voice *v, unsigned op, float modulation, float vibrato) {
    float x = (float)v->phase[op] * PG_PHASE_SCALE + modulation / PG_TAU + vibrato;
    v->phase[op] += v->increment[op];
    return v->increment[op] ? phase_garden_sine_cycles(x) * v->envelope[op] : 0;
}

static void render_one(float *left, float *right) {
    const Patch *p = &patches[garden.preset];
    float l = 0, r = 0;
    garden.index_scale += (garden.index_target - garden.index_scale) * (1.0f / 960.0f);
    garden.gain += (garden.gain_target - garden.gain) * (1.0f / 128.0f);
    float wobble = p->vibrato * phase_garden_sine_cycles((float)garden.lfo_phase * PG_PHASE_SCALE);
    garden.lfo_phase += 447392u; /* 5 Hz phase LFO; PM depth, not frequency bend. */
    for (unsigned i = 0; i < PHASE_GARDEN_VOICES; ++i) {
        Voice *v = &garden.voice[i];
        if (!v->active) continue;
        float envelope_sum = 0;
        for (unsigned op = 0; op < 4; ++op) envelope_sum += envelope_step(v, op, p);
        float index = garden.index_scale * v->alias_scale * (.45f + .55f * v->velocity);
        float op3 = operator_sample(v, 3, p->feedback * v->feedback_state, wobble);
        v->feedback_state = op3;
        float op2, op1, out;
        if (p->algorithm == 0) { /* Two parallel two-operator stacks. */
            op2 = operator_sample(v, 2, op3 * p->index[3] * index, wobble);
            op1 = operator_sample(v, 1, 0, wobble);
            out = .7f * operator_sample(v, 0, op1 * p->index[1] * index, wobble) + .3f * op2;
        } else if (p->algorithm == 1) { /* Four-operator serial stack. */
            op2 = operator_sample(v, 2, op3 * p->index[3] * index, wobble);
            op1 = operator_sample(v, 1, op2 * p->index[2] * index, wobble);
            out = operator_sample(v, 0, op1 * p->index[1] * index, wobble);
        } else if (p->algorithm == 2) { /* Fundamental/sub carrier + feedback pair. */
            op2 = operator_sample(v, 2, 0, wobble);
            op1 = operator_sample(v, 1, op3 * p->index[3] * index, wobble);
            out = .8f * operator_sample(v, 0, op1 * p->index[1] * index, wobble) + .2f * op2;
        } else { /* Three independent modulators fan into one carrier. */
            op2 = operator_sample(v, 2, 0, -wobble);
            op1 = operator_sample(v, 1, 0, wobble);
            out = operator_sample(v, 0, index * (op1*p->index[1] + op2*p->index[2] + op3*p->index[3]), wobble);
        }
        out *= .13f * v->velocity;
        float vl = out * v->pan_l, vr = out * v->pan_r;
        if (v->steal_count) {
            float a = (float)v->steal_count / 64.0f;
            /* Convex blend: repeated retriggers cannot accumulate old tails. */
            vl = (1-a)*vl + a*v->steal_l;
            vr = (1-a)*vr + a*v->steal_r; --v->steal_count;
        }
        v->previous_l = vl; v->previous_r = vr;
        l += vl; r += vr;
        if (envelope_sum == 0 && !v->steal_count) v->active = 0;
    }
    l *= garden.gain; r *= garden.gain;
    if (garden.switch_count) {
        float a = (float)garden.switch_count / 64.0f;
        l = (1-a)*l + a*garden.switch_l;
        r = (1-a)*r + a*garden.switch_r; --garden.switch_count;
    }
    /* Nominal six full-scale carriers are below 0.78; emergency clamp also
     * bounds overlap during repeated steals/preset changes. No gain makeup. */
    garden.last_l = *left = clampf(l, -.8f, .8f);
    garden.last_r = *right = clampf(r, -.8f, .8f);
}

void synth_render(float *output, size_t frames) {
    if (!output) return;
    for (size_t f = 0; f < frames; ++f) render_one(&output[2*f], &output[2*f+1]);
}

void synth_demo_reset(uint32_t seed) {
    unsigned p = garden.preset;
    synth_init(seed); garden.preset = p; garden.demo_running = 1;
}

static void demo_event(uint32_t frame) {
    static const uint8_t roots[4] = {48, 53, 45, 55};
    static const uint8_t arp[8] = {0,7,12,3,10,7,15,12};
    unsigned step = frame / PG_STEP_FRAMES;
    unsigned phase = frame % PG_STEP_FRAMES;
    unsigned root = roots[(step / 16u) & 3u];
    unsigned note = root + arp[step & 7u];
    if (phase == 0) {
        synth_note_on((uint8_t)note, (uint8_t)(72u + (step * 17u) % 48u));
        if ((step & 7u) == 0) {
            synth_note_on((uint8_t)(root - 12u), 92);
            synth_note_on((uint8_t)(root + 3u), 68);
        }
    }
    if (phase == 8500u) synth_note_off((uint8_t)note);
    if ((step & 7u) == 6u && phase == 10000u) {
        synth_note_off((uint8_t)(root - 12u)); synth_note_off((uint8_t)(root + 3u));
    }
}

void synth_demo_render(float *output, size_t frames) {
    if (!output) return;
    if (!garden.demo_running) { synth_render(output, frames); return; }
    for (size_t f = 0; f < frames; ++f) {
        demo_event(garden.demo_sample);
        render_one(&output[2*f], &output[2*f+1]);
        /* Sixteen seconds, exact boundary reset prevents unlimited stale notes. */
        if (++garden.demo_sample == 64u * PG_STEP_FRAMES) {
            garden.demo_sample = 0;
            synth_control(123, 0);
        }
    }
}
