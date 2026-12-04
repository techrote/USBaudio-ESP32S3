// SPDX-License-Identifier: MIT
// Native/offline evidence only. stdout is a machine-readable JSON receipt.
#include "dsp.hpp"
#include <chrono>
#include <iomanip>
#include <iostream>
#include <vector>

namespace {
template<unsigned Stride>std::vector<double> benchmark(const std::vector<int16_t>& input,fx08::Params params){
    fx08::EngineT<Stride> engine;engine.set_params(params,true);std::vector<int16_t> output(input.size());std::vector<double> times;volatile int64_t sink=0;
    for(unsigned rep=0;rep<7;++rep){engine.reset();auto start=std::chrono::steady_clock::now();for(unsigned loop=0;loop<8;++loop)engine.process(input.data(),output.data(),input.size()/2);auto end=std::chrono::steady_clock::now();int64_t sum=0;for(auto x:output)sum+=x;sink=sum;times.push_back(std::chrono::duration<double,std::nano>(end-start).count()/(8*(input.size()/2)));}
    if(sink==123456789)std::cerr<<sink;
    return times;
}
void array(const std::vector<double>& x){std::cout<<'[';for(unsigned i=0;i<x.size();++i){if(i)std::cout<<',';std::cout<<x[i];}std::cout<<']';}
struct Comparison{double rmse=0,max_error=0;bool exact=true;};
Comparison compare(const std::vector<int16_t>& input,fx08::Params p){
    fx08::EngineT<1> reference;fx08::EngineT<16> candidate;reference.set_params(p,true);candidate.set_params(p,true);reference.reset();candidate.reset();std::vector<int16_t>a(input.size()),b(input.size());reference.process(input.data(),a.data(),input.size()/2);candidate.process(input.data(),b.data(),input.size()/2);Comparison r;
    for(unsigned i=0;i<a.size();++i){double d=(static_cast<int>(a[i])-static_cast<int>(b[i]))/32768.0;r.rmse+=d*d;r.max_error=std::max(r.max_error,std::abs(d));r.exact=r.exact&&(a[i]==b[i]);}r.rmse=std::sqrt(r.rmse/a.size());return r;
}
}
int main(){
    constexpr double pi=3.1415926535897932384626433832795;
    std::vector<int16_t> source(48000*2);
    for(unsigned i=0;i<48000;++i){source[2*i]=static_cast<int16_t>(5000*std::sin(2*pi*440*i/48000)+2000*std::sin(2*pi*1900*i/48000));source[2*i+1]=static_cast<int16_t>(4500*std::sin(2*pi*330*i/48000)+1800*std::sin(2*pi*2700*i/48000));}
    fx08::Params fixed;fixed.cutoff_hz=1600;fixed.q=3;fixed.morph=.25f;fixed.lfo_octaves=0;fixed.envelope_octaves=0;fixed.drive=1;fixed.mix=.9f;fixed.output=.5f;
    auto moving=fixed;moving.lfo_octaves=1;moving.lfo_hz=.35f;moving.stereo_phase=.25f;
    const auto static_result=compare(source,fixed),dynamic_result=compare(source,moving);
    const auto static1=benchmark<1>(source,fixed),static16=benchmark<16>(source,fixed),dynamic1=benchmark<1>(source,moving),dynamic16=benchmark<16>(source,moving);
    // One PCM16 code RMS and eight codes peak, declared for this slow sweep.
    const bool passed=static_result.exact&&dynamic_result.rmse<(1.0/32768)&&dynamic_result.max_error<(8.0/32768);
    std::cout<<std::setprecision(10)<<"{\n\"specimen\":\"FX-08\",\"scope\":\"native host/offline; not S3 execution or USB capture\",\"engine_state_bytes\":"<<sizeof(fx08::Engine)<<",\"sample_rate_hz\":48000,\"comparison\":\"control coefficient work every 1 vs 16 audio frames; same TPT kernel, PCM inputs and physical-time smoothing constants\",\"input\":\"1 second deterministic stereo multisine; amplitudes in source; no stochastic input\",\n\"static\":{\"bit_exact\":"<<(static_result.exact?"true":"false")<<",\"rmse_full_scale\":"<<static_result.rmse<<",\"max_error_full_scale\":"<<static_result.max_error<<",\"stride1_ns_per_stereo_frame\":";array(static1);std::cout<<",\"stride16_ns_per_stereo_frame\":";array(static16);
    std::cout<<"},\n\"slow_modulation\":{\"frequency_hz\":0.35,\"depth_octaves\":1,\"envelope_modulation\":false,\"rmse_full_scale\":"<<dynamic_result.rmse<<",\"max_error_full_scale\":"<<dynamic_result.max_error<<",\"rmse_limit\":0.000030517578125,\"max_error_limit\":0.000244140625,\"stride1_ns_per_stereo_frame\":";array(dynamic1);std::cout<<",\"stride16_ns_per_stereo_frame\":";array(dynamic16);
    std::cout<<"},\n\"benchmark_frames_per_trial\":384000,\"benchmark_trials\":7,\"pass\":"<<(passed?"true":"false")<<",\"limitations\":[\"Decimated modulation is not equivalent at arbitrary modulation rates\",\"Same static output and bounded slow-modulation difference do not establish subjective quality\",\"No SIMD, physical CPU timing, USB deadline or target throughput claim\"]\n}\n";
    return passed?0:1;
}
