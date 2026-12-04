#include "../synth.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PI 3.1415926535897932384626433832795
static unsigned long long checks;
static unsigned failures;
static double observed_peak, linear_error, nearest_error, max_tuning_cents, out_of_band_peak;
#define CHECK(condition) do { ++checks; if (!(condition)) { ++failures; \
    fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #condition); } } while (0)

static double validate(const float *pcm, size_t frames) {
    double energy = 0;
    for (size_t i = 0; i < frames * 2; ++i) {
        CHECK(isfinite(pcm[i])); CHECK(fabs(pcm[i]) < .791);
        double magnitude = fabs(pcm[i]);
        if (magnitude > observed_peak) observed_peak = magnitude;
        energy += (double)pcm[i] * pcm[i];
    }
    return energy;
}

static double advance(size_t frames) {
    float block[256];
    double energy = 0;
    while (frames) {
        size_t count = frames < 128 ? frames : 128;
        synth_render(block, count);
        energy += validate(block, count);
        frames -= count;
    }
    return energy;
}

static void test_silence_and_api(void) {
    float pcm[256];
    synth_init(17);
    CHECK(synth_preset_count() == 5);
    CHECK(synth_state_bytes() >= 14392 && synth_state_bytes() < 20000);
    for (unsigned p = 0; p < synth_preset_count(); ++p) {
        CHECK(strlen(synth_preset_name(p)) > 4);
        for (unsigned q = 0; q < p; ++q) CHECK(strcmp(synth_preset_name(p), synth_preset_name(q)) != 0);
    }
    synth_render(NULL, 99); synth_render(pcm, 0);
    synth_note_on(255, 127); synth_note_off(255);
    CHECK(synth_active_voices() == 0);
    synth_render(pcm, 128);
    for (unsigned i = 0; i < 256; ++i) CHECK(pcm[i] == 0.f);
    synth_set_preset(99999);
    synth_note_on(60, 255); advance(2000); synth_panic();
    synth_render(pcm, 128);
    for (unsigned i = 0; i < 256; ++i) CHECK(pcm[i] == 0.f);
    CHECK(synth_active_voices() == 0);
}

static void test_sine_interpolation_oracle(void) {
    synth_init(38);
    double e_linear = 0, e_nearest = 0;
    const unsigned count = 10007;
    for (unsigned i = 0; i < count; ++i) {
        uint32_t phase = (uint32_t)(((uint64_t)i << 32) / count);
        double expected = sin(2 * PI * (double)phase / 4294967296.0);
        double linear = synth_test_lookup(0, 6, phase, 1);
        double nearest = synth_test_lookup(0, 6, phase, 0);
        CHECK(fabs(linear - expected) < .000095);
        e_linear += (linear - expected) * (linear - expected);
        e_nearest += (nearest - expected) * (nearest - expected);
    }
    linear_error = sqrt(e_linear / count); nearest_error = sqrt(e_nearest / count);
    CHECK(linear_error < .00006);
    CHECK(nearest_error > .008);
    CHECK(linear_error < nearest_error * .01);
}

static void test_spectral_banks(void) {
    synth_init(17);
    for (unsigned shape = 0; shape < 4; ++shape) for (unsigned bank = 0; bank < 7; ++bank) {
        unsigned limit = synth_test_harmonics(bank);
        CHECK(limit == (64u >> bank));
        double mean = 0;
        for (unsigned i = 0; i < 256; ++i) mean += synth_test_lookup(shape, bank, i << 24, 1);
        CHECK(fabs(mean / 256) < .00003);
        for (unsigned h = limit + 1u; h < 128u; ++h) {
            double real = 0, imaginary = 0;
            for (unsigned i = 0; i < 256; ++i) {
                double sample = synth_test_lookup(shape, bank, i << 24, 1);
                double angle = 2 * PI * h * i / 256;
                real += sample * cos(angle); imaginary -= sample * sin(angle);
            }
            double amplitude = 2 * hypot(real, imaginary) / 256;
            if (amplitude > out_of_band_peak) out_of_band_peak = amplitude;
            CHECK(amplitude < .00004);
        }
        for (unsigned i = 0; i < 128; ++i) {
            double frequency = 440.0 * pow(2, ((double)i - 69) / 12);
            unsigned selected = synth_test_bank((float)frequency);
            CHECK(selected < 7);
            CHECK(synth_test_harmonics(selected) * frequency < .45 * SYNTH_SAMPLE_RATE + .01);
        }
    }
}

