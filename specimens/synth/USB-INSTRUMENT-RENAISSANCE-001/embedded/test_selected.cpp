#include "main/selected_graph.hpp"
#include <array>
#include <algorithm>
#include <iostream>
using namespace selected_graph;
int main(){
 unsigned checks=0,failures=0;
 auto test=[&](bool v){++checks;failures+=!v;};
 std::array<int16_t,384> in{},out{};
 uint64_t gen=0;
 test(start(++gen,0,false));
 for(unsigned at=0;at<65536;at+=384){
   unsigned n=std::min(384u,65536-at);
   for(unsigned j=0;j<n;++j)in[j]=int16_t(int(at+j)-32768);
   test(render(gen,in.data(),out.data(),n/2));
   test(std::equal(in.begin(),in.begin()+n,out.begin()));
 }
 test(stop(gen));test(!render(gen,in.data(),out.data(),192));
 for(unsigned p=0;p<presets();++p)for(bool wet:{false,true}){
   test(start(++gen,p,true));test(!midi(gen-1,0x90,60,100));test(midi(gen,0x90,60,100));
   test(midi(gen,0x90,67,90));
   if(wet){test(effect(gen,0,true,0));test(effect(gen,1,true,0));}
   uint64_t energy=0;
   for(unsigned k=0;k<250;++k){test(render(gen,nullptr,out.data(),192));for(auto x:out)energy+=uint64_t(int64_t(x)*x);}
   test(energy>0);test(stats().invalid==0);test(midi(gen,0xb0,120,0));
   test(render(gen,nullptr,out.data(),192));test(stop(gen));
 }
 std::cout<<"selected-graph checks="<<checks<<" failures="<<failures<<" state_bytes="<<state_bytes()<<" target_execution=NOT-RUN USB=ABSENT\n";
 return failures?1:0;
}
