// SPDX-License-Identifier: MIT
#include "dsp.hpp"
#include "reference.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <vector>

namespace {
unsigned checks = 0;
unsigned failures = 0;

void check(bool condition, const char* name) {
    ++checks;
    if (!condition) ++failures;
    std::cout << (condition ? "PASS " : "FAIL ") << name << '\n';
}

uint32_t random_state = 0x11C04A55u;
uint32_t random_u32() {
    random_state ^= random_state << 13;
    random_state ^= random_state >> 17;
    random_state ^= random_state << 5;
    return random_state;
}

std::vector<int16_t> full_range(std::size_t frames) {
    std::vector<int16_t> result(frames * 2);
    for (std::size_t i = 0; i < frames; ++i) {
        result[2*i] = static_cast<int16_t>(static_cast<int32_t>(random_u32() & 0xffffu) - 32768);
        result[2*i+1] = static_cast<int16_t>(static_cast<int32_t>(random_u32() & 0xffffu) - 32768);
    }
    return result;
}

double channel_rms(const int16_t* samples, std::size_t frames, unsigned channel) {
    long double sum = 0.0L;
    for (std::size_t i = 0; i < frames; ++i) {
        const long double x = samples[2*i + channel];
        sum += x * x;
    }
    return std::sqrt(static_cast<double>(sum / frames));
}
}