static void test_morph_and_phase(void) {
    synth_init(37);
    for (unsigned note = 0; note < 128; ++note) {
        double frequency = synth_test_phase_increment(note) * (double)SYNTH_SAMPLE_RATE / 4294967296.0;
        double reference = 440.0 * pow(2.0, ((double)note - 69) / 12);
        double cents = 1200 * fabs(log(frequency / reference) / log(2.0));
        if (cents > max_tuning_cents) max_tuning_cents = cents;
        CHECK(cents < .0013);
    }
    CHECK(synth_test_phase_increment(999) == 0);
    for (unsigned bank = 0; bank < 7; ++bank) for (unsigned i = 0; i < 256; ++i) {
        uint32_t phase = (i << 24) + 182744u;
        for (unsigned boundary = 1; boundary < 3; ++boundary) {
            float a = synth_test_morph((float)boundary - .00001f, bank, phase);
            float b = synth_test_morph((float)boundary + .00001f, bank, phase);
            CHECK(fabsf(a - b) < .00004f);
        }
        CHECK(synth_test_morph(-100.f, bank, phase) == synth_test_lookup(0, bank, phase, 1));
        CHECK(synth_test_morph(100.f, bank, phase) == synth_test_lookup(3, bank, phase, 1));
    }
    for (unsigned shape = 0; shape < 4; ++shape) for (unsigned bank = 0; bank < 7; ++bank) {
        float before = synth_test_lookup(shape, bank, UINT32_MAX, 1);
        float after = synth_test_lookup(shape, bank, 0, 1);
        CHECK(fabsf(before - after) < .000001f);
    }
}

static void test_lifecycle(void) {
    float frame[2], before[2];
    for (unsigned p = 0; p < synth_preset_count(); ++p) {
        synth_init(101); synth_set_preset(p); synth_note_on(69, 100);
        CHECK(synth_active_voices() == 1);
        CHECK(advance(48000) > .01);
        synth_render(before, 1);
        synth_note_on(69, 100); synth_render(frame, 1);
        CHECK(fabs(frame[0] - before[0]) < .005);
        CHECK(fabs(frame[1] - before[1]) < .005);
        CHECK(synth_active_voices() == 1);
        synth_note_on(69, 0); advance(3u * SYNTH_SAMPLE_RATE);
        CHECK(synth_active_voices() == 0);
        synth_control(64, 127); synth_note_on(60, 90); advance(5000); synth_note_off(60);
        advance(3u * SYNTH_SAMPLE_RATE); CHECK(synth_active_voices() == 1);
        synth_control(64, 0); advance(3u * SYNTH_SAMPLE_RATE);
        CHECK(synth_active_voices() == 0);
        for (unsigned n = 24; n < 100; ++n) {
            synth_note_on((uint8_t)n, 127); advance(97);
            CHECK(synth_active_voices() <= SYNTH_MAX_VOICES);
        }
        CHECK(synth_active_voices() == SYNTH_MAX_VOICES);
        synth_control(123, 0); advance(3u * SYNTH_SAMPLE_RATE);
        CHECK(synth_active_voices() == 0);
    }
    synth_init(2); synth_set_preset(1); synth_note_on(69, 127);
    double loud = advance(48000);
    synth_init(2); synth_set_preset(1); synth_note_on(69, 32);
    double soft = advance(48000);
    CHECK(loud > soft * 10.0);
}

static void test_demo_partition(void) {
    const size_t frames = 144007;
    float *whole = malloc(frames * 2 * sizeof(float));
    float *split = malloc(frames * 2 * sizeof(float));
    CHECK(whole != NULL && split != NULL);
    if (!whole || !split) exit(2);
    for (unsigned p = 0; p < synth_preset_count(); ++p) {
        synth_init(419); synth_set_preset(p); synth_demo_reset(419);
        synth_demo_render(whole, frames);
        synth_demo_reset(419);
        size_t position = 0;
        while (position < frames) {
            size_t n = 1 + (position * 37 + 13) % 509;
            if (n > frames - position) n = frames - position;
            synth_demo_render(split + position * 2, n); position += n;
        }
        CHECK(memcmp(whole, split, frames * 2 * sizeof(float)) == 0);
        CHECK(validate(whole, frames) > .1);
        synth_demo_reset(420); synth_demo_render(split, frames);
        CHECK(memcmp(whole, split, frames * 2 * sizeof(float)) != 0);
    }
    free(whole); free(split);
}

