#include "../synth.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(condition, message) do { if (!(condition)) { fprintf(stderr, "FAIL: %s (line %d)\n", message, __LINE__); return 1; } } while (0)
#define PI_D 3.1415926535897932384626433832795

static float block[512u * 2u];
static double largest_peak;
static unsigned checks;

static int verify_block(size_t frames)
{
    for (size_t i = 0; i < frames * 2u; ++i) {
        const double value = (double)block[i];
        if (!isfinite(value) || fabs(value) > 0.361) return 0;
        if (fabs(value) > largest_peak) largest_peak = fabs(value);
    }
    return 1;
}

static double render_energy(unsigned frames)
{
    double total = 0.0;
    unsigned remaining = frames;
    while (remaining != 0u) {
        const unsigned n = remaining > 512u ? 512u : remaining;
        synth_render(block, n);
        for (unsigned i = 0; i < n * 2u; ++i) total += (double)block[i] * (double)block[i];
        remaining -= n;
    }
    return total / (2.0 * (double)frames);
}

static double spectrum_power(const double *samples, size_t n, double frequency)
{
    const double angle = 2.0 * PI_D * frequency / (double)SYNTH_SAMPLE_RATE;
    const double cr = cos(angle), sr = sin(angle);
    double c = 1.0, s = 0.0, re = 0.0, im = 0.0;
    for (size_t i = 0; i < n; ++i) {
        re += samples[i] * c;
        im += samples[i] * s;
        const double next_c = c * cr - s * sr;
        s = s * cr + c * sr;
        c = next_c;
    }
    return re * re + im * im;
}

/* Independent observable frequency estimator: Hann-windowed complex projection
 * around the expected fundamental, refined by golden-section peak search. It
 * does not access the loop's length, filter state or interpolation coefficient. */
static double measured_frequency(uint8_t note, int integer_only)
{
    const size_t n = 32768u;
    double *samples = malloc(n * sizeof(*samples));
    if (samples == NULL) return 0.0;
    synth_init(0x2468ace1u);
    synth_set_preset(0u);
    synth_control(80u, integer_only ? 127u : 0u);
    synth_note_on(note, 127u);
    (void)render_energy(4800u);
    for (size_t i = 0; i < n; ) {
        const size_t count = n - i > 512u ? 512u : n - i;
        synth_render(block, count);
        for (size_t j = 0; j < count; ++j) {
            const double window = 0.5 - 0.5 * cos(2.0 * PI_D * (double)(i + j) / (double)(n - 1u));
            samples[i + j] = ((double)block[2u * j] + (double)block[2u * j + 1u]) * window;
        }
        i += count;
    }
    const double expected = 440.0 * exp2(((double)note - 69.0) / 12.0);
    const double span = expected * 0.025;
    double best = expected, best_power = 0.0;
    for (double f = expected - span; f <= expected + span; f += 1.0) {
        const double power = spectrum_power(samples, n, f);
        if (power > best_power) { best_power = power; best = f; }
    }
    double low = best - 1.05, high = best + 1.05;
    for (unsigned iteration = 0; iteration < 36u; ++iteration) {
        const double a = low + (high - low) * 0.3819660112501051;
        const double b = low + (high - low) * 0.6180339887498949;
        if (spectrum_power(samples, n, a) < spectrum_power(samples, n, b)) low = a;
        else high = b;
    }
    free(samples);
    return (low + high) * 0.5;
}

static int test_tuning(void)
{
    static const uint8_t notes[] = {57u, 69u, 72u, 81u, 93u};
    double fractional_total = 0.0, integer_total = 0.0;
    for (unsigned i = 0; i < sizeof(notes) / sizeof(notes[0]); ++i) {
        const double expected = 440.0 * exp2(((double)notes[i] - 69.0) / 12.0);
        const double fractional = measured_frequency(notes[i], 0);
        const double integer = measured_frequency(notes[i], 1);
        const double fractional_cents = 1200.0 * log2(fractional / expected);
        const double integer_cents = 1200.0 * log2(integer / expected);
        printf("tuning note=%u expected_hz=%.9f fractional_hz=%.9f fractional_cents=%.6f integer_hz=%.9f integer_cents=%.6f\n",
               notes[i], expected, fractional, fractional_cents, integer, integer_cents);
        CHECK(fabs(fractional_cents) < 0.65, "fractional waveguide fundamental within 0.65 cents");
        fractional_total += fabs(fractional_cents);
        integer_total += fabs(integer_cents);
        ++checks;
    }
    CHECK(integer_total > fractional_total * 8.0, "fractional correction improves aggregate tuning versus integer control");
    ++checks;
    return 0;
}

static int test_lifecycle(void)
{
    synth_init(1u);
    synth_render(NULL, 100u);
    synth_render(block, 0u);
    synth_render(block, 512u);
    for (unsigned i = 0; i < 1024u; ++i) CHECK(block[i] == 0.0f, "initialized silence");
    CHECK(synth_active_voices() == 0u, "initial no voices");
    synth_note_on(0u, 127u); synth_note_on(127u, 127u); synth_note_on(60u, 255u);
    CHECK(synth_active_voices() == 0u, "unsupported notes and malformed velocity rejected");
    synth_note_on(60u, 100u);
    CHECK(synth_active_voices() == 1u, "note-on allocates");
    CHECK(render_energy(4000u) > 1e-7, "note creates useful audio");
    synth_control(64u, 127u); synth_note_off(60u);
    (void)render_energy(30000u);
    CHECK(synth_active_voices() != 0u, "sustain defers release");
    synth_control(64u, 0u);
    (void)render_energy(480000u);
    CHECK(synth_active_voices() == 0u, "sustain pedal release drains voice");
    for (unsigned i = 0; i < 100u; ++i) {
        synth_note_on((uint8_t)(24u + i % 85u), 127u);
        synth_render(block, 17u);
        CHECK(verify_block(17u), "note stealing bounded");
        CHECK(synth_active_voices() <= STRING_FIELD_VOICES, "voice limit");
    }
    synth_panic();
    synth_demo_render(block, 512u);
    for (unsigned i = 0; i < 1024u; ++i) CHECK(block[i] == 0.0f, "panic exact silence and stops demo");
    CHECK(synth_active_voices() == 0u, "panic clears voices");
    synth_note_on(69u, 80u); synth_note_on(69u, 0u);
    (void)render_energy(480000u);
    CHECK(synth_active_voices() == 0u, "velocity-zero is note-off");
    checks += 12u;
    return 0;
}

