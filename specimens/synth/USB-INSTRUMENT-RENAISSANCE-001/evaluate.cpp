#include "graph.hpp"
#include "wav.hpp"
#include "speech.hpp"
#include "setup.hpp"
#include <sstream>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <iostream>
#include <string>
#include <vector>
using namespace instrument;
#define DIRECT(n) extern "C" { void instrument##n##_init(uint32_t); void instrument##n##_set_preset(unsigned); void instrument##n##_note_on(uint8_t,uint8_t); void instrument##n##_render(float*,size_t); }
DIRECT(0) DIRECT(1) DIRECT(2) DIRECT(3) DIRECT(4) DIRECT(5)
namespace {
struct Direct {void(*init)(uint32_t);void(*preset)(unsigned);void(*note)(uint8_t,uint8_t);void(*render)(float*,size_t);};
#define DIRECT_ROW(n) {instrument##n##_init,instrument##n##_set_preset,instrument##n##_note_on,instrument##n##_render}
const Direct donors[]={DIRECT_ROW(0),DIRECT_ROW(1),DIRECT_ROW(2),DIRECT_ROW(3),DIRECT_ROW(4),DIRECT_ROW(5)};

unsigned checks=0,failures=0;
void check(bool ok,const char* what){++checks;if(!ok){++failures;std::cerr<<"FAIL "<<what<<'\n';}}
std::uint64_t epoch=0;
Graph& g=Graph::instance();
using Block=std::array<int16_t,2*max_frames>;
bool open(int e,unsigned p){return g.start(++epoch,e,p);}
bool note(unsigned n,unsigned v){return g.midi(epoch,0x90,uint8_t(n),uint8_t(v));}
int tests(){
 Block in{},out{};
 // Exhaustive identity across all PCM16 codes, including negative full scale.
 check(open(input_only,0),"start input-only");
 for(unsigned at=0;at<65536;at+=384){
   unsigned n=std::min(384u,65536-at);
   for(unsigned i=0;i<n;++i)in[i]=int16_t(int(at+i)-32768);
   check(g.render(epoch,in.data(),out.data(),n/2),"identity render");
   check(std::equal(in.begin(),in.begin()+n,out.begin()),"all PCM16 codes");
 }
 auto before=in;check(g.render(epoch,in.data(),in.data(),192)&&in==before,"in-place identity");
 check(g.stop(epoch),"stop");
 check(!g.render(epoch,in.data(),out.data(),192)&&std::all_of(out.begin(),out.end(),[](auto x){return x==0;}),"stopped output zero");
 unsigned presets=0;
 for(unsigned e=0;e<engine_count;++e)for(unsigned p=0;p<Graph::info(e).presets;++p){
   ++presets;check(open(int(e),p),"start donor");
   check(!g.midi(epoch-1,0x90,60,100),"stale event denied");
   check(!g.start(epoch,int(e),p),"duplicate generation denied");
   check(note(60,100)&&note(67,90),"two notes");
   uint64_t energy=0;
   for(unsigned i=0;i<250;++i){
     check(g.render(epoch,nullptr,out.data(),192),"native block");
     for(auto x:out)energy+=uint64_t(int64_t(x)*x);
   }
   check(energy>0,"non-silent actual donor");
   check(g.diagnostics().nonfinite==0,"finite mix");
   check(g.midi(epoch,0xb0,120,0),"panic");
   check(g.render(epoch,nullptr,out.data(),192)&&g.diagnostics().voices==0,"panic voices");
   // Matched direct donor reference: fresh seed, patch, notes and same 192-frame partition.
   check(open(int(e),p)&&note(60,100)&&note(67,90),"direct-reference start");
   std::array<int16_t,192*2*8> observed{};
   for(unsigned k=0;k<8;++k)check(g.render(epoch,nullptr,observed.data()+k*384,192),"graph reference block");
   const auto& d=donors[e];d.init(20261204);d.preset(p);d.note(60,100);d.note(67,90);
   std::array<float,384> raw{};bool same=true;
   for(unsigned k=0;k<8;++k){d.render(raw.data(),192);for(unsigned j=0;j<384;++j){
     float x=raw[j];if(!std::isfinite(x)){same=false;continue;}
     auto pcm=int16_t(std::lround(std::clamp(x,-1.f,32767.f/32768.f)*32768.f));
     same&=pcm==observed[k*384+j];
   }}
   check(same,"dry graph vs direct native reference");
   check(open(int(e),p)&&note(60,100)&&note(67,90),"alternate partition start");
   bool partition=true;for(unsigned k=0;k<32;++k){
     check(g.render(epoch,nullptr,out.data(),48),"48-frame reference block");
     partition&=std::equal(out.begin(),out.begin()+96,observed.begin()+k*96);
   }
   check(partition,"dry 48/192 partition identity");
 }
 for(unsigned s=0;s<fx_count;++s)for(unsigned p=0;p<3;++p){
   check(open(input_only,0),"FX route start");
   check(g.effect(epoch,s,true,p),"FX preset");
   bool changed=false;
   for(unsigned k=0;k<300;++k){
     for(unsigned j=0;j<192;++j){in[2*j]=int16_t(10000*std::sin((k*192+j)*.057));in[2*j+1]=int16_t(7000*std::sin((k*192+j)*.083));}
     check(g.render(epoch,in.data(),out.data(),192),"FX block");
     changed|=in!=out;
   }
   check(changed,"FX not identity");
   check(g.effect(epoch,s,false,p)&&g.render(epoch,in.data(),out.data(),192)&&in==out,"exact disabled path");
 }
 check(!g.render(epoch,in.data(),out.data(),193),"oversized block denied");
 check(!g.gain(epoch,NAN),"nonfinite gain denied");
 check(open(input_only,0)&&g.trim(epoch,2),"post trim setup");
 in.fill(1000);g.render(epoch,in.data(),out.data(),192);g.render(epoch,in.data(),out.data(),192);
 check(std::all_of(out.begin(),out.end(),[](auto x){return x==2000;}),"settled post trim");
 in.fill(30000);g.render(epoch,in.data(),out.data(),192);
 check(g.diagnostics().post_clipped==384,"post trim clipping accounted");
 check(!g.trim(epoch,NAN)&&!g.trim(epoch,9),"invalid trim rejected");
 Setup s;s.engine=2;s.patch=1;s.gain=60;s.mod=90;s.trim=3;s.fx={1,0,2,3};
 std::stringstream ss;Setup read;check(write_setup(ss,s)&&read_setup(ss,read)&&read.engine==s.engine&&read.patch==s.patch&&read.gain==s.gain&&read.mod==s.mod&&read.trim==s.trim&&read.fx==s.fx,"setup roundtrip");
 std::istringstream malformed("USB-INSTRUMENT-PATCH-1 2 1 60 90 99 1 0 2 3");
 check(!read_setup(malformed,read)&&read.trim==3,"invalid setup does not mutate");
 for(unsigned v=0;v<2;++v){
   auto a=make_voice(v,"AH1 M IY1",true,0),b=make_voice(v,"AH1 M IY1",true,0),c=make_voice(v,"AH1 M IY1",true,700),d=make_voice(v,"Machine voice",false,0);
   check(a.error.empty()&&!a.stereo.empty()&&a.stereo.size()<=speech_max_frames*2,"voice bounded valid");
   check(a.stereo==b.stereo,"voice deterministic");
   check(c.error.empty()&&a.stereo!=c.stereo,"voice pitch changes output");
   check(d.error.empty()&&std::any_of(d.stereo.begin(),d.stereo.end(),[](auto x){return x!=0;}),"voice text non-silent");
   check(!make_voice(v,"INVALID",true,0).error.empty(),"invalid phoneme refused");
   check(!make_voice(v,std::string(96,'A'),false,0).error.empty(),"overlength text refused");
   check(open(input_only,0)&&g.effect(epoch,0,true,1),"voice FX setup");
   check(a.stereo.size()>=384&&g.render(epoch,a.stereo.data(),out.data(),192),"voice real graph input");
 }
 std::cout<<"checks="<<checks<<" failures="<<failures<<" native_presets="<<presets<<" resident_state_bytes="<<g.resident_state_bytes()<<" physical=NOT-RUN target_timing=NOT-RUN\n";
 return failures?1:0;
}
double percentile(const std::vector<double>& t,double p){return t[std::max<size_t>(1,size_t(std::ceil(p*t.size())))-1];}
int benchmark(){
 std::cout<<"engine,preset,frames,notes,fx_slots,blocks,p50_us,p95_us,p99_us,max_us,voices,clip_count,nonfinite\n";
 Block out{};
 for(unsigned e=0;e<engine_count;++e)for(unsigned n:{48u,96u,192u})for(unsigned notes:{1u,4u,8u})for(bool wet:{false,true}){
   if(!open(int(e),0))return 1;
   if(wet)for(unsigned s=0;s<fx_count;++s)if(!g.effect(epoch,s,true,0))return 1;
   for(unsigned i=0;i<notes;++i)if(!note(48+2*i,100))return 1;
   for(unsigned i=0;i<30;++i)g.render(epoch,nullptr,out.data(),n);
   std::vector<double> t;t.reserve(512);
   for(unsigned i=0;i<512;++i){
     auto start=std::chrono::steady_clock::now();
     if(!g.render(epoch,nullptr,out.data(),n))return 1;
     t.push_back(std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count());
   }
   std::sort(t.begin(),t.end());auto d=g.diagnostics();
   std::cout<<Graph::info(e).name<<",0,"<<n<<','<<notes<<','<<(wet?4:0)<<','<<t.size()<<','<<percentile(t,.5)<<','<<percentile(t,.95)<<','<<percentile(t,.99)<<','<<t.back()<<','<<d.voices<<','<<d.clipped<<','<<d.nonfinite<<'\n';
   if(d.nonfinite)return 1;
 }
 return 0;
}
int audition(const std::string& folder){
 std::filesystem::create_directories(folder);Block out{};
 for(unsigned e=0;e<engine_count;++e)for(unsigned p=0;p<Graph::info(e).presets;++p)for(bool wet:{false,true}){
   if(!open(int(e),p))return 1;
   if(wet){g.effect(epoch,0,true,p%3);g.effect(epoch,3,true,p%3);g.trim(epoch,4); }
   std::vector<int16_t> pcm;pcm.reserve(6*48000*2);
   constexpr unsigned chord[3][3]={{48,55,63},{51,58,65},{53,60,67}};
   for(unsigned k=0;k<1500;++k){
     if(k%400==0&&k<1200)for(auto n:chord[k/400])note(n,100);
     if(k%400==300&&k<1200)for(auto n:chord[k/400])note(n,0);
     if(!g.render(epoch,nullptr,out.data(),192))return 1;
     pcm.insert(pcm.end(),out.begin(),out.end());
   }
   auto path=(std::filesystem::path(folder)/(std::to_string(e)+"-"+std::to_string(p)+(wet?"-wet.wav":"-dry.wav"))).string();
   if(!write_wav(path,pcm))return 1;
   auto d=g.diagnostics();std::cout<<path<<" "<<Graph::preset_name(e,p)<<" peak="<<d.peak<<" clips="<<d.clipped<<" post_clips="<<d.post_clipped<<" nonfinite="<<d.nonfinite<<'\n';
   if(d.nonfinite||d.peak==0)return 1;
 }
 for(unsigned v=0;v<2;++v)for(bool phones:{false,true})for(int cents:{0,700}){
   auto clip=make_voice(v,phones?"AH1 M IY1 OW1":"Machine voice",phones,cents);
   if(!clip.error.empty())return 1;
   auto path=(std::filesystem::path(folder)/("voice-"+std::to_string(v)+(phones?"-phones-":"-text-")+std::to_string(cents)+".wav")).string();
   if(!write_wav(path,clip.stereo))return 1;
   std::cout<<path<<" native voice frames="<<clip.stereo.size()/2<<"\\n";
 }
 return 0;
}
}
int main(int argc,char**argv){
 if(argc==2&&std::string(argv[1])=="test")return tests();
 if(argc==2&&std::string(argv[1])=="benchmark")return benchmark();
 if(argc==3&&std::string(argv[1])=="audition")return audition(argv[2]);
 std::cerr<<"instrument-evaluate test | benchmark | audition DIRECTORY\n";return 2;
}
