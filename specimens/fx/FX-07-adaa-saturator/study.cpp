// SPDX-License-Identifier: MIT
// Native/offline evidence only. stdout is a machine-readable JSON receipt.
#include "dsp.hpp"
#include <chrono>
#include <complex>
#include <iomanip>
#include <iostream>
#include <vector>

namespace {
constexpr double pi=3.1415926535897932384626433832795;
double magnitude(const std::vector<float>& x,unsigned frequency){
    std::complex<double> sum{};
    for(std::size_t i=0;i<x.size();++i){double a=-2*pi*frequency*i/48000;sum+=static_cast<double>(x[i])*std::complex<double>(std::cos(a),std::sin(a));}
    return 2*std::abs(sum)/x.size();
}
double primitive(double x){double a=std::abs(x);return a>1?a-.375:x*x*(.75-.125*x*x);}
float direct_double(float a,float b){double d=static_cast<double>(a)-b;if(std::abs(d)<1e-5){double x=.5*(static_cast<double>(a)+b);return static_cast<float>(x>=1?1:x<=-1?-1:x*(1.5-.5*x*x));}return static_cast<float>((primitive(a)-primitive(b))/d);}
template<class F>std::vector<double> benchmark(F function,const std::vector<float>& x){
    volatile double sink=0;std::vector<double> times;
    for(unsigned rep=0;rep<7;++rep){auto begin=std::chrono::steady_clock::now();double result=0;for(unsigned loop=0;loop<64;++loop)for(std::size_t i=1;i<x.size();++i)result+=function(x[i],x[i-1]);auto end=std::chrono::steady_clock::now();sink=result;times.push_back(std::chrono::duration<double,std::nano>(end-begin).count()/(64*(x.size()-1)));}
    if(sink==123456789)std::cerr<<sink;
    return times;
}
void array(const std::vector<double>& values){std::cout<<'[';for(std::size_t i=0;i<values.size();++i){if(i)std::cout<<',';std::cout<<values[i];}std::cout<<']';}
}
int main(){
    std::cout<<std::setprecision(10)<<"{\n\"specimen\":\"FX-07\",\"scope\":\"native host/offline; not S3 timing or USB capture\",\"sample_rate_hz\":48000,\"engine_state_bytes\":"<<sizeof(fx07::Engine)<<",\n\"spectral_method\":\"48000 coherent samples; cubic input peak 0.9; exact fundamental and third bins; no tone/DC/mix stages\",\n\"spectral_rows\":[\n";
    bool first=true;
    for(unsigned frequency:{1000u,4000u,7000u,10000u,11000u,14000u,17000u}){
        std::vector<float> plain(48000),adaa(48000);float previous=.9f*std::sin(-2*pi*frequency/48000);
        for(unsigned i=0;i<48000;++i){float x=.9f*std::sin(2*pi*frequency*i/48000);plain[i]=fx07::Curve::shape(x);adaa[i]=fx07::Curve::average(x,previous);previous=x;}
        unsigned third=(3*frequency)%48000;if(third>24000)third=48000-third;
        double pf=magnitude(plain,frequency),af=magnitude(adaa,frequency),pt=magnitude(plain,third),at=magnitude(adaa,third);
        if(!first)std::cout<<",\n";
        first=false;
        std::cout<<"{\"frequency_hz\":"<<frequency<<",\"third_bin_hz\":"<<third<<",\"third_is_alias\":"<<(3*frequency>=24000?"true":"false")<<",\"plain_fundamental\":"<<pf<<",\"adaa_fundamental\":"<<af<<",\"plain_third\":"<<pt<<",\"adaa_third\":"<<at<<",\"third_relative_reduction_db\":"<<20*std::log10((pt/pf)/(at/af))<<",\"adaa_fundamental_droop_db\":"<<20*std::log10(af/pf)<<'}';
    }
    std::vector<float> signal(4096);for(unsigned i=0;i<signal.size();++i)signal[i]=.9f*std::sin(2*pi*10000*i/48000);
    double error=0;for(unsigned i=1;i<signal.size();++i)error=std::max(error,std::abs(static_cast<double>(fx07::Curve::average(signal[i],signal[i-1])-direct_double(signal[i],signal[i-1]))));
    auto fast=benchmark(fx07::Curve::average,signal),reference=benchmark(direct_double,signal),plain=benchmark([](float a,float){return fx07::Curve::shape(a);},signal);
    std::cout<<"\n],\n\"matched_arithmetic_comparison\":{\"baseline\":\"double antiderivative divided difference rounded to float\",\"candidate\":\"float factored polynomial and knot-split integration\",\"frames_per_trial\":262080,\"trials\":7,\"max_abs_error\":"<<error<<",\"tolerance\":5e-7,\"pass\":"<<(error<5e-7?"true":"false")<<",\"fast_ns_per_mono_sample\":";array(fast);std::cout<<",\"reference_ns_per_mono_sample\":";array(reference);std::cout<<",\"memoryless_ns_per_mono_sample\":";array(plain);std::cout<<"},\n\"limitations\":[\"ADAA changes high-frequency response and phase; alias reduction is not free or alias-free\",\"No arbitrary input alias guarantee; clipping generates additional harmonics\",\"Benchmark excludes transport, format conversion and full engine; host timing cannot establish S3 capacity\"]\n}\n";
    return error<5e-7?0:1;
}