static int test_energy_and_velocity(void)
{
    for (unsigned p = 0; p < synth_preset_count(); ++p) {
        synth_init(6u); synth_set_preset(p); synth_note_on(57u, 127u);
        (void)render_energy(12000u);
        const double early = render_energy(24000u);
        (void)render_energy(72000u);
        const double late = render_energy(24000u);
        CHECK(early > 1e-8, "audible physical excitation");
        CHECK(late < early, "passive string energy decays");
        printf("decay preset=%u early_rms=%.9g late_rms=%.9g\n", p, sqrt(early), sqrt(late));
        checks += 2u;
    }
    synth_init(9u); synth_note_on(60u, 40u); const double quiet = render_energy(24000u);
    synth_init(9u); synth_note_on(60u, 120u); const double loud = render_energy(24000u);
    CHECK(loud > quiet * 8.8 && loud < quiet * 9.2, "velocity scales string excitation amplitude");
    ++checks;
    return 0;
}

static int test_partition_and_seed(void)
{
    const size_t frames = 120001u;
    float *a = malloc(frames * 2u * sizeof(*a));
    float *b = malloc(frames * 2u * sizeof(*b));
    CHECK(a != NULL && b != NULL, "test allocation");
    for (unsigned preset = 0; preset < synth_preset_count(); ++preset) {
        synth_init(324u); synth_set_preset(preset); synth_demo_reset(324u);
        synth_demo_render(a, frames);
        synth_init(324u); synth_set_preset(preset); synth_demo_reset(324u);
        for (size_t i = 0; i < frames; ) {
            const size_t n = frames - i > 113u ? 113u : frames - i;
            synth_demo_render(b + 2u * i, n); i += n;
        }
        CHECK(memcmp(a, b, frames * 2u * sizeof(*a)) == 0, "demo is sample-exact across block boundaries");
        synth_demo_reset(325u); synth_demo_render(b, frames);
        CHECK(memcmp(a, b, frames * 2u * sizeof(*a)) != 0, "pick seed alters excitation");
        ++checks;
    }
    free(a); free(b);
    return 0;
}

static int test_stability(void)
{
    for (unsigned preset = 0; preset < synth_preset_count(); ++preset) {
        synth_init(718u); synth_set_preset(preset); synth_demo_reset(718u);
        double sum = 0.0;
        for (unsigned i = 0; i < 3000u; ++i) {
            synth_demo_render(block, 480u);
            CHECK(verify_block(480u), "30 second musical run finite and bounded");
            for (unsigned j = 0; j < 960u; ++j) sum += fabs((double)block[j]);
        }
        CHECK(sum > 100.0, "each preset demonstrably non-silent");
        synth_control(7u, 0u);
        for (unsigned i = 0; i < 40u; ++i) synth_demo_render(block, 480u);
        for (unsigned j = 0; j < 960u; ++j) CHECK(fabs((double)block[j]) < 1e-7, "smoothed zero master gain");
        synth_panic();
        synth_demo_render(block, 512u);
        for (unsigned j = 0; j < 1024u; ++j) CHECK(block[j] == 0.0f, "panic terminates future sequence");
        checks += 4u;
    }
    synth_init(11u);
    for (unsigned i = 0; i < 6000u; ++i) {
        synth_note_on((uint8_t)(24u + i % 85u), (uint8_t)(i % 128u));
        synth_control(74u, (uint8_t)(i % 128u));
        synth_control(71u, (uint8_t)((i * 7u) % 128u));
        synth_note_off((uint8_t)(24u + (i + 3u) % 85u));
        synth_render(block, 31u);
        CHECK(verify_block(31u), "event storm bounded");
    }
    ++checks;
    synth_init(713u); synth_set_preset(1u);
    for (unsigned i = 0; i < STRING_FIELD_VOICES; ++i) synth_note_on((uint8_t)(48u + i * 4u), 127u);
    (void)render_energy(1000u);
    for (unsigned i = 0; i < 1000000u; ++i) {
        synth_note_on(60u, 127u);
        if (i % 11u == 0u) synth_note_off(60u);
        synth_render(block, 1u);
        CHECK(verify_block(1u), "one-million retriggers cannot accumulate replacement tails");
    }
    synth_control(123u, 0u); (void)render_energy(720000u);
    CHECK(synth_active_voices() == 0u, "retrigger flood drains after all-notes-off");
    checks += 2u;
    return 0;
}

int main(void)
{
    if (test_lifecycle() || test_energy_and_velocity() || test_partition_and_seed() || test_stability() || test_tuning()) return 1;
    printf("{\"specimen\":\"SYN-03B\",\"status\":\"PASS\",\"checks\":%u,\"native_peak\":%.9g,\"state_bytes\":%zu,\"physical\":\"NOT-RUN\"}\n", checks, largest_peak, synth_state_bytes());
    return 0;
}
