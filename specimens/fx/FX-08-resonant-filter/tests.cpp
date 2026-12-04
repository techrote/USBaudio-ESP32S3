// SPDX-License-Identifier: MIT
#include "dsp.hpp"
#include <array>
#include <complex>
#include <iostream>
#include <limits>
#include <vector>

namespace {
int checks=0,failures=0;
void check(bool ok,const char* name){++checks;if(!ok)++failures;std::cout<<(ok?"PASS ":"FAIL ")<<name<<'\n';}
uint32_t seed=0xf08c013au;
uint32_t rng(){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed;}
std::vector<int16_t> noise(std::size_t n){std::vector<int16_t>x(2*n);for(auto& s:x)s=static_cast<int16_t>(static_cast<int>(rng()&65535u)-32768);return x;}
struct DirectReference {
    long double b0,b1,b2,a1,a2,x1=0,x2=0,y1=0,y2=0;
    DirectReference(double cutoff,double q,unsigned mode){
        long double g=std::tan(3.1415926535897932384626433832795L*cutoff/48000),k=1/q,d=1+g*k+g*g;
        if(mode==0){b0=g*g/d;b1=2*b0;b2=b0;}
        else if(mode==1){b0=g/d;b1=0;b2=-b0;}
        else{b0=1/d;b1=-2*b0;b2=b0;}
        a1=2*(g*g-1)/d;a2=(1-g*k+g*g)/d;
    }
    double process(double x){long double y=b0*x+b1*x1+b2*x2-a1*y1-a2*y2;x2=x1;x1=x;y2=y1;y1=y;return static_cast<double>(y);}
};
double expected_gain(double f,double fc,double q,unsigned mode){
    double r=std::tan(3.14159265358979323846*f/48000)/std::tan(3.14159265358979323846*fc/48000);
    double numerator=mode==0?1:mode==1?r:r*r;
    return numerator/std::sqrt((1-r*r)*(1-r*r)+(r/q)*(r/q));
}
}
int main(){
    using namespace fx08;
    double max_error=0;uint64_t guards=0;
    for(float cutoff:{80.f,300.f,2000.f,9000.f,18000.f})for(float q:{.5f,.70710678f,2.f,8.f}){
        SVF filter;auto c=Coefficients::make(cutoff,q);
        std::array<DirectReference,3> ref={DirectReference(cutoff,q,0),DirectReference(cutoff,q,1),DirectReference(cutoff,q,2)};
        for(unsigned i=0;i<48000;++i){float input=i==0?.1f:i<16000?0:static_cast<int>(rng()%20001u)*1e-6f-.01f;auto y=filter.process(input,c);double actual[3]={y.low,y.band,y.high};for(unsigned mode=0;mode<3;++mode)max_error=std::max(max_error,std::abs(actual[mode]-ref[mode].process(input)));}
        guards+=filter.guard_count();
    }
    check(max_error<2e-6,"LP/BP/HP vs independent long-double direct-form oracle, 20 cutoff/Q pairs");
    check(guards==0,"linear qualification did not hit state protection ceiling");
    double max_relative=0;
    for(float fc:{300.f,2000.f,9000.f})for(float q:{.70710678f,4.f})for(float frequency:{100.f,1000.f,7000.f,16000.f}){
        SVF filter;auto c=Coefficients::make(fc,q);double energies[3]={};
        for(unsigned i=0;i<48000;++i){float x=.005f*std::sin(6.283185307179586*frequency*i/48000);auto y=filter.process(x,c);if(i>=24000){energies[0]+=y.low*y.low;energies[1]+=y.band*y.band;energies[2]+=y.high*y.high;}}
        for(unsigned mode=0;mode<3;++mode){double measured=std::sqrt(energies[mode]/24000)*std::sqrt(2)/.005;double predicted=expected_gain(frequency,fc,q,mode);max_relative=std::max(max_relative,std::abs(measured-predicted)/std::max(predicted,1e-5));}
    }
    check(max_relative<.0002,"72 steady-state response points vs bilinear analytic magnitude");
    SVF resonance;auto coefficient=Coefficients::make(2000,4);double band_e=0,low_e=0;
    for(unsigned i=0;i<48000;++i){auto y=resonance.process(.01f*std::sin(6.283185307179586*2000*i/48000),coefficient);if(i>=24000){band_e+=y.band*y.band;low_e+=y.low*y.low;}}
    check(std::abs(std::sqrt(low_e/24000)*std::sqrt(2)/.01-4)<.002,"resonance peak equals Q at cutoff");
    check(std::abs(std::sqrt(band_e/24000)*std::sqrt(2)/.01*coefficient.k-1)<.001,"band output normalization gives unity at cutoff");
    std::cout<<"METRIC direct_form_max_error "<<max_error<<" analytic_response_max_relative_error "<<max_relative<<'\n';
    Engine e;auto input=noise(20000);std::vector<int16_t> output(input.size()),repeat(input.size()),split(input.size());
    e.set_bypass(true);e.process(input.data(),output.data(),input.size()/2);check(input==output,"bit-exact stereo PCM16 bypass");
    e.set_bypass(false);e.reset();e.process(input.data(),output.data(),input.size()/2);check(input!=output,"default effect transforms audio");
    e.reset();e.process(input.data(),repeat.data(),input.size()/2);check(repeat==output,"reset deterministic incl modulation phase");
    e.reset();auto inplace=input;e.process(inplace.data(),inplace.data(),inplace.size()/2);check(inplace==output,"in-place stereo processing exact");
    e.reset();std::size_t at=0;for(std::size_t count:{1u,17u,48u,64u,511u,1000u,18359u}){e.process(input.data()+at*2,split.data()+at*2,count);at+=count;}
    check(at==20000&&split==output,"control scheduler independent of callback segmentation");
    check(e.control_updates()==1250,"control-rate work executed once per 16 stereo frames");
    bool silence=true,isolation=true,finite=true;
    std::vector<int16_t> zeros(48000*2),wet(zeros.size());
    for(unsigned p=0;p<3;++p){
        e.set_preset(p);e.reset();e.process(zeros.data(),wet.data(),48000);silence=silence&&std::all_of(wet.begin(),wet.end(),[](int16_t x){return x==0;});
        auto left=noise(48000);for(std::size_t i=1;i<left.size();i+=2)left[i]=0;e.reset();e.process(left.data(),wet.data(),48000);for(std::size_t i=1;i<wet.size();i+=2)isolation=isolation&&wet[i]==0;
        finite=finite&&e.finite_state();
    }
    check(silence,"all presets silent from reset");check(isolation,"no stereo audio leakage across resonators");check(finite,"all presets remain finite");
    Params p;p.cutoff_hz=1000;p.lfo_hz=1;p.lfo_octaves=1;p.stereo_phase=.25f;p.envelope_octaves=0;
    e.set_params(p,true);e.reset();float lo[2]={1e9f,1e9f},hi[2]={0,0};
    std::array<int16_t,32> block{},blockout{};
    for(unsigned i=0;i<3000;++i){e.process(block.data(),blockout.data(),16);for(unsigned c=0;c<2;++c){lo[c]=std::min(lo[c],e.cutoff(c));hi[c]=std::max(hi[c],e.cutoff(c));}}
    check(std::abs(lo[0]-500)<.1&&std::abs(hi[0]-2000)<.1&&std::abs(lo[1]-500)<.1&&std::abs(hi[1]-2000)<.1,"1 Hz LFO sweeps each channel exactly one octave in one second");
    e.reset();e.process(block.data(),blockout.data(),16);check(std::abs(e.cutoff(0)-1000)<.1&&std::abs(e.cutoff(1)-2000)<.1,"stereo quarter-cycle offset is measurable");
    p.lfo_octaves=0;p.envelope_octaves=2;e.set_params(p,true);e.reset();block.fill(16384);for(unsigned i=0;i<1500;++i)e.process(block.data(),blockout.data(),16);
    check(std::abs(e.envelope()-.5)<1e-4&&std::abs(e.cutoff(0)-2000)<2,"envelope follows constant half-scale and moves cutoff one octave");
    Params invalid;invalid.cutoff_hz=std::numeric_limits<float>::quiet_NaN();invalid.q=std::numeric_limits<float>::infinity();invalid.morph=-1;invalid.lfo_octaves=1e30f;invalid.envelope_octaves=-10;
    e.set_params(invalid,true);auto safe=e.parameters();check(safe.cutoff_hz==1400&&safe.q==2.2f&&safe.morph==0&&safe.lfo_octaves==4&&safe.envelope_octaves==-3,"invalid controls sanitized with documented ranges");
    Params tiny;tiny.morph=tiny.lfo_hz=tiny.lfo_octaves=tiny.stereo_phase=tiny.envelope_octaves=tiny.mix=tiny.output=std::numeric_limits<float>::denorm_min();e.set_params(tiny,true);const auto canonical=e.parameters();
    check(canonical.morph==0&&canonical.lfo_hz==0&&canonical.lfo_octaves==0&&canonical.stereo_phase==0&&canonical.envelope_octaves==0&&canonical.mix==0&&canonical.output==0,"literal subnormal controls canonicalized to zero");
    bool stress=true;std::array<int16_t,128> full{},fullout{};for(unsigned i=0;i<128;++i)full[i]=(i%3)?32767:-32768;
    for(unsigned i=0;i<12000;++i){if(i%7==0){Params extreme;extreme.cutoff_hz=(i&1)?80:12000;extreme.q=(i&2)?8:.5f;extreme.morph=static_cast<float>(i%3);extreme.lfo_hz=8;extreme.lfo_octaves=4;extreme.envelope_octaves=(i&4)?3:-3;extreme.drive=4;extreme.mix=1;extreme.output=1;e.set_params(extreme);}e.process(full.data(),fullout.data(),64);stress=stress&&e.finite_state();for(auto x:fullout)stress=stress&&std::abs(static_cast<int>(x))<=31130;}
    check(stress,"768000 full-scale frames, extreme swept Q/cutoff, bounded output");
    std::cout<<"METRIC extreme_state_guard_events "<<e.guard_count()<<'\n';
    e.set_bypass(true);e.process(input.data(),output.data(),input.size()/2);e.set_bypass(false);e.process(zeros.data(),wet.data(),48000);check(std::all_of(wet.begin(),wet.end(),[](int16_t x){return x==0;}),"bypass transitions cannot resurrect stale resonator state");
    e.set_preset(1);e.reset();std::array<int16_t,2> impulse={10000,-10000},impout{};e.process(impulse.data(),impout.data(),1);e.process(zeros.data(),wet.data(),48000);check(std::all_of(wet.end()-2000,wet.end(),[](int16_t x){return x==0;}),"resonator impulse tails decay to PCM silence");
    SVF nonfinite;nonfinite.process(std::numeric_limits<float>::infinity(),Coefficients::make(1000,1));check(nonfinite.finite_state()&&nonfinite.guard_count()==1,"nonfinite core input produces explicit counted recovery");
    EngineT<1> every_sample;EngineT<16> every_16;Params fixed;fixed.lfo_octaves=0;fixed.envelope_octaves=0;every_sample.set_params(fixed,true);every_16.set_params(fixed,true);every_sample.reset();every_16.reset();every_sample.process(input.data(),output.data(),20000);every_16.process(input.data(),repeat.data(),20000);
    check(output==repeat,"1-frame and 16-frame control variants bit-identical for static parameters");
    e.set_preset(1);e.reset();e.process(impulse.data(),impout.data(),1);
    Params fading;fading.morph=fading.lfo_hz=fading.lfo_octaves=fading.stereo_phase=fading.envelope_octaves=fading.mix=fading.output=0;e.set_params(fading);
    for(unsigned i=0;i<12;++i)e.process(zeros.data(),wet.data(),48000);
    check(!e.has_subnormal_state(),"twelve-second envelope/resonator/control tail contains no subnormal state");
    check(Engine::quantize(-1)==-32768&&Engine::quantize(1)==32767&&Engine::quantize(.5f/32768)==1&&Engine::quantize(-.5f/32768)==-1,"PCM conversion explicit saturate and ties away from zero");
    std::cout<<"SUMMARY "<<checks<<' '<<failures<<" state_bytes "<<sizeof(Engine)<<'\n';
    return failures?1:0;
}
