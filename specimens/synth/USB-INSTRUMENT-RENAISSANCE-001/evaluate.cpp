#include "graph.hpp"
#include "wav.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <iostream>
#include <string>
#include <vector>
using namespace instrument;
namespace {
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
 check(g.render(epoch,in.data(),in.data(),192),"in-place");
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
   if(wet){g.effect(epoch,0,true,p%3);g.effect(epoch,3,true,p%3);}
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
   auto d=g.diagnostics();std::cout<<path<<" "<<Graph::preset_name(e,p)<<" peak="<<d.peak<<" clips="<<d.clipped<<" nonfinite="<<d.nonfinite<<'\n';
   if(d.nonfinite||d.peak==0)return 1;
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
