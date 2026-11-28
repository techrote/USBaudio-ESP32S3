// SPDX-License-Identifier: MIT
// Cost/quality exploration of linear versus Catmull-Rom delay interpolation.
// Outputs have DIFFERENT accuracy. Timings cannot establish equal-quality wins.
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
constexpr double pi=3.14159265358979323846;
constexpr unsigned frames=48000, block=64, trials=5;
volatile int64_t checksum=0;
struct Response{double hz,rms_error,maximum_error,signal_error_db,gain;};
Response response(fx06::Interpolation interpolation,double hz) {
    auto e=std::make_unique<fx06::Engine>();fx06::Params p;
    p.base_ms=480.5f/48;p.depth_ms=0;p.rate_hz=0;p.stereo_phase=0;
    p.feedback=p.cross_feedback=p.damping=0;p.wet=p.input_gain=p.output_gain=1;p.voices=3;p.interpolation=interpolation;
    e->set_params(p);e->reset();
    std::vector<int16_t> input(2*frames),output(2*frames);
    for(unsigned n=0;n<frames;++n)input[2*n]=input[2*n+1]=static_cast<int16_t>(std::lround(12000*std::sin(2*pi*hz*n/48000)));
    e->process(input.data(),output.data(),frames);
    double error=0,signal=0,outpower=0,maxerror=0;
    for(unsigned n=1000;n<frames;++n) {
        const double ideal=12000*std::sin(2*pi*hz*(n-480.5)/48000);
        const double difference=output[2*n]-ideal;
        error+=difference*difference;signal+=ideal*ideal;outpower+=double(output[2*n])*output[2*n];maxerror=std::max(maxerror,std::abs(difference));
    }
    return {hz,std::sqrt(error/(frames-1000)),maxerror,10*std::log10(signal/std::max(error,1e-20)),std::sqrt(outpower/signal)};
}
struct Timing{double median,p95,maximum;};
Timing benchmark(fx06::Interpolation mode,std::ofstream& raw,const char* name) {
    auto e=std::make_unique<fx06::Engine>();fx06::Params p;p.interpolation=mode;e->set_params(p);
    std::vector<int16_t> input(frames*2),output(frames*2);
    uint32_t seed=0x5fabac41;
    for(auto& v:input){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;v=static_cast<int16_t>(int(seed&16383)-8192);}
    std::vector<double> times;times.reserve(frames/block*trials);
    for(unsigned trial=0;trial<trials;++trial) {
        e->reset();
        for(unsigned at=0;at<frames;at+=block) {
            const auto start=std::chrono::steady_clock::now();e->process(input.data()+2*at,output.data()+2*at,block);
            const double ns=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-start).count();times.push_back(ns);
            if(raw)raw<<name<<','<<trial<<','<<at<<','<<ns<<'\n';
        }
        for(auto v:output)checksum+=v;
    }
    std::sort(times.begin(),times.end());return{times[times.size()/2],times[std::size_t(0.95*(times.size()-1))],times.back()};
}
}

int main(int argc,char**argv) {
    std::ofstream raw;if(argc>1){raw.open(argv[1]);if(!raw){std::cerr<<"Cannot open output\n";return 2;}raw<<"variant,trial,start_frame,host_nanoseconds\n";}
    std::cout<<std::setprecision(10)<<"{\n\"specimen\":\"FX-06\",\"scope\":\"HOST-REPRODUCED; no S3 timing inferred\",\n\"compiler\":\""<<__VERSION__<<"\",\n"
             <<"\"response_method\":\"480.5-frame constant delay, stereo sine amplitude 12000 PCM, analytic continuous sine oracle, first 1000 frames excluded\",\n"
             <<"\"quality_warning\":\"linear and cubic outputs are different quality; cost/accuracy tradeoff, not an equal-quality acceleration claim\",\n\"responses\":[";
    bool first=true,pass=true;
    for(double hz:{1000.0,6000.0,12000.0}) {
        const Response linear=response(fx06::Interpolation::linear,hz),cubic=response(fx06::Interpolation::cubic,hz);
        pass &= cubic.rms_error<linear.rms_error;
        for(unsigned mode=0;mode<2;++mode) {
            const Response& r=mode?cubic:linear;if(!first)std::cout<<',';first=false;
            std::cout<<"{\"interpolation\":\""<<(mode?"cubic":"linear")<<"\",\"frequency_hz\":"<<hz<<",\"rms_error_pcm\":"<<r.rms_error
                     <<",\"maximum_error_pcm\":"<<r.maximum_error<<",\"signal_to_error_db\":"<<r.signal_error_db<<",\"gain\":"<<r.gain<<'}';
        }
    }
    std::cout<<"],\n\"timing_workload\":\"48000 frames, five trials, default three-voice modulated stereo chorus, seeded noise 0x5fabac41, persistent state, 64-frame calls\",\n\"timing\":[";
    for(unsigned mode=0;mode<2;++mode) {
        const char* name=mode?"cubic":"linear";const Timing t=benchmark(mode?fx06::Interpolation::cubic:fx06::Interpolation::linear,raw,name);
        if(mode)std::cout<<',';
        std::cout<<"{\"interpolation\":\""<<name<<"\",\"unit\":\"native_host_ns_per_64_stereo_frames\",\"blocks\":"<<frames/block*trials
                 <<",\"median\":"<<t.median<<",\"p95\":"<<t.p95<<",\"maximum\":"<<t.maximum<<'}';
    }
    std::cout<<"],\n\"cubic_improves_three_test_frequencies\":"<<(pass?"true":"false")<<",\"history_bytes\":"<<fx06::Engine::history_bytes
             <<",\"sine_table_bytes\":"<<sizeof(fx06::sine_table)<<",\"physical\":\"NOT-RUN\",\"checksum\":"<<checksum<<"\n}\n";
    return pass?0:1;
}
