#include "dsp.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <string>
#include <vector>

namespace {
unsigned checks = 0;
unsigned failures = 0;
void check(bool condition, const char* name) {
    ++checks;
    if (!condition) ++failures;
    std::cout << (condition ? "PASS " : "FAIL ") << name << '\n';
}

std::vector<int16_t> constant(unsigned frames, int16_t left, int16_t right) {
    std::vector<int16_t> samples(size_t(frames) * 2);
    for (unsigned n = 0; n < frames; ++n) {
        samples[2 * n] = left;
        samples[2 * n + 1] = right;
    }
    return samples;
}

bool all_zero(const std::vector<int16_t>& samples) {
    return std::all_of(samples.begin(), samples.end(), [](int16_t sample) { return sample == 0; });
}
}

int main() {
    check(sizeof(fx12::Engine) < 256, "engine state is small and fixed");

    fx12::Engine engine;
    std::vector<int16_t> codes(65536 * 2), output(codes.size());
    for (int i = 0; i < 65536; ++i) {
        codes[2 * i] = static_cast<int16_t>(i - 32768);
        codes[2 * i + 1] = static_cast<int16_t>(32767 - i);
    }
    engine.set_bypass(true);
    engine.process(codes.data(), output.data(), 65536);
    check(codes == output, "bypass preserves all signed PCM16 values and stereo ordering");
    auto inplace = codes;
    engine.process(inplace.data(), inplace.data(), 65536);
    check(codes == inplace, "bypass is exact for aliased in-place buffers");
    output.assign(output.size(), 1);
    engine.process(nullptr, output.data(), 4096);
    check(all_zero(std::vector<int16_t>(output.begin(), output.begin() + 8192)), "null input produces zero in bypass");
    engine.set_bypass(false);

    check(fx12::Engine::preset_count == 3 &&
          std::string(fx12::Engine::preset_name(0)) == "studio-expander" &&
          std::string(fx12::Engine::preset_name(1)) == "gentle-room" &&
          std::string(fx12::Engine::preset_name(2)) == "percussive-gate",
          "three named presets are available without a host control utility");

    // A low signal below the open threshold remains attenuated after both
    // detector and gain state have reached their steady values.
    fx12::Params closed{-30.0f, 6.0f, -20.0f, 0.0f, 0.0f, 5.0f};
    engine.set_params(closed);
    engine.reset();
    auto low = constant(48000, 200, -200);
    output.resize(low.size());
    engine.process(low.data(), output.data(), 48000);
    check(!engine.gate_open() && std::abs(output[output.size() - 2] - 20) <= 1 &&
          std::abs(output.back() + 20) <= 1,
          "closed gate applies the documented -20 dB floor to stereo low-level input");

    // Independent one-pole threshold-crossing calculation for a constant peak.
    // The test computes the expected crossing frame from the analytic recurrence,
    // not from the engine's internal detector state.
    fx12::Params threshold_oracle{-30.0f, 6.0f, -60.0f, 0.0f, 0.0f, 100.0f};
    engine.set_params(threshold_oracle);
    engine.reset();
    const int16_t threshold_input[2] = {2000, 0};
    int16_t threshold_output[2]{};
    unsigned first_open = std::numeric_limits<unsigned>::max();
    for (unsigned n = 0; n < 100; ++n) {
        engine.process(threshold_input, threshold_output, 1);
        if (engine.gate_open() && first_open == std::numeric_limits<unsigned>::max()) first_open = n;
    }
    const double detector_step = 1.0 - std::exp(-1.0 / 24.0); // fixed 0.5 ms detector attack
    const double peak = 2000.0 / 32768.0;
    const double threshold = std::pow(10.0, -30.0 / 20.0);
    const unsigned expected_crossing_frames = static_cast<unsigned>(std::ceil(
        std::log(1.0 - threshold / peak) / std::log(1.0 - detector_step)));
    check(first_open == expected_crossing_frames - 1,
          "threshold opens on the independently predicted 0.5 ms detector frame");
    std::cout << "METRIC threshold_open_frame " << first_open << '\n';

    fx12::Params boundary{-0.0f, 0.0f, -60.0f, 2.0f, 0.0f, 100.0f};
    engine.set_params(boundary);
    engine.reset();
    auto exact_full_scale = constant(48000, -32768, 0);
    output.resize(exact_full_scale.size());
    engine.process(exact_full_scale.data(), output.data(), 48000);
    check(engine.gate_open(), "sustained -32768 reaches a documented 0 dBFS opening threshold");
    boundary.threshold_db = -6.0205999f; // 0.5 amplitude, exactly PCM16 code 16384
    engine.set_params(boundary);
    engine.reset();
    auto exact_half_scale = constant(48000, 16384, 0);
    output.resize(exact_half_scale.size());
    engine.process(exact_half_scale.data(), output.data(), 48000);
    check(engine.gate_open(), "sustained 0.5-amplitude PCM reaches its exact dBFS threshold");

    // The right channel alone opens the stereo-linked detector and applies the
    // same gain to both channels, preserving the input channel ratio.
    fx12::Params linked{-30.0f, 6.0f, -60.0f, 0.2f, 0.0f, 50.0f};
    engine.set_params(linked);
    engine.reset();
    auto asymmetric = constant(12000, 1000, 12000);
    output.resize(asymmetric.size());
    engine.process(asymmetric.data(), output.data(), 12000);
    const size_t ratio_start = 8000 * 2;
    double max_gain_delta = 0.0;
    for (size_t i = ratio_start; i < output.size(); i += 2) {
        max_gain_delta = std::max(max_gain_delta,
            std::fabs(static_cast<double>(output[i]) / 1000.0 - static_cast<double>(output[i + 1]) / 12000.0));
    }
    check(engine.gate_open() && max_gain_delta < 0.001,
          "one loud channel opens the linked gate with shared stereo gain");
    std::cout << "METRIC linked_channel_gain_delta " << max_gain_delta << '\n';

    // Hysteresis leaves an open gate open for levels between its open and close
    // thresholds. A below-close signal is held before the gain begins releasing.
    fx12::Params hysteresis{-30.0f, 12.0f, -60.0f, 0.0f, 100.0f, 100.0f};
    engine.set_params(hysteresis);
    engine.reset();
    auto loud = constant(6000, 6000, 6000);
    output.resize(loud.size());
    engine.process(loud.data(), output.data(), 6000);
    check(engine.gate_open(), "signal above opening threshold opens the gate");
    auto middle = constant(6000, 700, 700); // between -30 dB open and -42 dB close thresholds
    engine.process(middle.data(), output.data(), 6000);
    check(engine.gate_open(), "hysteresis holds the gate open between thresholds");
    auto below = constant(40 * 48, 100, 100);
    engine.process(below.data(), output.data(), 40 * 48);
    check(engine.gate_open() && engine.hold_remaining() > 0,
          "hold time retains the open state after detector falls below close threshold");
    below = constant(160 * 48, 100, 100);
    engine.process(below.data(), output.data(), 160 * 48);
    check(!engine.gate_open() && engine.hold_remaining() == 0,
          "gate closes after hysteresis threshold and hold interval expire");

    // Attack and release are one-pole time constants on the shared gain. The
    // detector's own fast attack/20 ms release is deliberately fixed.
    fx12::Params envelope{-30.0f, 6.0f, -60.0f, 100.0f, 0.0f, 200.0f};
    engine.set_params(envelope);
    engine.reset();
    const int16_t attack_input[2] = {10000, -10000};
    int16_t attack_output[2]{};
    unsigned attack_open_frame = std::numeric_limits<unsigned>::max();
    for (unsigned n = 0; n < 10000; ++n) {
        engine.process(attack_input, attack_output, 1);
        if (engine.gate_open() && attack_open_frame == std::numeric_limits<unsigned>::max()) attack_open_frame = n;
    }
    const float attack_mid = engine.gain();
    check(engine.gate_open() && attack_mid > 0.4f && attack_mid < 0.9f,
          "100 ms attack ramps gain instead of stepping open");
    const double attack_steps = 10000.0 - attack_open_frame;
    const double expected_attack = 0.001 + (1.0 - 0.001) *
        (1.0 - std::exp(-attack_steps / (100.0 * 48.0)));
    check(std::fabs(static_cast<double>(attack_mid) - expected_attack) < 1.0e-4,
          "attack gain matches an independent analytic one-pole oracle");
    std::cout << "METRIC attack_oracle_abs_error "
              << std::fabs(static_cast<double>(attack_mid) - expected_attack) << '\n';
    loud = constant(50000, 10000, -10000);
    output.resize(loud.size());
    engine.process(loud.data(), output.data(), 50000);
    check(engine.gain() > 0.99f, "open gain reaches unity after a sustained above-threshold signal");
    auto silence = constant(12000, 0, 0);
    output.resize(silence.size());
    unsigned first_close_frame = std::numeric_limits<unsigned>::max();
    float gain_before_close = engine.gain();
    int16_t silent_frame[2]{}, silent_output[2]{};
    for (unsigned n = 0; n < 12000; ++n) {
        const float previous_gain = engine.gain();
        engine.process(silent_frame, silent_output, 1);
        if (!engine.gate_open() && first_close_frame == std::numeric_limits<unsigned>::max()) {
            first_close_frame = n;
            gain_before_close = previous_gain;
        }
    }
    const float release_mid = engine.gain();
    check(!engine.gate_open() && release_mid > 0.2f && release_mid < 0.7f,
          "release ramps closed gain after the detector falls below threshold");
    const double release_steps = 12000.0 - first_close_frame;
    const double expected_release = 0.001 + (gain_before_close - 0.001) *
        std::exp(-release_steps / (200.0 * 48.0));
    check(first_close_frame != std::numeric_limits<unsigned>::max() &&
          std::fabs(static_cast<double>(release_mid) - expected_release) < 1.0e-4,
          "release gain matches an independent analytic one-pole oracle");
    std::cout << "METRIC release_close_frame " << first_close_frame
              << " release_oracle_abs_error "
              << std::fabs(static_cast<double>(release_mid) - expected_release) << '\n';
    silence = constant(240000, 0, 0);
    output.resize(silence.size());
    engine.process(silence.data(), output.data(), 240000);
    check(engine.gain() < 0.002f && all_zero(output), "long silence returns to the -60 dB floor without stale audio");

    // Reset must remove envelope/hold state. The seeded deterministic input is
    // also independent of callback segmentation and supports exact aliasing.
    engine.set_preset(2);
    engine.reset();
    std::vector<int16_t> source(60000 * 2), whole(source.size()), segmented(source.size());
    for (size_t n = 0; n < 60000; ++n) {
        source[2 * n] = static_cast<int16_t>(static_cast<int>((n * 7919u) % 26000u) - 13000);
        source[2 * n + 1] = static_cast<int16_t>(static_cast<int>((n * 3571u) % 24000u) - 12000);
    }
    engine.process(source.data(), whole.data(), 60000);
    engine.reset();
    size_t done = 0;
    while (done < 60000) {
        const size_t block = std::min<size_t>(1 + (done * 7) % 131, 60000 - done);
        engine.process(source.data() + done * 2, segmented.data() + done * 2, block);
        done += block;
    }
    check(whole == segmented, "arbitrary callback segmentation preserves deterministic output");
    auto alias = source;
    engine.reset();
    engine.process(alias.data(), alias.data(), 60000);
    check(whole == alias, "non-bypass DSP supports exact in-place processing");
    engine.reset();
    check(!engine.gate_open() && engine.gain() <= 0.0011f && engine.detector() == 0.0f,
          "reset clears detector, gate, hold and smoothed gain state");

    // All parameter bounds and non-finite substitutions are deterministic.
    fx12::Params invalid{std::numeric_limits<float>::quiet_NaN(),
                         std::numeric_limits<float>::infinity(), 12.0f,
                         -4.0f, 3000.0f,
                         std::numeric_limits<float>::quiet_NaN()};
    engine.set_params(invalid);
    const auto& p = engine.params();
    check(p.threshold_db == -42.0f && p.hysteresis_db == 8.0f && p.floor_db == 0.0f &&
          p.attack_ms == 0.0f && p.hold_ms == 2000.0f && p.release_ms == 100.0f,
          "NaN, infinity and out-of-range parameters clamp to documented safe values");

    // Gain is never above unity, even at numerical full scale.
    engine.set_params({-90.0f, 24.0f, 0.0f, 0.0f, 0.0f, 1.0f});
    engine.reset();
    std::vector<int16_t> extremes(12000 * 2), bounded(extremes.size());
    for (size_t n = 0; n < 12000; ++n) {
        extremes[2 * n] = n & 1 ? 32767 : -32768;
        extremes[2 * n + 1] = n & 1 ? -32768 : 32767;
    }
    engine.process(extremes.data(), bounded.data(), 12000);
    bool within_input = true;
    for (size_t i = 0; i < extremes.size(); ++i) {
        within_input &= std::abs(static_cast<int>(bounded[i])) <= std::abs(static_cast<int>(extremes[i]));
    }
    check(within_input, "full-scale alternating PCM16 never exceeds its input magnitude");

    std::cout << "SUMMARY " << checks << ' ' << failures << '\n';
    return failures ? 1 : 0;
}
