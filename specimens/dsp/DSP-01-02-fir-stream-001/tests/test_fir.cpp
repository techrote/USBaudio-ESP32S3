#include "fir.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <numeric>
#include <vector>

namespace {
using namespace dsp0102;

struct Results {
    std::uint64_t checks = 0;
    std::uint64_t failures = 0;
    std::uint64_t float_errors = 0;
    std::uint64_t fixed_errors = 0;
    std::uint64_t compared = 0;
    std::int32_t max_float_error = 0;
    std::int32_t max_fixed_error = 0;
    double sumsq_float = 0.0;
    double sumsq_fixed = 0.0;
};

void check(Results& result, bool okay) {
    ++result.checks;
    if (!okay) ++result.failures;
}

std::int32_t abs_error(std::int16_t actual, std::int16_t expected) {
    const std::int32_t delta = static_cast<std::int32_t>(actual) - expected;
    return delta < 0 ? -delta : delta;
}

void record_error(Results& result, std::int32_t float_error, std::int32_t fixed_error) {
    result.max_float_error = std::max(result.max_float_error, float_error);
    result.max_fixed_error = std::max(result.max_fixed_error, fixed_error);
    result.sumsq_float += (static_cast<double>(float_error) * static_cast<double>(float_error));
    result.sumsq_fixed += (static_cast<double>(fixed_error) * static_cast<double>(fixed_error));
    result.float_errors += float_error != 0;
    result.fixed_errors += fixed_error != 0;
    ++result.compared;
}
std::uint32_t next_xorshift(std::uint32_t& state) {
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

double response_magnitude(double cycles_per_sample) {
    double real = 0.0;
    double imaginary = 0.0;
    for (std::size_t tap = 0; tap < dsp0102::kTaps; ++tap) {
        const double angle = 2.0 * 3.14159265358979323846 * cycles_per_sample * static_cast<double>(tap);
        const double coefficient = static_cast<double>(dsp0102::kFirQ15[tap]) / 32768.0;
        real += coefficient * std::cos(angle);
        imaginary -= coefficient * std::sin(angle);
    }
    return std::sqrt(real * real + imaginary * imaginary);
}

std::int16_t from_u16(std::uint16_t value) {
    return static_cast<std::int16_t>(static_cast<std::int32_t>(value) - 32768);
}

std::uint32_t percentile(std::vector<std::uint32_t> values, unsigned p) {
    std::sort(values.begin(), values.end());
    const std::size_t rank = (values.size() * p + 99U) / 100U;
    return values[rank == 0 ? 0 : rank - 1];
}

}  // namespace

int main() {
    using namespace dsp0102;
    Results result{};

    const auto coefficient_sum = std::accumulate(kFirQ15.begin(), kFirQ15.end(), std::int32_t{0});
    check(result, coefficient_sum == 32768);
    check(result, saturate_pcm16(32768) == 32767);
    check(result, saturate_pcm16(-32769) == -32768);
    check(result, std::abs(response_magnitude(0.0) - 1.0) < 1.0e-12);
    check(result, response_magnitude(0.10) > 0.99 && response_magnitude(0.10) < 1.01);
    check(result, response_magnitude(0.18) > 0.48 && response_magnitude(0.18) < 0.52);
    check(result, response_magnitude(0.25) < 0.001);
    check(result, response_magnitude(0.50) < 1.0e-12);
    for (std::size_t i = 0; i < kTaps; ++i) {
        check(result, kFirQ15[i] == kFirQ15[kTaps - 1 - i]);
    }

    FirFloat32 impulse_float;
    FirFixedQ15 impulse_fixed;
    FirDoubleReference impulse_reference;
    for (std::size_t i = 0; i < kTaps + 4; ++i) {
        const std::int16_t input = i == 0 ? 32767 : 0;
        const auto ref = impulse_reference.process(input);
        const auto f = impulse_float.process(input);
        const auto q = impulse_fixed.process(input);
        const auto ef = abs_error(f, ref);
        const auto eq = abs_error(q, ref);
        record_error(result, ef, eq);
        check(result, ef <= 1);
        check(result, eq == 0);

    }

    FirFloat32 left_float, right_float;
    FirFixedQ15 left_fixed, right_fixed;
    FirDoubleReference left_reference, right_reference;
    std::uint32_t random_left = 0x61C88647U;
    std::uint32_t random_right = 0x9E3779B9U;
    for (std::size_t i = 0; i < 48000; ++i) {
        const std::int16_t in_left = from_u16(static_cast<std::uint16_t>(next_xorshift(random_left) >> 16));
        const std::int16_t in_right = from_u16(static_cast<std::uint16_t>(next_xorshift(random_right) >> 16));
        const auto ref_left = left_reference.process(in_left);
        const auto ref_right = right_reference.process(in_right);
        const auto f_left = left_float.process(in_left);
        const auto f_right = right_float.process(in_right);
        const auto q_left = left_fixed.process(in_left);
        const auto q_right = right_fixed.process(in_right);
        const auto ef_l = abs_error(f_left, ref_left);
        const auto ef_r = abs_error(f_right, ref_right);
        const auto eq_l = abs_error(q_left, ref_left);
        const auto eq_r = abs_error(q_right, ref_right);
        record_error(result, ef_l, eq_l);
        record_error(result, ef_r, eq_r);





        check(result, ef_l <= 2 && ef_r <= 2);
        check(result, eq_l == 0 && eq_r == 0);
    }
    check(result, result.max_float_error <= 2);
    check(result, result.max_fixed_error == 0);

    FirFloat32 chunk_a_float, chunk_b_float;
    FirFixedQ15 chunk_a_fixed, chunk_b_fixed;
    std::array<std::int16_t, 1024> chunk_input{};
    std::array<std::int16_t, 1024> float_a{}, float_b{}, fixed_a{}, fixed_b{};
    std::uint32_t chunk_random = 0x1234ABCDU;
    for (auto& value : chunk_input) value = from_u16(static_cast<std::uint16_t>(next_xorshift(chunk_random) >> 16));
    for (std::size_t i = 0; i < chunk_input.size(); ++i) {
        float_a[i] = chunk_a_float.process(chunk_input[i]);
        fixed_a[i] = chunk_a_fixed.process(chunk_input[i]);
    }
    std::size_t offset = 0;
    const std::array<std::size_t, 7> chunk_sizes = {1, 48, 17, 64, 3, 96, 29};
    std::size_t chunk_index = 0;
    while (offset < chunk_input.size()) {
        const std::size_t count = std::min(chunk_sizes[chunk_index++ % chunk_sizes.size()], chunk_input.size() - offset);
        chunk_b_float.process_block(chunk_input.data() + offset, float_b.data() + offset, count);
        chunk_b_fixed.process_block(chunk_input.data() + offset, fixed_b.data() + offset, count);
        offset += count;
    }
    check(result, float_a == float_b);
    check(result, fixed_a == fixed_b);
    chunk_a_float.reset();
    chunk_a_fixed.reset();
    FirFloat32 fresh_float;
    FirFixedQ15 fresh_fixed;
    for (std::size_t i = 0; i < 128; ++i) {
        check(result, chunk_a_float.process(chunk_input[i]) == fresh_float.process(chunk_input[i]));
        check(result, chunk_a_fixed.process(chunk_input[i]) == fresh_fixed.process(chunk_input[i]));
    }

    FirFloat32 extremes_float;
    FirFixedQ15 extremes_fixed;
    FirDoubleReference extremes_reference;
    for (std::size_t i = 0; i < 65536; ++i) {
        const auto input = static_cast<std::int16_t>(static_cast<std::int32_t>(i) - 32768);
        const auto f = extremes_float.process(input);
        const auto q = extremes_fixed.process(input);
        const auto ref = extremes_reference.process(input);
        const auto ef = abs_error(f, ref);
        const auto eq = abs_error(q, ref);
        record_error(result, ef, eq);
        check(result, ef <= 2);
        check(result, eq == 0);
    }

    constexpr std::size_t kFrames = 48;
    constexpr std::size_t kBlocks = 1200;
    constexpr std::size_t kWarmup = 50;
    std::vector<std::uint32_t> float_us;
    std::vector<std::uint32_t> fixed_us;
    float_us.reserve(kBlocks);
    fixed_us.reserve(kBlocks);
    FirFloat32 bench_float_l, bench_float_r;
    FirFixedQ15 bench_fixed_l, bench_fixed_r;
    std::uint32_t bench_state = 0xD15EA5E5U;
    std::int64_t checksum = 0;
    std::array<std::int16_t, kFrames * 2> input_block{};
    std::array<std::int16_t, kFrames * 2> output_block{};
    for (std::size_t block = 0; block < kBlocks + kWarmup; ++block) {
        for (auto& sample : input_block) sample = from_u16(static_cast<std::uint16_t>(next_xorshift(bench_state) >> 16));
        const auto f_begin = std::chrono::steady_clock::now();
        for (std::size_t frame = 0; frame < kFrames; ++frame) {
            output_block[frame * 2] = bench_float_l.process(input_block[frame * 2]);
            output_block[frame * 2 + 1] = bench_float_r.process(input_block[frame * 2 + 1]);
        }
        const auto f_end = std::chrono::steady_clock::now();
        for (const auto sample : output_block) checksum += sample;
        const auto q_begin = std::chrono::steady_clock::now();
        for (std::size_t frame = 0; frame < kFrames; ++frame) {
            output_block[frame * 2] = bench_fixed_l.process(input_block[frame * 2]);
            output_block[frame * 2 + 1] = bench_fixed_r.process(input_block[frame * 2 + 1]);
        }
        const auto q_end = std::chrono::steady_clock::now();
        for (const auto sample : output_block) checksum += sample;
        if (block >= kWarmup) {
            float_us.push_back(static_cast<std::uint32_t>(std::chrono::duration_cast<std::chrono::microseconds>(f_end - f_begin).count()));
            fixed_us.push_back(static_cast<std::uint32_t>(std::chrono::duration_cast<std::chrono::microseconds>(q_end - q_begin).count()));
        }
    }

    const double rms_float = std::sqrt(result.sumsq_float / static_cast<double>(result.compared));
    const double rms_fixed = std::sqrt(result.sumsq_fixed / static_cast<double>(result.compared));
    std::cout << "{"
              << "\"outcome\":\"" << (result.failures == 0 ? "PASS" : "FAIL") << "\","
              << "\"checks\":" << result.checks << ","
              << "\"failures\":" << result.failures << ","
              << "\"seed_left\":1640500807,\"seed_right\":2654435769,"
              << "\"frames_per_block\":" << kFrames << ",\"block_repetitions\":" << kBlocks << ","
              << "\"compared_output_samples\":" << result.compared << ","
              << "\"float_max_lsb\":" << result.max_float_error << ","
              << "\"float_rms_lsb\":" << rms_float << ","
              << "\"float_nonzero_error_samples\":" << result.float_errors << ","
              << "\"fixed_max_lsb\":" << result.max_fixed_error << ","
              << "\"fixed_rms_lsb\":" << rms_fixed << ","
              << "\"fixed_nonzero_error_samples\":" << result.fixed_errors << ","
              << "\"host_block_us\":{\"float_p50\":" << percentile(float_us, 50)
              << ",\"float_p95\":" << percentile(float_us, 95)
              << ",\"float_p99\":" << percentile(float_us, 99)
              << ",\"float_max\":" << *std::max_element(float_us.begin(), float_us.end())
              << ",\"fixed_p50\":" << percentile(fixed_us, 50)
              << ",\"fixed_p95\":" << percentile(fixed_us, 95)
              << ",\"fixed_p99\":" << percentile(fixed_us, 99)
              << ",\"fixed_max\":" << *std::max_element(fixed_us.begin(), fixed_us.end()) << "},"
              << "\"checksum\":" << checksum
              << "}\n";
    return result.failures == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
