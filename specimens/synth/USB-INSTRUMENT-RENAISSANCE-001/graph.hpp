#pragma once
#include <array>
#include <cstddef>
#include <cstdint>

namespace instrument {
constexpr unsigned sample_rate=48000, max_frames=192, engine_count=6, fx_count=4;
constexpr int input_only=-1;
struct EngineInfo { const char* name; unsigned presets; std::size_t state_bytes; };
struct Diagnostics { std::uint64_t frames=0, clipped=0, post_clipped=0, nonfinite=0, rejected=0; float peak=0; unsigned voices=0; };
/* Single process-wide owner. All calls serialized by the application. No
   allocations or locks in render; configuration calls can reset donor state.
   Generations are application-issued, strictly increasing, nonzero. */
class Graph {
public:
    static Graph& instance();
    Graph(const Graph&)=delete;
    Graph& operator=(const Graph&)=delete;
    static EngineInfo info(unsigned engine);
    static const char* preset_name(unsigned engine,unsigned preset);
    static const char* effect_name(unsigned slot);
    static const char* effect_preset(unsigned slot,unsigned preset);
    bool start(std::uint64_t generation,int engine,unsigned preset,std::uint32_t seed=20261204);
    bool stop(std::uint64_t generation);
    bool midi(std::uint64_t generation,std::uint8_t status,std::uint8_t a,std::uint8_t b);
    bool effect(std::uint64_t generation,unsigned slot,bool enabled,unsigned preset);
    bool gain(std::uint64_t generation,float gain);
    bool trim(std::uint64_t generation,float linear);
    bool render(std::uint64_t generation,const std::int16_t* input,std::int16_t* output,unsigned frames);
    Diagnostics diagnostics() const { return stats_; }
    std::size_t resident_state_bytes() const;
private:
    Graph()=default;
    bool valid(std::uint64_t g);
    std::uint64_t epoch_=0;
    int engine_=input_only;
    bool running_=false;
    float gain_=1,target_=1,trim_=1,trim_target_=1;
    std::array<bool,fx_count> enabled_{};
    std::array<float,2*max_frames> synth_{};
    Diagnostics stats_{};
};
}