int main() {
    using fx11::Engine;
    using fx11::Params;

    // Null is tolerated for a zero-frame request. It is also a safe no-op for
    // invalid nonzero requests; callers must still provide complete buffers.
    Engine no_op;
    no_op.process(nullptr, nullptr, 0);
    no_op.process(nullptr, nullptr, 12);
    check(no_op.finite_state(), "zero-frame and invalid-null requests do not mutate state");

    constexpr std::size_t exhaustive_frames = 65536;
    std::vector<int16_t> every_code(exhaustive_frames * 2);
    for (std::size_t i = 0; i < exhaustive_frames; ++i) {
        every_code[2*i] = static_cast<int16_t>(static_cast<int32_t>(i) - 32768);
        every_code[2*i+1] = static_cast<int16_t>(32767 - static_cast<int32_t>(i));
    }
    std::vector<int16_t> copied(every_code.size());
    Engine bypass;
    bypass.set_bypass(true);
    bypass.process(every_code.data(), copied.data(), exhaustive_frames);
    check(copied == every_code, "hard bypass preserves all PCM16 codes and channel order");
    auto in_place = every_code;
    bypass.process(in_place.data(), in_place.data(), exhaustive_frames);
    check(in_place == every_code, "hard bypass supports exact in-place processing");

    Params dry;
    dry.mix = 0.0f; dry.output = 1.0f;
    bypass.set_bypass(false);
    bypass.set_params(dry, true);
    bypass.reset();
    bypass.process(every_code.data(), copied.data(), exhaustive_frames);
    check(copied == every_code, "zero wet mix at unity output is sample exact over PCM16 domain");

    // Linked detector: a loud left channel must reduce the quiet right channel
    // by the same stereo gain, unlike an independent right-channel detector.
    Params link_params;
    link_params.threshold_db = -18.0f; link_params.ratio = 4.0f; link_params.knee_db = 0.0f;
    link_params.attack_ms = 0.5f; link_params.release_ms = 150.0f;
    link_params.makeup_db = 0.0f; link_params.mix = 1.0f; link_params.output = 1.0f;
    constexpr std::size_t linked_frames = 12000;
    std::vector<int16_t> linked(linked_frames * 2), right_only(linked_frames * 2);
    for (std::size_t i = 0; i < linked_frames; ++i) {
        linked[2*i] = 29491; linked[2*i+1] = 1638;
        right_only[2*i] = 0; right_only[2*i+1] = 1638;
    }
    std::vector<int16_t> linked_out(linked.size()), right_out(right_only.size());
    Engine linked_engine, right_engine;
    linked_engine.set_params(link_params, true); linked_engine.reset();
    right_engine.set_params(link_params, true); right_engine.reset();
    linked_engine.process(linked.data(), linked_out.data(), linked_frames);
    right_engine.process(right_only.data(), right_out.data(), linked_frames);
    const int linked_right = std::abs(static_cast<int>(linked_out[2*(linked_frames-1)+1]));
    const int independent_right = std::abs(static_cast<int>(right_out[2*(linked_frames-1)+1]));
    check(linked_right < independent_right / 2,
          "loud left channel applies compression gain to quiet right channel");
    const double left_gain = std::abs(static_cast<double>(linked_out[2*(linked_frames-1)])) / 29491.0;
    const double right_gain = std::abs(static_cast<double>(linked_out[2*(linked_frames-1)+1])) / 1638.0;
    check(std::abs(left_gain - right_gain) < 0.002,
          "stereo-linked detector applies matching settled gain to both channels");

    // The attack detector moves toward a high input, so sustained output falls
    // after the transient. A later quiet signal recovers as the release decays.
    Params envelope_params = link_params;
    envelope_params.attack_ms = 25.0f; envelope_params.release_ms = 180.0f;
    Engine envelope_engine;
    envelope_engine.set_params(envelope_params, true); envelope_engine.reset();
    constexpr std::size_t high_frames = 24000;
    std::vector<int16_t> high(high_frames * 2, 29491), high_out(high.size());
    envelope_engine.process(high.data(), high_out.data(), high_frames);
    const int attack_start = std::abs(static_cast<int>(high_out[0]));
    const int attack_settled = std::abs(static_cast<int>(high_out[2*(high_frames-1)]));
    check(attack_settled < attack_start * 3 / 4,
          "attack reduces sustained level after initial transient");
    constexpr std::size_t low_frames = 48000;
    std::vector<int16_t> low(low_frames * 2, 1638), low_out(low.size());
    envelope_engine.process(low.data(), low_out.data(), low_frames);
    const int release_start = std::abs(static_cast<int>(low_out[0]));
    const int release_settled = std::abs(static_cast<int>(low_out[2*(low_frames-1)]));
    check(release_settled > release_start * 2,
          "release recovers quiet signal after sustained compression");

    // Independent double renderer: production uses float amplitude-dB and
    // exp2 gain; reference uses double power-dB and pow(10, dB/20).
    Params oracle_params;
    oracle_params.threshold_db = -24.0f; oracle_params.ratio = 6.5f;
    oracle_params.knee_db = 9.0f; oracle_params.attack_ms = 7.25f;
    oracle_params.release_ms = 230.0f; oracle_params.makeup_db = 4.5f;
    oracle_params.mix = 0.73f; oracle_params.output = 0.91f;
    constexpr std::size_t oracle_frames = 48000;
    auto oracle_input = full_range(oracle_frames);
    std::vector<int16_t> actual(oracle_input.size()), expected(oracle_input.size());
    Engine production;
    production.set_params(oracle_params, true); production.reset();
    fx11_reference::Params reference_params;
    reference_params.threshold_db = oracle_params.threshold_db;
    reference_params.ratio = oracle_params.ratio;
    reference_params.knee_db = oracle_params.knee_db;
    reference_params.attack_ms = oracle_params.attack_ms;
    reference_params.release_ms = oracle_params.release_ms;
    reference_params.makeup_db = oracle_params.makeup_db;
    reference_params.mix = oracle_params.mix;
    reference_params.output = oracle_params.output;
    fx11_reference::Renderer reference(reference_params);
    production.process(oracle_input.data(), actual.data(), oracle_frames);
    reference.process(oracle_input.data(), expected.data(), oracle_frames);
    int max_error = 0;
    uint64_t mismatches_over_two = 0;
    for (std::size_t i = 0; i < actual.size(); ++i) {
        const int error = std::abs(static_cast<int>(actual[i]) - static_cast<int>(expected[i]));
        max_error = std::max(max_error, error);
        if (error > 2) ++mismatches_over_two;
    }
    check(max_error <= 2 && mismatches_over_two == 0,
          "float production matches independent double reference within two PCM codes");
    std::cout << "METRIC double_reference_max_pcm_error " << max_error
              << " samples_over_two_codes " << mismatches_over_two << '\n';

    // Segmentation and reset invariance use a nonperiodic stereo workload.
    const auto segmentation_input = full_range(12000);
    std::vector<int16_t> block_output(segmentation_input.size()), split_output(segmentation_input.size());
    Engine block_engine, split_engine;
    block_engine.set_params(oracle_params, true); split_engine.set_params(oracle_params, true);
    block_engine.reset(); split_engine.reset();
    block_engine.process(segmentation_input.data(), block_output.data(), 12000);
    std::size_t offset = 0;
    for (std::size_t n : {1u, 17u, 48u, 511u, 1000u, 2400u, 8023u}) {
        split_engine.process(segmentation_input.data() + 2*offset, split_output.data() + 2*offset, n);
        offset += n;
    }
    check(offset == 12000 && block_output == split_output,
          "arbitrary complete-frame segmentation is deterministic");
    split_engine.reset();
    split_engine.process(segmentation_input.data(), split_output.data(), 12000);
    check(split_output == block_output, "reset restores deterministic detector and control state");
    auto inplace = segmentation_input;
    split_engine.reset();
    split_engine.process(inplace.data(), inplace.data(), 12000);
    check(inplace == block_output, "exact in-place output equals out-of-place output");

    // All presets are useful transformations while fresh silence remains exact.
    bool silence = true, transformed = true, finite = true;
    std::vector<int16_t> zeros(48000 * 2, 0), silent_out(zeros.size());
    auto aud = full_range(48000);
    std::vector<int16_t> aud_out(aud.size());
    for (unsigned preset = 0; preset < Engine::preset_count; ++preset) {
        Engine candidate;
        candidate.set_preset(preset); candidate.reset();
        candidate.process(zeros.data(), silent_out.data(), 48000);
        silence = silence && std::all_of(silent_out.begin(), silent_out.end(), [](int16_t x) { return x == 0; });
        candidate.reset(); candidate.process(aud.data(), aud_out.data(), 48000);
        transformed = transformed && aud_out != aud;
        finite = finite && candidate.finite_state() && !candidate.has_subnormal_state();
    }
    check(silence, "all presets retain exact digital silence after reset");
    check(transformed, "all three presets produce measurable dynamics processing");
    check(finite, "preset processing retains finite non-subnormal state");

    // Exercise the no-lookahead worst case: a full-scale attack burst arrives
    // before the linked detector can reduce gain. Shipped outputs must retain
    // a small digital margin, including while preset controls glide.
    constexpr std::size_t burst_frames = 12000;
    std::vector<int16_t> full_scale_burst(burst_frames * 2);
    for (std::size_t i = 0; i < burst_frames; ++i) {
        full_scale_burst[2*i] = (i & 1) ? 32767 : -32768;
        full_scale_burst[2*i+1] = (i & 1) ? -32768 : 32767;
    }
    auto peak_value = [](const std::vector<int16_t>& samples) {
        int peak = 0;
        for (int16_t sample : samples)
            peak = std::max(peak, std::abs(static_cast<int>(sample)));
        return peak;
    };
    bool preset_headroom = true;
    for (unsigned preset = 0; preset < Engine::preset_count; ++preset) {
        Engine settled;
        settled.set_preset(preset);
        settled.reset();
        std::vector<int16_t> settled_out(full_scale_burst.size());
        settled.process(full_scale_burst.data(), settled_out.data(), burst_frames);
        const int settled_peak = peak_value(settled_out);

        Engine transition;
        transition.set_preset(preset);
        std::vector<int16_t> transition_out(full_scale_burst.size());
        transition.process(full_scale_burst.data(), transition_out.data(), burst_frames);
        const int transition_peak = peak_value(transition_out);
        std::cout << "METRIC full_scale_preset_peak " << preset << " settled_pcm " << settled_peak << " transition_pcm " << transition_peak << "\n";
        preset_headroom = preset_headroom && settled_peak < static_cast<int>(0.97 * 32768.0) && transition_peak < static_cast<int>(0.97 * 32768.0);
    }
    check(preset_headroom,
          "all presets retain 3% digital headroom on full-scale attack bursts and preset transitions");
    Params invalid;
    invalid.threshold_db = std::numeric_limits<float>::quiet_NaN();
    invalid.ratio = std::numeric_limits<float>::infinity();
    invalid.knee_db = -3.0f; invalid.attack_ms = 0.0f; invalid.release_ms = -1.0f;
    invalid.makeup_db = 100.0f; invalid.mix = 2.0f; invalid.output = -1.0f;
    Engine sanitized;
    sanitized.set_params(invalid, true);
    const Params safe = sanitized.parameters();
    check(safe.threshold_db == -18.0f && safe.ratio == 4.0f && safe.knee_db == 0.0f &&
          safe.attack_ms == 0.1f && safe.release_ms == 10.0f && safe.makeup_db == 18.0f &&
          safe.mix == 1.0f && safe.output == 0.0f,
          "nonfinite and out-of-range controls use documented fallbacks and clamps");

    // Maximum makeup with unity ratio deliberately reaches the saturating PCM
    // endpoint; it must clip, never wrap, and report bounded device samples.
    Params extreme;
    extreme.threshold_db = -48.0f; extreme.ratio = 1.0f; extreme.knee_db = 18.0f;
    extreme.attack_ms = 0.1f; extreme.release_ms = 10.0f;
    extreme.makeup_db = 18.0f; extreme.mix = 1.0f; extreme.output = 1.0f;
    Engine limiter;
    limiter.set_params(extreme, true); limiter.reset();
    std::vector<int16_t> full_scale(20000 * 2), limited(20000 * 2);
    for (std::size_t i = 0; i < 20000; ++i) {
        full_scale[2*i] = (i & 1) ? 32767 : -32768;
        full_scale[2*i+1] = (i & 2) ? 12000 : -12000;
    }
    limiter.process(full_scale.data(), limited.data(), 20000);
    const auto clipped = std::count_if(limited.begin(), limited.end(), [](int16_t x) {
        return x == -32768 || x == 32767;
    });
    check(clipped > 0 && limiter.finite_state(), "full-range stress reaches hard saturation without state corruption");
    check(Engine::quantize(-2.0f) == -32768 && Engine::quantize(2.0f) == 32767 &&
          Engine::quantize(std::numeric_limits<float>::infinity()) == 0,
          "output saturation clips endpoints without wrap and rejects nonfinite values");

    // Exact level-curve landmarks and knee continuity are separately checked
    // against the standard dB transfer, not the sample reference implementation.
    check(std::abs(Engine::compression_gain_db(-18.0f, -18.0f, 4.0f, 0.0f)) < 1e-7f &&
          std::abs(Engine::compression_gain_db(-6.0f, -18.0f, 4.0f, 0.0f) + 9.0f) < 1e-5f,
          "hard-knee threshold and above-threshold slope match ratio law");
    const float before = Engine::compression_gain_db(-21.0001f, -18.0f, 4.0f, 6.0f);
    const float at = Engine::compression_gain_db(-21.0f, -18.0f, 4.0f, 6.0f);
    const float after = Engine::compression_gain_db(-20.9999f, -18.0f, 4.0f, 6.0f);
    check(std::abs(before - at) < 1e-4f && std::abs(at - after) < 1e-4f,
          "soft-knee lower join is continuous");
    check(Engine::compression_gain_db(-21.0f, -18.0f, 4.0f, 6.0f) == 0.0f &&
          std::abs(Engine::compression_gain_db(-18.0f, -18.0f, 4.0f, 6.0f) + 0.5625f) < 1e-6f &&
          std::abs(Engine::compression_gain_db(-15.0f, -18.0f, 4.0f, 6.0f) + 2.25f) < 1e-6f &&
          std::abs(Engine::compression_gain_db(-12.0f, -18.0f, 4.0f, 6.0f) + 4.5f) < 1e-6f,
          "soft-knee hand-derived lower, centre, upper, and above-knee fixtures");
    const float upper_left = Engine::compression_gain_db(-15.001f, -18.0f, 4.0f, 6.0f);
    const float upper = Engine::compression_gain_db(-15.0f, -18.0f, 4.0f, 6.0f);
    const float upper_right = Engine::compression_gain_db(-14.999f, -18.0f, 4.0f, 6.0f);
    const float upper_hard = Engine::compression_gain_db(-15.0f, -18.0f, 4.0f, 0.0f);
    check(std::abs(upper - upper_hard) < 1e-6f &&
          std::abs((upper - upper_left) / 0.001f + 0.75f) < 0.002f &&
          std::abs((upper_right - upper) / 0.001f + 0.75f) < 0.002f,
          "soft-knee upper join has analytic gain and matching constant-ratio slope");

    Params analytic_attack;
    analytic_attack.threshold_db = -48.0f; analytic_attack.ratio = 12.0f;
    analytic_attack.knee_db = 0.0f; analytic_attack.attack_ms = 1.0f;
    analytic_attack.release_ms = 100.0f; analytic_attack.makeup_db = 0.0f;
    analytic_attack.mix = 1.0f; analytic_attack.output = 1.0f;
    Engine one_sample_attack;
    one_sample_attack.set_params(analytic_attack, true); one_sample_attack.reset();
    const std::array<int16_t,2> attack_impulse{32767,0};
    std::array<int16_t,2> attack_impulse_out{};
    one_sample_attack.process(attack_impulse.data(), attack_impulse_out.data(), 1);
    const double attack_peak = 32767.0 / 32768.0;
    const double attack_envelope = attack_peak * (1.0 - std::exp(-1.0 / 48.0));
    const double attack_level = 20.0 * std::log10(attack_envelope);
    const double attack_output_level = -48.0 + (attack_level + 48.0) / 12.0;
    const double expected_wet = attack_peak * std::pow(10.0, (attack_output_level - attack_level) / 20.0);
    const int expected_attack = static_cast<int>(std::floor(expected_wet * 32768.0 + 0.5));
    std::cout << "METRIC one_sample_attack actual " << attack_impulse_out[0]
              << " expected " << expected_attack << '\n';
    check(std::abs(static_cast<int>(attack_impulse_out[0]) - expected_attack) <= 1 &&
          attack_impulse_out[1] == 0,
          "first-sample attack and static gain match a hand-derived impulse fixture");

    std::cout << "METRIC linked_right_rms " << channel_rms(linked_out.data(), linked_frames, 1)
              << " independent_right_rms " << channel_rms(right_out.data(), linked_frames, 1) << '\n';
    std::cout << "SUMMARY " << checks << ' ' << failures << " state_bytes " << sizeof(Engine) << '\n';
    return failures == 0 ? 0 : 1;
}
