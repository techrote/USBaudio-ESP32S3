// Independent population-wide contract checks; no algorithm implementation shared.
#include "dsp.hpp"
#include <array>
#include <cstdio>
#include <cstdlib>
#include <vector>
using Engine=FX_NAMESPACE::Engine;
static unsigned checks=0;
static void check(bool value,const char* what){
    ++checks;if(!value){std::fprintf(stderr,"FAIL %s\n",what);std::exit(1);}
}
int main(){
    constexpr size_t frames=96000;
    std::vector<int16_t> in(2*frames),a(in.size()),b(in.size()),zero(in.size());
    uint32_t rng=0xC0FFEE12;
    for(auto& x:in){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;x=int16_t(int(rng&0xffff)-32768);}
    Engine first,second;
    for(unsigned preset=0;preset<3;++preset){
        first.set_preset(preset);first.reset();
        second.set_preset(preset);second.reset();
        for(size_t pos=0;pos<frames;pos+=48)first.process(in.data()+pos*2,a.data()+pos*2,std::min(size_t(48),frames-pos));
        const std::array<size_t,6> chunks{1,7,49,113,16,241};
        size_t k=0;
        for(size_t pos=0;pos<frames;){size_t n=std::min(chunks[k++%chunks.size()],frames-pos);
            second.process(in.data()+pos*2,b.data()+pos*2,n);pos+=n;}
        check(a==b,"segmentation does not change PCM output");
        check(a!=in,"preset transforms nonzero signal");
        first.reset();first.process(in.data(),b.data(),frames);
        check(a==b,"reset restores deterministic preset state");
        second.reset();b=in;second.process(b.data(),b.data(),frames);
        check(a==b,"in-place processing preserves stereo");
        first.reset();first.process(zero.data(),b.data(),frames);
        check(b==zero,"fresh reset plus silence is exact silence");
    }
    first.set_bypass(true);first.process(in.data(),a.data(),frames);
    check(a==in,"bypass preserves stereo-distinct full-range input");
    for(size_t i=0;i<65536;++i){in[i*2]=int16_t(int(i)-32768);in[i*2+1]=int16_t(32767-int(i));}
    first.process(in.data(),a.data(),65536);
    check(std::equal(in.begin(),in.begin()+131072,a.begin()),"every PCM16 code exact in both channels");
    first.reset();first.process(in.data(),a.data(),frames);
    check(a==in,"reset preserves bypass setting");
    std::printf("{\"suite\":\"independent-block-reset-bypass\",\"checks\":%u,\"failures\":0}\n",checks);
}
