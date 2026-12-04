#include "speech.hpp"
#include "microvox.h"
#include "lpc_speak.h"
#include <algorithm>
#include <array>
#include <cmath>
namespace instrument {
VoiceClip make_voice(unsigned engine,const std::string& text,bool phonemes,int cents){
 VoiceClip out;
 if(engine>1||text.empty()||text.size()>95||text.find('\0')!=std::string::npos||cents< -1200||cents>1200){out.error="Invalid voice request";return out;}
 tts_plan_t plan{};
 auto rc=phonemes?tts_plan_phonemes(&plan,text.c_str()):tts_plan_text(&plan,text.c_str());
 if(rc!=TTS_PARSE_OK){out.error="Voice parse error "+std::to_string(int(rc));return out;}
 microvox_t mv{};lpc_speak_t lpc{};
 if(engine==0){
  microvox_settings_t s{};microvox_default_settings(&s);s.pitch_cents=cents;microvox_init(&mv,48000);
  if(!microvox_start(&mv,&plan,&s)){out.error="MICROVOX start refused";return out;}
 }else{
  lpc_speak_settings_t s{};lpc_speak_default_settings(&s);s.pitch_cents=cents;lpc_speak_init(&lpc,48000);
  if(!lpc_speak_start(&lpc,&plan,&s)){out.error="LPC-SPEAK start refused";return out;}
 }
 auto active=[&](){return engine==0?microvox_active(&mv):lpc_speak_active(&lpc);};
 out.stereo.reserve(speech_max_frames*2);
 std::array<float,192> block{};
 while(active()&&out.stereo.size()<speech_max_frames*2){
  size_t n=engine==0?microvox_render(&mv,block.data(),block.size()):lpc_speak_render(&lpc,block.data(),block.size());
  if(n!=block.size()){out.error="Voice render length mismatch";break;}
  for(float x:block){
   if(!std::isfinite(x)){out.error="Nonfinite voice sample";break;}
   auto v=int16_t(std::lround(std::clamp(x*.65f,-1.f,32767.f/32768.f)*32768.f));
   out.stereo.push_back(v);out.stereo.push_back(v);
  }
  if(!out.error.empty())break;
 }
 if(active()&&out.error.empty())out.error="Voice exceeds six-second limit";
 if(out.stereo.empty()&&out.error.empty())out.error="Empty voice output";
 if(!out.error.empty())out.stereo.clear();
 return out;
}
}
