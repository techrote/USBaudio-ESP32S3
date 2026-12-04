#pragma once
#include <cstdint>
#include <string>
#include <vector>
namespace instrument {
constexpr unsigned speech_max_frames=6*48000;
struct VoiceClip { std::vector<int16_t> stereo; std::string error; };
/* Non-real-time only. One job per studio; no render-callback allocation.
   Overlength or incomplete plan is rejected, not silently truncated. */
VoiceClip make_voice(unsigned engine,const std::string& text,bool phonemes,int cents);
}
