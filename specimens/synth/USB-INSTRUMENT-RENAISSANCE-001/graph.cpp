#include "graph.hpp"
#include "../../fx/FX-05-stereo-delay/dsp.hpp"
#include "../../fx/FX-06-orbit-modulation/dsp.hpp"
#include "../../fx/FX-07-adaa-saturator/dsp.hpp"
#include "../../fx/FX-08-resonant-filter/dsp.hpp"
#include <algorithm>
#include <cmath>
#include <cstring>

#define DECL(n) extern "C" { \
void instrument##n##_init(uint32_t); unsigned instrument##n##_preset_count(); \
const char* instrument##n##_preset_name(unsigned); void instrument##n##_set_preset(unsigned); \
void instrument##n##_note_on(uint8_t,uint8_t); void instrument##n##_note_off(uint8_t); \
void instrument##n##_control(uint8_t,uint8_t); void instrument##n##_panic(); \
void instrument##n##_render(float*,size_t); size_t instrument##n##_state_bytes(); \
unsigned instrument##n##_active_voices(); }
DECL(0) DECL(1) DECL(2) DECL(3) DECL(4) DECL(5)
namespace instrument {
namespace {
struct Engine {
 const char* name; void(*init)(uint32_t); unsigned(*count)(); const char*(*name_of)(unsigned);
 void(*preset)(unsigned); void(*on)(uint8_t,uint8_t); void(*off)(uint8_t);
 void(*cc)(uint8_t,uint8_t); void(*panic)(); void(*render)(float*,size_t);
 size_t(*bytes)(); unsigned(*voices)();
};
#define ROW(n,label) {label,instrument##n##_init,instrument##n##_preset_count,instrument##n##_preset_name,instrument##n##_set_preset,instrument##n##_note_on,instrument##n##_note_off,instrument##n##_control,instrument##n##_panic,instrument##n##_render,instrument##n##_state_bytes,instrument##n##_active_voices}
const Engine engines[]={ROW(0,"Copperline"),ROW(1,"Prismatic"),ROW(2,"Phase Garden"),ROW(3,"Modal Glass"),ROW(4,"String Field"),ROW(5,"Seed Choir")};
fx08::Engine filter; fx07::Engine drive; fx06::Engine modulation; fx05::Engine delay;
template<class T> void configure(T& fx,bool enable,unsigned p) { fx.set_preset(p); fx.set_bypass(!enable); }
template<class T> void reset(T& fx) { fx.set_bypass(true); fx.reset(); }
}
Graph& Graph::instance(){ static Graph g; return g; }
EngineInfo Graph::info(unsigned i){ if(i>=engine_count)return {"",0,0};const auto&e=engines[i];return {e.name,e.count(),e.bytes()}; }
const char* Graph::preset_name(unsigned i,unsigned p){return i<engine_count&&p<engines[i].count()?engines[i].name_of(p):"";}
const char* Graph::effect_name(unsigned slot){static const char* names[]={"Resonant filter","ADAA saturation","Orbit modulation","Stereo delay"};return slot<fx_count?names[slot]:"";}
const char* Graph::effect_preset(unsigned s,unsigned p){if(p>=3)return "";switch(s){case 0:return filter.preset_name(p);case 1:return drive.preset_name(p);case 2:return modulation.preset_name(p);case 3:return delay.preset_name(p);default:return "";}}
bool Graph::valid(uint64_t g){if(!running_||g!=epoch_){++stats_.rejected;return false;}return true;}
bool Graph::start(uint64_t g,int e,unsigned p,uint32_t seed){
 if(!g||g<=epoch_||e<input_only||e>=int(engine_count)||(e>=0&&p>=engines[e].count())||(e==input_only&&p!=0))return false;
 if(running_&&engine_>=0)engines[engine_].panic();
 epoch_=g;engine_=e;running_=true;stats_={};gain_=target_=trim_=trim_target_=1;enabled_.fill(false);
 reset(filter);reset(drive);reset(modulation);reset(delay);
 if(e>=0){engines[e].init(seed);engines[e].preset(p);}
 return true;
}
bool Graph::stop(uint64_t g){if(!valid(g))return false;if(engine_>=0)engines[engine_].panic();running_=false;stats_.voices=0;return true;}
bool Graph::midi(uint64_t g,uint8_t status,uint8_t a,uint8_t b){
 if(!valid(g)||a>127||b>127||(status&15)!=0)return false;
 if(engine_<0){if(status==0xb0&&a==120){filter.reset();drive.reset();modulation.reset();delay.reset();return true;}return false;}
 const auto&e=engines[engine_];
 switch(status&0xf0){case 0x90:if(b)e.on(a,b);else e.off(a);break;case 0x80:e.off(a);break;case 0xb0:if(a==120){e.panic();filter.reset();drive.reset();modulation.reset();delay.reset();}else e.cc(a,b);break;default:return false;}return true;
}
bool Graph::effect(uint64_t g,unsigned s,bool enable,unsigned p){
 if(!valid(g)||s>=fx_count||p>=3)return false;
 switch(s){case 0:configure(filter,enable,p);break;case 1:configure(drive,enable,p);break;case 2:configure(modulation,enable,p);break;case 3:configure(delay,enable,p);break;}
 enabled_[s]=enable;return true;
}
bool Graph::gain(uint64_t g,float x){if(!valid(g)||!std::isfinite(x)||x<0||x>1)return false;target_=x;return true;}
bool Graph::trim(uint64_t g,float x){if(!valid(g)||!std::isfinite(x)||x<0||x>8)return false;trim_target_=x;return true;}
bool Graph::render(uint64_t g,const int16_t* in,int16_t* out,unsigned n){
 if(!out||!n||n>max_frames){++stats_.rejected;return false;}
 if(!valid(g)){std::fill_n(out,2*n,int16_t(0));return false;}
 if(engine_>=0)engines[engine_].render(synth_.data(),n);
 // Unity input-only path preserves every PCM16 code before enabled FX.
 if(engine_==input_only&&gain_==1&&target_==1){
   if(in&&in!=out)std::memmove(out,in,2*n*sizeof(*out));else if(!in)std::fill_n(out,2*n,int16_t(0));
 }else{
   for(unsigned i=0;i<n;++i){
     gain_+=std::clamp(target_-gain_,-1.f/240.f,1.f/240.f);
     for(unsigned ch=0;ch<2;++ch){
       unsigned j=2*i+ch;float x=in?float(in[j])/32768.f:0;
       if(engine_>=0)x+=synth_[j];
       x*=gain_;
       if(!std::isfinite(x)){++stats_.nonfinite;x=0;}
       if(x>32767.f/32768.f||x< -1.f)++stats_.clipped;
       out[j]=static_cast<int16_t>(std::lround(std::clamp(x,-1.f,32767.f/32768.f)*32768.f));
     }
   }
 }
 if(enabled_[0])filter.process(out,out,n);
 if(enabled_[1])drive.process(out,out,n);
 if(enabled_[2])modulation.process(out,out,n);
 if(enabled_[3])delay.process(out,out,n);
 if(trim_!=1||trim_target_!=1){
   for(unsigned i=0;i<n;++i){
     trim_+=std::clamp(trim_target_-trim_,-7.f/240.f,7.f/240.f);
     for(unsigned ch=0;ch<2;++ch){
       unsigned j=2*i+ch;float x=float(out[j])*trim_;
       if(x>32767||x< -32768)++stats_.post_clipped;
       out[j]=int16_t(std::lround(std::clamp(x,-32768.f,32767.f)));
     }
   }
 }
 for(unsigned j=0;j<2*n;++j)stats_.peak=std::max(stats_.peak,std::abs(float(out[j])/32768.f));
 stats_.frames+=n;stats_.voices=engine_>=0?engines[engine_].voices():0;return true;
}
size_t Graph::resident_state_bytes()const{
 size_t n=sizeof(*this)+sizeof(filter)+sizeof(drive)+sizeof(modulation)+sizeof(delay);
 for(const auto&e:engines)n+=e.bytes();
 return n;
}
}
