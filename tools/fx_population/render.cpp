// Offline/native evidence only. No USB or target execution.
#include "dsp.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
using Engine = FX_NAMESPACE::Engine;
static uint16_t u16(const uint8_t *p) { return uint16_t(p[0]) | (uint16_t(p[1])<<8); }
static uint32_t u32(const uint8_t *p) { return uint32_t(u16(p)) | (uint32_t(u16(p+2))<<16); }
static void put16(std::ostream& s,uint16_t v){s.put(char(v));s.put(char(v>>8));}
static void put32(std::ostream& s,uint32_t v){put16(s,uint16_t(v));put16(s,uint16_t(v>>16));}
static std::vector<int16_t> load(const char *path) {
    std::ifstream f(path,std::ios::binary);
    if (!f) throw std::runtime_error("Cannot open WAV");
    std::vector<uint8_t> b((std::istreambuf_iterator<char>(f)),{});
    if(b.size()<44||std::memcmp(b.data(),"RIFF",4)||std::memcmp(b.data()+8,"WAVE",4))
        throw std::runtime_error("Expected RIFF WAV");
    bool format=false;
    for(size_t p=12;p+8<=b.size();) {
        const auto n=size_t(u32(b.data()+p+4));
        if(n>b.size()-p-8) throw std::runtime_error("Truncated chunk");
        if(!std::memcmp(b.data()+p,"fmt ",4)) {
            if(n<16||u16(b.data()+p+8)!=1||u16(b.data()+p+10)!=2||
               u32(b.data()+p+12)!=48000||u16(b.data()+p+22)!=16)
                throw std::runtime_error("Expected 48k stereo PCM16");
            format=true;
        }
        if(!std::memcmp(b.data()+p,"data",4)) {
            if(!format||n%4) throw std::runtime_error("Invalid PCM format or alignment");
            std::vector<int16_t> x(n/2);
            for(size_t i=0;i<x.size();++i) {
                uint16_t v=u16(b.data()+p+8+2*i);
                x[i]=int16_t(v<32768?int(v):int(v)-65536);
            }
            return x;
        }
        p+=8+n+(n&1);
    }
    throw std::runtime_error("No PCM chunk");
}
static void save(const char *path,const std::vector<int16_t>& x) {
    std::ofstream f(path,std::ios::binary);
    if(!f) throw std::runtime_error("Cannot create WAV");
    f.write("RIFF",4);put32(f,uint32_t(36+x.size()*2));f.write("WAVEfmt ",8);
    put32(f,16);put16(f,1);put16(f,2);put32(f,48000);put32(f,192000);
    put16(f,4);put16(f,16);f.write("data",4);put32(f,uint32_t(x.size()*2));
    for(auto v:x)put16(f,uint16_t(v));
    if(!f)throw std::runtime_error("WAV write failed");
}
int main(int argc,char **argv) try {
    if(argc==2&&std::string(argv[1])=="--info") {
        std::cout<<"{\"engine_bytes\":"<<sizeof(Engine)<<",\"sample_rate\":48000,\"presets\":[";
        for(unsigned i=0;i<Engine::preset_count;++i)
            std::cout<<(i?",":"")<<"\""<<Engine::preset_name(i)<<"\"";
        std::cout<<"]}\n";return 0;
    }
    if(argc<4)throw std::runtime_error("render INPUT.wav OUTPUT.wav PRESET [--bypass] | render --benchmark INPUT.wav RAW.csv PRESET");
    const bool benchmark=std::string(argv[1])=="--benchmark";
    if(benchmark && argc<5)throw std::runtime_error("Benchmark requires a preset");
    const int preset=std::stoi(argv[benchmark?4:3]);
    if(preset<0||unsigned(preset)>=Engine::preset_count)throw std::runtime_error("Preset outside range");
    const auto input=load(argv[benchmark?2:1]);
    std::vector<int16_t> output(input.size());
    Engine e;
    e.set_preset(unsigned(preset));e.reset();
    if(!benchmark && argc>4 && std::string(argv[4])=="--bypass")e.set_bypass(true);
    std::ofstream raw;
    if(benchmark){raw.open(argv[3]);if(!raw)throw std::runtime_error("Cannot create timing CSV");
        raw<<"repetition,block,frames,nanoseconds\n";}
    volatile int64_t digest=0;
    for(unsigned rep=0;rep<(benchmark?6u:1u);++rep) {
        e.reset();
        for(size_t pos=0;pos<input.size()/2;pos+=48) {
            const size_t n=std::min(size_t(48),input.size()/2-pos);
            const auto a=std::chrono::steady_clock::now();
            e.process(input.data()+2*pos,output.data()+2*pos,n);
            const auto b=std::chrono::steady_clock::now();
            if(benchmark && rep)raw<<rep<<','<<pos/48<<','<<n<<','
                <<std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count()<<'\n';
            digest+=output[2*pos];
        }
    }
    if(!benchmark)save(argv[2],output);
    std::cout<<"{\"scope\":\"HOST-NATIVE-OFFLINE\",\"frames\":"<<input.size()/2
             <<",\"preset\":"<<preset<<",\"digest\":"<<digest
             <<",\"physical_usb\":\"NOT-RUN\"}\n";
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
