#include "../synth.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PI 3.1415926535897932384626433832795
static unsigned long long checks;
static unsigned failures;
static double observed_peak, corrected_residual, naive_residual, measured_hz;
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
    CHECK(synth_state_bytes() < 8192);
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

static void test_oscillator_oracle(void) {
    const unsigned n = 4096, cycles = 431;
    double error_plain = 0, error_blep = 0, dc = 0;
    double step = (double)cycles / n;
    unsigned harmonics = (unsigned)floor(.5 / step);
    for (unsigned i = 0; i < n; ++i) {
        double phase = fmod((double)i * step, 1.0);
        double ideal = 0;
        for (unsigned h = 1; h <= harmonics; ++h)
            ideal -= 2.0 / PI * sin(2 * PI * h * phase) / h;
        double plain = synth_test_oscillator(0, (float)phase, (float)step, .5f, 0);
        double corrected = synth_test_oscillator(0, (float)phase, (float)step, .5f, 1);
        error_plain += (plain - ideal) * (plain - ideal);
        error_blep += (corrected - ideal) * (corrected - ideal);
        dc += corrected;
    }
    naive_residual = sqrt(error_plain / n);
    corrected_residual = sqrt(error_blep / n);
    CHECK(corrected_residual < naive_residual * .60);
    CHECK(fabs(dc / n) < 1e-6);
    for (unsigned wave = 0; wave < 4; ++wave)
        for (unsigned i = 0; i < n; ++i) {
            float phase = (float)i / (float)n;
            float sample = synth_test_oscillator(wave, phase, .26f, .15f, 1);
            CHECK(isfinite(sample)); CHECK(fabsf(sample) < 2.f);
        }
}

static void test_filter_oracle(void) {
    float impulse[8192];
    const double cutoffs[] = {70, 1000, 10000};
    const double qs[] = {.7071067811865476, 3.0};
    const double frequencies[] = {20, 500, 3000, 15000};
    for (unsigned c = 0; c < 3; ++c) for (unsigned q = 0; q < 2; ++q) {
        synth_test_filter_impulse((float)cutoffs[c], (float)qs[q], impulse, 8192);
        for (unsigned f = 0; f < 4; ++f) {
            double re = 0, im = 0;
            for (unsigned i = 0; i < 8192; ++i) {
                double angle = 2 * PI * frequencies[f] * i / SYNTH_SAMPLE_RATE;
                re += impulse[i] * cos(angle); im -= impulse[i] * sin(angle);
                CHECK(isfinite(impulse[i]));
            }
            double normalized = tan(PI * frequencies[f] / SYNTH_SAMPLE_RATE) /
                                tan(PI * cutoffs[c] / SYNTH_SAMPLE_RATE);
            double expected = 1.0 / hypot(1.0 - normalized * normalized, normalized / qs[q]);
            CHECK(fabs(hypot(re, im) - expected) < .0025);
        }
    }
}

static void test_envelope_oracle(void) {
    float envelope[3600];
    synth_test_envelope(.01f, .02f, .25f, .03f, 2000, envelope, 3600);
    CHECK(fabs(envelope[239] - .5) < .0001);
    CHECK(fabs(envelope[479] - 1.0) < .0001);
    CHECK(fabs(envelope[1442] - .25) < .0001);
    CHECK(fabs(envelope[2719] - .125) < .0001);
    CHECK(envelope[3450] == 0.f);
    for (unsigned i = 0; i < 3600; ++i) CHECK(envelope[i] >= 0.f && envelope[i] <= 1.f);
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
    synth_init(2); synth_set_preset(4); synth_note_on(69, 127);
    double loud = advance(48000);
    synth_init(2); synth_set_preset(4); synth_note_on(69, 32);
    double soft = advance(48000);
    CHECK(loud > soft * 20.0);
}

static void test_pitch(void) {
    float pcm[96000];
    synth_init(29); synth_set_preset(4); synth_note_on(69, 100);
    advance(48000); synth_render(pcm, 48000);
    double first = 0, last = 0;
    unsigned crossings = 0;
    for (unsigned i = 1; i < 48000; ++i) {
        double a = pcm[(i - 1) * 2], b = pcm[i * 2];
        if (a < 0 && b >= 0) {
            double t = (double)(i - 1) - a / (b - a);
            if (!crossings) first = t;
            last = t; ++crossings;
        }
    }
    CHECK(crossings >= 439 && crossings <= 441);
    measured_hz = (crossings - 1u) * SYNTH_SAMPLE_RATE / (last - first);
    CHECK(fabs(measured_hz - 440.0) < .08);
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
    test_silence_and_api(); test_oscillator_oracle(); test_filter_oracle();
    test_envelope_oracle(); test_lifecycle(); test_pitch(); test_demo_partition();
    test_panic_stops_demo(); test_retrigger_storm(); test_adversarial_stability();
    printf("{\"specimen\":\"SYN-01A\",\"checks\":%llu,\"failures\":%u,"
           "\"peak\":%.9g,\"measured_A4_hz\":%.9g,\"naive_saw_reference_rms_error\":%.9g,"
           "\"polyblep_reference_rms_error\":%.9g,\"state_bytes\":%zu,"
           "\"physical\":\"NOT-RUN\"}\n", checks, failures, observed_peak, measured_hz,
           naive_residual, corrected_residual, synth_state_bytes());
    return failures ? 1 : 0;
}