static void test_panic_stops_demo(void) {
    float block[194];
    for (unsigned p = 0; p < synth_preset_count(); ++p) {
        synth_init(17); synth_set_preset(p); synth_demo_reset(17);
        synth_demo_render(block, 97);
        synth_panic();
        /* More than two event periods: panic must stop future scheduling. */
        for (unsigned j = 0; j < 400; ++j) {
            synth_demo_render(block, 97);
            for (unsigned k = 0; k < 194; ++k) CHECK(block[k] == 0.f);
        }
        CHECK(synth_active_voices() == 0);
        synth_demo_reset(17); synth_demo_render(block, 97);
        CHECK(synth_active_voices() > 0);
        synth_control(123, 0);
        for (unsigned j = 0; j < 1500; ++j) synth_demo_render(block, 97);
        CHECK(synth_active_voices() == 0);
        for (unsigned k = 0; k < 194; ++k) CHECK(block[k] == 0.f);
    }
}

static void test_retrigger_storm(void) {
    float initial[2], frame[2];
    synth_init(1); synth_set_preset(3); synth_note_on(60, 127);
    synth_render(initial, 1);
    float initial_internal_peak = synth_test_voice_output_peak();
    for (unsigned i = 0; i < 1000000; ++i) {
        synth_note_on(60, 127); synth_render(frame, 1);
        if ((i & 4095u) == 0u) {
            /* First transition sample is exactly the previously held output.
             * Recursive additive tails would grow despite the final limiter. */
            CHECK(fabsf(frame[0] - initial[0]) < .000001f);
            CHECK(fabsf(frame[1] - initial[1]) < .000001f);
            CHECK(synth_test_voice_output_peak() <= initial_internal_peak + .000001f);
        }
    }
    CHECK(synth_active_voices() == 1);
    CHECK(synth_test_voice_output_peak() <= initial_internal_peak + .000001f);
    CHECK(advance(48000) > .01);
    synth_panic(); synth_render(frame, 1);
    CHECK(frame[0] == 0.f && frame[1] == 0.f);
}

static void test_adversarial_stability(void) {
    float block[194];
    for (unsigned p = 0; p < synth_preset_count(); ++p) {
        synth_init(91); synth_set_preset(p);
        for (unsigned step = 0; step < 5000; ++step) {
            if (!(step % 3)) synth_note_on((uint8_t)((step * 29) % 128), (uint8_t)(1 + step % 127));
            if (!(step % 5)) synth_note_off((uint8_t)((step * 17) % 128));
            if (!(step % 37)) {
                synth_control(74, (step & 1) ? 0 : 127);
                synth_control(71, (step & 2) ? 0 : 127);
                synth_control(1, 127); synth_control(7, 127);
            }
            if (!(step % 127)) synth_control(64, (step & 1) ? 0 : 127);
            synth_render(block, 97); validate(block, 97);
            CHECK(synth_active_voices() <= SYNTH_MAX_VOICES);
        }
        synth_panic(); synth_render(block, 97);
        for (unsigned i = 0; i < 194; ++i) CHECK(block[i] == 0.f);
    }
}

int main(void) {
    test_silence_and_api(); test_sine_interpolation_oracle(); test_spectral_banks();
    test_morph_and_phase(); test_lifecycle(); test_demo_partition();
    test_panic_stops_demo(); test_retrigger_storm(); test_adversarial_stability();
    printf("{\"specimen\":\"SYN-01B\",\"checks\":%llu,\"failures\":%u,"
           "\"peak\":%.9g,\"linear_sine_rms_error\":%.9g,\"nearest_sine_rms_error\":%.9g,"
           "\"max_phase_tuning_error_cents\":%.9g,\"table_out_of_band_peak\":%.9g,"
           "\"state_bytes\":%zu,\"physical\":\"NOT-RUN\"}\n", checks, failures, observed_peak,
           linear_error, nearest_error, max_tuning_cents, out_of_band_peak, synth_state_bytes());
    return failures ? 1 : 0;
}
