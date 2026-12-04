#include "../synth.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(condition, message) do { if (!(condition)) { fprintf(stderr, "FAIL: %s (line %d)\n", message, __LINE__); return 1; } } while (0)
#define PI_D 3.1415926535897932384626433832795

static float block[1024];
static double largest_peak;
static unsigned checks;

static int verify_block(size_t frames)
{
    for (size_t i = 0; i < 2u * frames; ++i) {
        const double x = (double)block[i];
        if (!isfinite(x) || fabs(x) > 0.321) return 0;
        if (fabs(x) > largest_peak) largest_peak = fabs(x);
    }
    return 1;
}

static double render_energy(unsigned frames)
{
    double sum = 0.0;
    unsigned remaining = frames;
    while (remaining != 0u) {
        const unsigned n = remaining > 512u ? 512u : remaining;
        synth_render(block, n);
        for (unsigned i = 0; i < n * 2u; ++i) sum += (double)block[i] * (double)block[i];
        remaining -= n;
    }
    return sum / (double)(frames * 2u);
}

static double spectral_power(const double *samples, size_t n, double frequency)
{
    const double cr = cos(2.0 * PI_D * frequency / (double)SYNTH_SAMPLE_RATE);
    const double sr = sin(2.0 * PI_D * frequency / (double)SYNTH_SAMPLE_RATE);
    double c = 1.0, s = 0.0, re = 0.0, im = 0.0;
    for (size_t i = 0; i < n; ++i) {
        re += c * samples[i]; im += s * samples[i];
        const double next_c = c * cr - s * sr;
        s = s * cr + c * sr; c = next_c;
    }
    return re * re + im * im;
}

static int test_fundamental(void)
{
    const size_t n = 32768u;
    double *samples = malloc(n * sizeof(*samples));
    CHECK(samples != NULL, "oracle allocation");
    synth_init(33u); synth_set_preset(0u); synth_note_on(69u, 127u);
    for (size_t i = 0; i < n; ) {
        const size_t count = n - i > 512u ? 512u : n - i;
        synth_render(block, count);
        for (size_t j = 0; j < count; ++j) {
            const double window = 0.5 - 0.5 * cos(2.0 * PI_D * (double)(i + j) / (double)(n - 1u));
            samples[i + j] = window * ((double)block[2u * j] + (double)block[2u * j + 1u]);
        }
        i += count;
    }
    double best = 0.0, best_power = 0.0;
    for (int i = -100; i <= 100; ++i) {
        const double f = 440.0 + (double)i * 0.01;
        const double power = spectral_power(samples, n, f);
        if (power > best_power) { best = f; best_power = power; }
    }
    CHECK(fabs(best - 440.0) < 0.03, "recursive oscillator fundamental independent spectral oracle");
    CHECK(best_power > spectral_power(samples, n, 430.0) * 100.0, "fundamental concentrated rather than noise-only");
    CHECK(spectral_power(samples, n, 880.44) > spectral_power(samples, n, 900.0) * 50.0, "second partial at intended inharmonic ratio");
    printf("oscillator expected_hz=440 measured_hz=%.5f cents=%.6f\n", best, 1200.0 * log2(best / 440.0));
    free(samples);
    checks += 3u;
    return 0;
}

static int test_lifecycle(void)
{
    synth_init(0u);
    synth_render(NULL, 500u); synth_render(block, 0u); synth_render(block, 512u);
    for (unsigned i = 0; i < 1024u; ++i) CHECK(block[i] == 0.0f, "initialized exact silence");
    synth_note_on(0u, 127u); synth_note_on(127u, 127u); synth_note_on(60u, 255u);
    CHECK(synth_active_voices() == 0u, "malformed and unsupported input ignored");
    synth_set_preset(1u); synth_note_on(60u, 127u);
    CHECK(render_energy(48000u) > 1e-6, "manual note audible");
    synth_control(64u, 127u); synth_note_off(60u);
    (void)render_energy(48000u);
    CHECK(synth_active_voices() == 1u, "sustain holds manual grain");
    synth_control(64u, 0u);
    (void)render_energy(720000u);
    CHECK(synth_active_voices() == 0u, "release drains voice");
    for (unsigned i = 0; i < 100u; ++i) {
        synth_note_on((uint8_t)(24u + i % 85u), 127u);
        synth_render(block, 7u);
        CHECK(verify_block(7u), "steal tails bounded");
        CHECK(synth_active_voices() <= SEED_CHOIR_VOICES, "bounded polyphony");
    }
    synth_control(123u, 0u); (void)render_energy(720000u);
    CHECK(synth_active_voices() == 0u, "all-notes-off drains all");
    synth_note_on(69u, 100u); synth_note_on(69u, 0u); (void)render_energy(720000u);
    CHECK(synth_active_voices() == 0u, "velocity zero is note-off");
    synth_demo_reset(8u); synth_demo_render(block, 512u); synth_panic();
    const uint64_t before = synth_generated_events();
    for (unsigned i = 0; i < 100u; ++i) {
        synth_demo_render(block, 512u);
        for (unsigned j = 0; j < 1024u; ++j) CHECK(block[j] == 0.0f, "panic exact silence and population stopped");
    }
    CHECK(before == synth_generated_events(), "panic prevents new events");
    checks += 11u;
    return 0;
}

