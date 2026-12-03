#include "tts_frontend.h"
#include "microvox.h"
#include "lpc_speak.h"

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <time.h>
#endif

#define PACKET_FRAMES 48u
#define SAMPLE_RATE 48000u
#define MAX_PACKET_COUNT 200000u

#ifdef TTS_CANDIDATE_TANH
#define VARIANT_NAME "q15_tanh_lut"
#else
#define VARIANT_NAME "float_reference"
#endif

static int monotonic_ns(uint64_t *out_ns) {
    if (!out_ns) return 0;
#ifdef _WIN32
    static uint64_t frequency = 0u;
    LARGE_INTEGER counter;
    if (frequency == 0u) {
        LARGE_INTEGER f;
        if (!QueryPerformanceFrequency(&f) || f.QuadPart <= 0) return 0;
        frequency = (uint64_t)f.QuadPart;
    }
    if (!QueryPerformanceCounter(&counter) || counter.QuadPart < 0) return 0;
    {
        const uint64_t ticks = (uint64_t)counter.QuadPart;
        *out_ns = (ticks / frequency) * 1000000000u +
                  ((ticks % frequency) * 1000000000u) / frequency;
    }
#else
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0 || value.tv_sec < 0 ||
        value.tv_nsec < 0 || value.tv_nsec >= 1000000000L) return 0;
    *out_ns = (uint64_t)value.tv_sec * 1000000000u + (uint64_t)value.tv_nsec;
#endif
    return 1;
}

static int parse_int(const char *text, int low, int high, int *out) {
    char *end = NULL;
    long value;
    if (!text || !*text || !out) return 0;
    value = strtol(text, &end, 10);
    if (*end || value < low || value > high) return 0;
    *out = (int)value;
    return 1;
}

static int write_f32le(FILE *file, float value) {
    uint32_t bits;
    unsigned char bytes[4];
    memcpy(&bits, &value, sizeof(bits));
    bytes[0] = (unsigned char)(bits & 0xffu);
    bytes[1] = (unsigned char)((bits >> 8u) & 0xffu);
    bytes[2] = (unsigned char)((bits >> 16u) & 0xffu);
    bytes[3] = (unsigned char)((bits >> 24u) & 0xffu);
    return fwrite(bytes, 1u, sizeof(bytes), file) == sizeof(bytes);
}

static int16_t quantize_s16(float value) {
    if (value > 0.999f) value = 0.999f;
    if (value < -0.999f) value = -0.999f;
    return (int16_t)lrintf(value * 32767.0f);
}

static int write_s16le(FILE *file, int16_t value) {
    const uint16_t bits = (uint16_t)value;
    const unsigned char bytes[2] = {
        (unsigned char)(bits & 0xffu), (unsigned char)(bits >> 8u)
    };
    return fwrite(bytes, 1u, sizeof(bytes), file) == sizeof(bytes);
}

