#pragma once
#include <cstddef>
#include <cstdint>
namespace selected_graph {
constexpr unsigned sample_rate=48000,max_frames=192;
struct Stats{uint64_t frames=0,clipped=0,invalid=0,stale=0;};
unsigned presets();
const char* name(unsigned preset);
bool start(uint64_t generation,unsigned preset,bool synthesis);
bool stop(uint64_t generation);
bool midi(uint64_t generation,uint8_t status,uint8_t a,uint8_t b);
bool effect(uint64_t generation,unsigned slot,bool enabled,unsigned preset);
bool render(uint64_t generation,const int16_t* input,int16_t* output,unsigned frames);
Stats stats();
size_t state_bytes();
}
