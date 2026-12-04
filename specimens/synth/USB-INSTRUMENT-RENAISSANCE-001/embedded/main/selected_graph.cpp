#include "selected_graph.hpp"
#include "synth.h"
#include "../../../../fx/FX-07-adaa-saturator/dsp.hpp"
#include "../../../../fx/FX-08-resonant-filter/dsp.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
namespace selected_graph {
namespace {
struct State{
 uint64_t epoch=0;
 bool running=false,synthesis=false,filter_on=false,drive_on=false;
 Stats stats{};
 std::array<float,max_frames*2> source{};
 fx08::Engine filter;
 fx07::Engine drive;
};
State s;
bool valid(uint64_t g){if(!s.running||g!=s.epoch){++s.stats.stale;return false;}return true;}
}
unsigned presets(){return synth_preset_count();}
const char* name(unsigned p){return p<presets()?synth_preset_name(p):"";}
bool start(uint64_t g,unsigned p,bool synth){
 if(!g||g<=s.epoch||p>=presets())return false;
 if(s.running)synth_panic();
 s.epoch=g;s.running=true;s.synthesis=synth;s.stats={};s.filter_on=s.drive_on=false;
 s.filter.set_bypass(true);s.filter.reset();s.drive.set_bypass(true);s.drive.reset();
 synth_init(20261204);synth_set_preset(p);return true;
}
bool stop(uint64_t g){if(!valid(g))return false;synth_panic();s.running=false;return true;}
bool midi(uint64_t g,uint8_t st,uint8_t a,uint8_t b){
 if(!valid(g)||(st&15)!=0||a>127||b>127)return false;
 if(st==0xb0&&a==120){synth_panic();s.filter.reset();s.drive.reset();return true;}
 if(!s.synthesis)return false;
 switch(st&0xf0){case 0x90:if(b)synth_note_on(a,b);else synth_note_off(a);return true;case 0x80:synth_note_off(a);return true;case 0xb0:synth_control(a,b);return true;default:return false;}
}
bool effect(uint64_t g,unsigned slot,bool on,unsigned p){
 if(!valid(g)||slot>1||p>=3)return false;
 if(slot==0){s.filter.set_preset(p);s.filter.set_bypass(!on);s.filter_on=on;}
 else{s.drive.set_preset(p);s.drive.set_bypass(!on);s.drive_on=on;}return true;
}
bool render(uint64_t g,const int16_t* in,int16_t* out,unsigned n){
 if(!out||!n||n>max_frames)return false;
 if(!valid(g)){std::fill_n(out,2*n,int16_t(0));return false;}
 if(!s.synthesis){
   if(in&&in!=out)std::memmove(out,in,2*n*sizeof(int16_t));else if(!in)std::fill_n(out,2*n,int16_t(0));
 }else{
   synth_render(s.source.data(),n);
   for(unsigned j=0;j<2*n;++j){
     float x=s.source[j]+(in?float(in[j])/32768.f:0);
     if(!std::isfinite(x)){++s.stats.invalid;x=0;}
     if(x>32767.f/32768.f||x< -1.f)++s.stats.clipped;
     out[j]=int16_t(std::lround(std::clamp(x,-1.f,32767.f/32768.f)*32768.f));
   }
 }
 if(s.filter_on)s.filter.process(out,out,n);
 if(s.drive_on)s.drive.process(out,out,n);
 s.stats.frames+=n;return true;
}
Stats stats(){return s.stats;}
size_t state_bytes(){return sizeof(s)+synth_state_bytes();}
}
