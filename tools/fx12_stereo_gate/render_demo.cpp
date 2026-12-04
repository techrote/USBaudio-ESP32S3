#include "../../specimens/fx/FX-12-stereo-noise-gate/dsp.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
constexpr unsigned rate = fx12::Engine::sample_rate;
constexpr unsigned frames = 4 * rate;
constexpr double pi = 3.1415926535897932384626433832795;

void u16(std::ofstream& out, uint16_t value) {
    out.put(static_cast<char>(value & 0xFF));
    out.put(static_cast<char>(value >> 8));
}
void u32(std::ofstream& out, uint32_t value) {
    u16(out, static_cast<uint16_t>(value & 0xFFFF));
    u16(out, static_cast<uint16_t>(value >> 16));
}

void write_wav(const std::filesystem::path& path, const std::vector<int16_t>& samples) {
    const uint32_t data_bytes = static_cast<uint32_t>(samples.size() * sizeof(int16_t));
    std::ofstream out(path, std::ios::binary);
    if (!out) throw std::runtime_error("cannot create " + path.string());
    out.write("RIFF", 4); u32(out, 36 + data_bytes); out.write("WAVE", 4);
    out.write("fmt ", 4); u32(out, 16); u16(out, 1); u16(out, 2);
    u32(out, rate); u32(out, rate * 4); u16(out, 4); u16(out, 16);
    out.write("data", 4); u32(out, data_bytes);
    for (int16_t sample : samples) u16(out, static_cast<uint16_t>(sample));
    if (!out) throw std::runtime_error("write failed for " + path.string());
}

std::vector<int16_t> make_source() {
    std::vector<int16_t> result(size_t(frames) * 2);
    uint32_t noise = 0xA341316Cu;
    for (unsigned n = 0; n < frames; ++n) {
        const double t = static_cast<double>(n) / rate;
        auto next_noise = [&]() {
            noise ^= noise << 13; noise ^= noise >> 17; noise ^= noise << 5;
            return static_cast<int>(noise % 201) - 100;
        };
        int left = static_cast<int>(std::lround(next_noise() * (220.0 / 100.0)));
        int right = static_cast<int>(std::lround(next_noise() * (220.0 / 100.0)));
        if (t >= 0.8 && t < 1.4) {
            left = static_cast<int>(std::lround(9000 * std::sin(2 * pi * 997 * (t - 0.8))));
            right = static_cast<int>(std::lround(6500 * std::sin(2 * pi * 733 * (t - 0.8))));
        } else if (t >= 2.4 && t < 2.8) {
            left = static_cast<int>(std::lround(550 * std::sin(2 * pi * 523 * (t - 2.4))));
            right = static_cast<int>(std::lround(450 * std::sin(2 * pi * 311 * (t - 2.4))));
        } else if (t >= 3.2 && t < 3.6) {
            left = static_cast<int>(std::lround(6500 * std::sin(2 * pi * 523 * (t - 3.2))));
            right = static_cast<int>(std::lround(5200 * std::sin(2 * pi * 311 * (t - 3.2))));
        }
        result[2 * n] = static_cast<int16_t>(left);
        result[2 * n + 1] = static_cast<int16_t>(right);
    }
    return result;
}

void report(const char* name, const std::vector<int16_t>& samples) {
    int peak = 0;
    double square = 0.0;
    for (int16_t sample : samples) {
        peak = std::max(peak, std::abs(static_cast<int>(sample)));
        square += static_cast<double>(sample) * sample;
    }
    double opening_noise_square = 0.0;
    const size_t opening_noise_samples = size_t(0.8 * rate) * 2;
    for (size_t i = 0; i < opening_noise_samples; ++i)
        opening_noise_square += static_cast<double>(samples[i]) * samples[i];
    std::cout << "{\"file\":\"" << name << "\",\"frames\":" << frames
              << ",\"peak_pcm\":" << peak
              << ",\"rms_pcm\":" << std::sqrt(square / samples.size())
              << ",\"opening_noise_rms_pcm\":"
              << std::sqrt(opening_noise_square / opening_noise_samples) << "}\n";
}
}

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: fx12-render OUTPUT_DIRECTORY\n";
        return 2;
    }
    const std::filesystem::path directory(argv[1]);
    std::filesystem::create_directories(directory);
    const auto input = make_source();
    write_wav(directory / "source.wav", input);
    report("source.wav", input);
    for (unsigned preset = 0; preset < fx12::Engine::preset_count; ++preset) {
        fx12::Engine engine;
        engine.set_preset(preset);
        engine.reset();
        std::vector<int16_t> rendered(input.size());
        engine.process(input.data(), rendered.data(), frames);
        const std::string filename = std::string(fx12::Engine::preset_name(preset)) + ".wav";
        write_wav(directory / filename, rendered);
        report(filename.c_str(), rendered);
    }
    return 0;
}