static int render_packets(const char *engine, const tts_plan_t *plan,
                         int rate, int pitch, int stress, int voice,
                         unsigned warmups, unsigned rounds, FILE *float_file,
                         FILE *pcm_file, FILE *timing_file,
                         uint64_t packet_count) {
    float samples[PACKET_FRAMES];
    const size_t frame_count = (size_t)packet_count * PACKET_FRAMES;
    float *baseline = (float *)malloc(frame_count * sizeof(*baseline));
    if (!baseline) return 0;
    for (unsigned round = 0u; round < warmups + rounds; ++round) {
        const int measure = round >= warmups;
        const unsigned measured_round = measure ? round - warmups : 0u;
        if (strcmp(engine, "microvox") == 0) {
            microvox_t state;
            const microvox_settings_t settings = {rate, pitch, stress, voice};
            microvox_init(&state, SAMPLE_RATE);
            if (!microvox_start(&state, plan, &settings)) { free(baseline); return 0; }
            for (uint64_t packet = 0u; packet < packet_count; ++packet) {
                uint64_t start, end;
                if (!monotonic_ns(&start)) {
                    fprintf(stderr, "monotonic clock read failed before packet %llu\n",
                            (unsigned long long)packet);
                    free(baseline);
                    return 0;
                }
                const size_t written = microvox_render(&state, samples, PACKET_FRAMES);
                if (!monotonic_ns(&end)) {
                    fprintf(stderr, "monotonic clock read failed after packet %llu\n",
                            (unsigned long long)packet);
                    free(baseline);
                    return 0;
                }
                if (end < start) {
                    fprintf(stderr, "monotonic clock regressed at packet %llu\n",
                            (unsigned long long)packet);
                    free(baseline);
                    return 0;
                }
                if (written != PACKET_FRAMES) { free(baseline); return 0; }
                for (unsigned i = 0u; i < PACKET_FRAMES; ++i) {
                    if (!isfinite(samples[i])) { free(baseline); return 0; }
                }
                if (measure) {
                    if (fprintf(timing_file, "%s,%u,%llu,%llu\n", VARIANT_NAME, measured_round,
                                (unsigned long long)packet,
                                (unsigned long long)(end - start)) < 0) { free(baseline); return 0; }
                    if (measured_round == 0u) {
                        for (unsigned i = 0u; i < PACKET_FRAMES; ++i) {
                            baseline[(size_t)packet * PACKET_FRAMES + i] = samples[i];
                            if (!write_f32le(float_file, samples[i]) ||
                                !write_s16le(pcm_file, quantize_s16(samples[i]))) { free(baseline); return 0; }
                        }
                    } else for (unsigned i = 0u; i < PACKET_FRAMES; ++i) {
                        if (samples[i] != baseline[(size_t)packet * PACKET_FRAMES + i]) {
                            fprintf(stderr, "non-deterministic sample at packet %llu frame %u\n",
                                    (unsigned long long)packet, i);
                            free(baseline);
                            return 0;
                        }
                    }
                }
            }
        } else if (strcmp(engine, "lpc") == 0) {
            lpc_speak_t state;
            const lpc_speak_settings_t settings = {rate, pitch, stress, voice};
            lpc_speak_init(&state, SAMPLE_RATE);
            if (!lpc_speak_start(&state, plan, &settings)) { free(baseline); return 0; }
            for (uint64_t packet = 0u; packet < packet_count; ++packet) {
                uint64_t start, end;
                if (!monotonic_ns(&start)) {
                    fprintf(stderr, "monotonic clock read failed before packet %llu\n",
                            (unsigned long long)packet);
                    free(baseline);
                    return 0;
                }
                const size_t written = lpc_speak_render(&state, samples, PACKET_FRAMES);
                if (!monotonic_ns(&end)) {
                    fprintf(stderr, "monotonic clock read failed after packet %llu\n",
                            (unsigned long long)packet);
                    free(baseline);
                    return 0;
                }
                if (end < start) {
                    fprintf(stderr, "monotonic clock regressed at packet %llu\n",
                            (unsigned long long)packet);
                    free(baseline);
                    return 0;
                }
                if (written != PACKET_FRAMES) { free(baseline); return 0; }
                for (unsigned i = 0u; i < PACKET_FRAMES; ++i) {
                    if (!isfinite(samples[i])) { free(baseline); return 0; }
                }
                if (measure) {
                    if (fprintf(timing_file, "%s,%u,%llu,%llu\n", VARIANT_NAME, measured_round,
                                (unsigned long long)packet,
                                (unsigned long long)(end - start)) < 0) { free(baseline); return 0; }
                    if (measured_round == 0u) {
                        for (unsigned i = 0u; i < PACKET_FRAMES; ++i) {
                            baseline[(size_t)packet * PACKET_FRAMES + i] = samples[i];
                            if (!write_f32le(float_file, samples[i]) ||
                                !write_s16le(pcm_file, quantize_s16(samples[i]))) { free(baseline); return 0; }
                        }
                    } else for (unsigned i = 0u; i < PACKET_FRAMES; ++i) {
                        if (samples[i] != baseline[(size_t)packet * PACKET_FRAMES + i]) {
                            fprintf(stderr, "non-deterministic sample at packet %llu frame %u\n",
                                    (unsigned long long)packet, i);
                            free(baseline);
                            return 0;
                        }
                    }
                }
            }
        } else {
            free(baseline);
            return 0;
        }
    }
    free(baseline);
    return 1;
}