static int test_partition_and_seed(void)
{
    const size_t frames = 192001u;
    float *a = malloc(frames * 2u * sizeof(*a));
    float *b = malloc(frames * 2u * sizeof(*b));
    CHECK(a != NULL && b != NULL, "partition buffers");
    for (unsigned p = 0; p < synth_preset_count(); ++p) {
        synth_init(876u); synth_set_preset(p); synth_demo_reset(876u);
        synth_demo_render(a, frames);
        const uint64_t events = synth_generated_events();
        const uint16_t cells = synth_cell_state();
        synth_init(876u); synth_set_preset(p); synth_demo_reset(876u);
        for (size_t i = 0; i < frames; ) {
            const size_t n = frames - i > 127u ? 127u : frames - i;
            synth_demo_render(b + 2u * i, n); i += n;
        }
        CHECK(memcmp(a, b, frames * 2u * sizeof(*a)) == 0, "exact seed and block-partition replay");
        CHECK(events == synth_generated_events() && cells == synth_cell_state(), "population evolution partition invariant");
        synth_demo_reset(877u); synth_demo_render(b, frames);
        CHECK(memcmp(a, b, frames * 2u * sizeof(*a)) != 0, "different seed changes actual audio");
        synth_set_preset(999u);
        CHECK(synth_grid_frames() != 0u, "invalid preset ignored");
        checks += 4u;
    }
    free(a); free(b);
    return 0;
}

static uint64_t count_population(unsigned preset, uint8_t density)
{
    synth_init(1701u); synth_set_preset(preset); synth_demo_reset(1701u); synth_control(17u, density);
    for (unsigned i = 0; i < 4000u; ++i) synth_demo_render(block, 480u);
    return synth_generated_events();
}

static int test_population(void)
{
    for (unsigned p = 0; p < synth_preset_count(); ++p) {
        synth_init(1701u); synth_set_preset(p); synth_demo_reset(1701u); synth_control(17u, 0u);
        for (unsigned i = 0; i < 200u; ++i) {
            synth_demo_render(block, 480u);
            for (unsigned j = 0; j < 960u; ++j) CHECK(block[j] == 0.0f, "zero density exact silence");
        }
        CHECK(synth_generated_events() == 0u, "zero density no events");
        const uint64_t sparse = count_population(p, 24u);
        const uint64_t dense = count_population(p, 127u);
        const uint64_t max_steps = 1920000u / synth_grid_frames() + 1u;
        CHECK(dense > sparse * 2u, "density meaningfully controls population");
        CHECK(dense <= max_steps * 2u, "strict max two events per grid step");
        printf("population preset=%u seconds=40 sparse_events=%llu dense_events=%llu max_events=%llu\n", p,
               (unsigned long long)sparse, (unsigned long long)dense, (unsigned long long)(max_steps * 2u));
        checks += 4u;
    }
    return 0;
}

static int test_velocity_and_stability(void)
{
    synth_init(11u); synth_note_on(60u, 40u); const double quiet = render_energy(24000u);
    synth_init(11u); synth_note_on(60u, 120u); const double loud = render_energy(24000u);
    CHECK(loud > quiet * 8.8 && loud < quiet * 9.2, "velocity amplitude rather than unchecked population scaling");
    ++checks;
    for (unsigned p = 0; p < synth_preset_count(); ++p) {
        synth_init(735u); synth_set_preset(p); synth_demo_reset(735u);
        double energy = 0.0;
        for (unsigned i = 0; i < 6000u; ++i) {
            if (i == 1000u) synth_control(17u, 127u);
            if (i == 2000u) synth_control(1u, 127u);
            if (i == 3000u) synth_control(74u, 127u);
            if (i == 4000u) synth_control(71u, 127u);
            synth_demo_render(block, 480u);
            CHECK(verify_block(480u), "60-second dense evolving population finite and bounded");
            CHECK(synth_active_voices() <= SEED_CHOIR_VOICES, "long run voice capacity");
            for (unsigned j = 0; j < 960u; ++j) energy += (double)block[j] * (double)block[j];
        }
        CHECK(energy > 10.0, "each population preset audible");
        synth_control(7u, 0u);
        for (unsigned i = 0; i < 40u; ++i) synth_demo_render(block, 480u);
        for (unsigned j = 0; j < 960u; ++j) CHECK(fabs((double)block[j]) < 1e-7, "master volume smooths to silence");
        checks += 3u;
    }
    synth_init(12u); synth_set_preset(1u);
    for (unsigned i = 0; i < 8u; ++i) synth_note_on((uint8_t)(48u + i * 4u), 127u);
    double first = render_energy(48000u);
    for (unsigned i = 0; i < 12000u; ++i) { synth_render(block, 480u); CHECK(verify_block(480u), "120-second held oscillator norm stable"); }
    const double last = render_energy(48000u);
    CHECK(first > 0.0 && last > 0.0 && last < first * 1.1, "renormalized oscillators do not grow unbounded");
    ++checks;
    synth_init(713u); synth_set_preset(3u);
    for (unsigned i = 0; i < SEED_CHOIR_VOICES; ++i) synth_note_on((uint8_t)(48u + i * 4u), 127u);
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
    if (test_lifecycle() || test_partition_and_seed() || test_population() || test_velocity_and_stability() || test_fundamental()) return 1;
    printf("{\"specimen\":\"SYN-04A\",\"status\":\"PASS\",\"checks\":%u,\"native_peak\":%.9g,\"state_bytes\":%zu,\"physical\":\"NOT-RUN\"}\n", checks, largest_peak, synth_state_bytes());
    return 0;
}
