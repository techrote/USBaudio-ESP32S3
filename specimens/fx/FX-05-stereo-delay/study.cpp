// SPDX-License-Identifier: MIT
// Matched stereo delay storage study. Host timings are not S3 estimates.
#include "dsp.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <vector>

namespace {
using Clock=std::chrono::steady_clock;
constexpr std::size_t frames=6*48000, block=64, trials=5;
volatile int64_t checksum=0;
struct Timing { double median,p95,maximum; };
Timing summarize(std::vector<double> v) {
    std::sort(v.begin(),v.end());
    return {v[v.size()/2],v[static_cast<std::size_t>(0.95*(v.size()-1))],v.back()};
}
template<typename Engine> Timing benchmark(const std::vector<int16_t>& input,
                                           std::vector<int16_t>& output,
                                           std::ofstream& raw,const char* name) {
    auto engine=std::make_unique<Engine>();engine->set_preset(2);
    std::vector<double> durations;durations.reserve(frames/block*trials);
    for(unsigned trial=0;trial<trials;++trial) {
        engine->reset();
        for(std::size_t at=0;at<frames;at+=block) {
            const auto start=Clock::now();
            engine->process(input.data()+2*at,output.data()+2*at,block);
            const double ns=std::chrono::duration<double,std::nano>(Clock::now()-start).count();
            durations.push_back(ns);
            if(raw)raw<<name<<','<<trial<<','<<at<<','<<ns<<'\n';
        }
        for(auto x:output)checksum+=x;
    }
    return summarize(durations);
}
void print_timing(const char* name,const Timing& t) {
    std::cout<<"{\"variant\":\""<<name<<"\",\"unit\":\"native_host_ns_per_64_stereo_frames\",\"blocks\":"
             <<frames/block*trials<<",\"median\":"<<t.median<<",\"p95\":"<<t.p95<<",\"maximum\":"<<t.maximum<<'}';
}
}

int main(int argc,char** argv) {
    std::ofstream raw;
    if(argc>1){raw.open(argv[1]);if(!raw){std::cerr<<"Cannot open timing output\n";return 2;}raw<<"variant,trial,start_frame,host_nanoseconds\n";}
    constexpr double pi=3.14159265358979323846;
    std::vector<int16_t> input(frames*2),compact(frames*2),floating(frames*2);
    uint32_t seed=0x93217dab;
    for(std::size_t n=0;n<frames;++n) {
        seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;
        const double t=double(n)/48000;
        const double envelope=std::exp(-7.0*std::fmod(t,0.375));
        const double noise=(double(seed&65535)/32768-1)*0.02;
        input[2*n]=fx05::pcm16(float(envelope*(0.25*std::sin(2*pi*220*t)+0.10*std::sin(2*pi*997*t))+noise));
        input[2*n+1]=fx05::pcm16(float(envelope*(0.22*std::sin(2*pi*330*t)+0.07*std::sin(2*pi*1543*t))-noise));
    }
    const Timing pcm=benchmark<fx05::Engine>(input,compact,raw,"pcm16_history");
    const Timing flt=benchmark<fx05::FloatEngine>(input,floating,raw,"float32_history");
    double error=0,signal=0;int max_error=0;
    for(std::size_t i=0;i<compact.size();++i){int d=int(compact[i])-floating[i];max_error=std::max(max_error,std::abs(d));error+=double(d)*d;signal+=double(floating[i])*floating[i];}
    const double rms=std::sqrt(error/compact.size());
    const double snr=10*std::log10(signal/std::max(error,1e-20));
    // This is a fixed-stimulus regression gate, not a universal audio quality
    // guarantee. A changed precision contract must be reviewed, not retoleranced.
    const bool pass=max_error<=4 && rms<1;
    std::cout<<std::setprecision(10)<<"{\n\"specimen\":\"FX-05\",\"scope\":\"HOST-REPRODUCED; no S3 timing inferred\",\n"
             <<"\"compiler\":\""<<__VERSION__<<"\",\"sample_rate_hz\":48000,\"stereo_frames\":"<<frames
             <<",\"input_seed\":\"0x93217dab\",\"preset\":2,\"trials\":"<<trials<<",\n"
             <<"\"comparison\":\"identical delay algorithm, controls, PCM I/O, stimulus and deadband; only persistent history storage differs\",\n"
             <<"\"compact_history_bytes\":"<<fx05::Engine::history_bytes<<",\"float_history_bytes\":"<<fx05::FloatEngine::history_bytes<<",\n"
             <<"\"max_pcm_difference\":"<<max_error<<",\"rms_pcm_difference\":"<<rms<<",\"signal_to_difference_db\":"<<snr<<",\n\"timing\":[";
    print_timing("pcm16_history",pcm);std::cout<<',';print_timing("float32_history",flt);
    std::cout<<"],\n\"precision_gate\":"<<(pass?"true":"false")<<",\"physical\":\"NOT-RUN\",\"checksum\":"<<checksum<<"\n}\n";
    return pass?0:1;
}