int main(int argc, char **argv) {
    const char *engine = NULL, *mode = NULL, *payload = NULL;
    const char *float_path = NULL, *pcm_path = NULL, *timing_path = NULL;
    int rate = 100, pitch = 0, stress = 100, voice = 1, rounds = 7, warmups = 1;
    tts_plan_t plan;
    tts_parse_result_t parse_result;
    uint64_t packet_count = 0u;
    FILE *float_file = NULL, *pcm_file = NULL, *timing_file = NULL;
    int result = 1;

    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--engine") == 0 && i + 1 < argc) engine = argv[++i];
        else if (strcmp(argv[i], "--mode") == 0 && i + 1 < argc) mode = argv[++i];
        else if (strcmp(argv[i], "--payload") == 0 && i + 1 < argc) payload = argv[++i];
        else if (strcmp(argv[i], "--float-out") == 0 && i + 1 < argc) float_path = argv[++i];
        else if (strcmp(argv[i], "--pcm-out") == 0 && i + 1 < argc) pcm_path = argv[++i];
        else if (strcmp(argv[i], "--timings-out") == 0 && i + 1 < argc) timing_path = argv[++i];
        else if (strcmp(argv[i], "--rate") == 0 && i + 1 < argc && parse_int(argv[++i], 50, 200, &rate)) { }
        else if (strcmp(argv[i], "--pitch") == 0 && i + 1 < argc && parse_int(argv[++i], -1200, 1200, &pitch)) { }
        else if (strcmp(argv[i], "--stress") == 0 && i + 1 < argc && parse_int(argv[++i], 50, 200, &stress)) { }
        else if (strcmp(argv[i], "--voice") == 0 && i + 1 < argc && parse_int(argv[++i], 0, 3, &voice)) { }
        else if (strcmp(argv[i], "--rounds") == 0 && i + 1 < argc && parse_int(argv[++i], 1, 100, &rounds)) { }
        else if (strcmp(argv[i], "--warmups") == 0 && i + 1 < argc && parse_int(argv[++i], 0, 20, &warmups)) { }
        else { fprintf(stderr, "invalid argument at %s\n", argv[i]); return 2; }
    }
    if (!engine || !mode || !payload || !float_path || !pcm_path || !timing_path) {
        fprintf(stderr, "required arguments missing\n");
        return 2;
    }
    if (strcmp(mode, "text") == 0) parse_result = tts_plan_text(&plan, payload);
    else if (strcmp(mode, "phonemes") == 0) parse_result = tts_plan_phonemes(&plan, payload);
    else { fprintf(stderr, "invalid mode\n"); return 2; }
    if (parse_result != TTS_PARSE_OK) {
        fprintf(stderr, "parse error: %d\n", (int)parse_result);
        return 3;
    }

    for (unsigned i = 0u; i < plan.count; ++i) {
        unsigned clamped_rate = rate < 50 ? 50u : (rate > 200 ? 200u : (unsigned)rate);
        uint64_t ms = (uint64_t)plan.units[i].duration_ms * 100u / clamped_rate;
        if (ms < 12u) ms = 12u;
        packet_count += ms;
    }
    if (packet_count == 0u || packet_count > MAX_PACKET_COUNT) {
        fprintf(stderr, "packet count out of bounds: %llu\n", (unsigned long long)packet_count);
        return 4;
    }

    float_file = fopen(float_path, "wb");
    pcm_file = fopen(pcm_path, "wb");
    timing_file = fopen(timing_path, "wb");
    if (!float_file || !pcm_file || !timing_file) {
        fprintf(stderr, "could not open one or more outputs\n");
        result = 5;
        goto cleanup;
    }
    if (fprintf(timing_file, "variant,round,packet,render_ns\n") < 0) goto cleanup;
    if (!render_packets(engine, &plan, rate, pitch, stress, voice,
                        (unsigned)warmups, (unsigned)rounds, float_file,
                        pcm_file, timing_file, packet_count)) {
        fprintf(stderr, "render failed\n");
        result = 6;
        goto cleanup;
    }
    result = 0;

cleanup:
    if (float_file && fclose(float_file) != 0) result = 7;
    if (pcm_file && fclose(pcm_file) != 0) result = 7;
    if (timing_file && fclose(timing_file) != 0) result = 7;
    if (result != 0) {
        remove(float_path);
        remove(pcm_path);
        remove(timing_path);
    }
    return result;
}
