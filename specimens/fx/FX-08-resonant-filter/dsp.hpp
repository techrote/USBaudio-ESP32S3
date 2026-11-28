// SPDX-License-Identifier: MIT
// Original TPT SVF implementation for USB-FX-POPULATION-001.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace fx08 {
inline float bounded(float x,float low,float high,float fallback) noexcept {
    if(!std::isfinite(x))return fallback;
    if(std::abs(x)<1e-20f)x=0;
    return std::max(low,std::min(high,x));
}
inline float zero_tiny(float x) noexcept {return std::abs(x)<1e-20f?0.0f:x;}
struct Coefficients {
    float g=0,k=1,a1=1,a2=0,a3=0;
    static Coefficients make(float cutoff,float q) noexcept {
        Coefficients c;
        cutoff=bounded(cutoff,40,18000,1000);
        q=bounded(q,.5f,8,.70710678f);
        c.g=std::tan(3.14159265358979323846f*cutoff/48000.0f);
        c.k=1.0f/q;
        c.a1=1.0f/(1.0f+c.g*(c.g+c.k));
        c.a2=c.g*c.a1;
        c.a3=c.g*c.a2;
        return c;
    }
};
struct Outputs { float low=0,band=0,high=0; };
class SVF {
public:
    void reset() noexcept { s1_=s2_=0; guards_=0; }
    Outputs process(float input,const Coefficients& c) noexcept {
        if (!std::isfinite(input) || !std::isfinite(s1_) || !std::isfinite(s2_)) {
            s1_=s2_=0; ++guards_; return {};
        }
        const float v3=input-s2_;
        const float band=c.a1*s1_+c.a2*v3;
        const float low=s2_+c.a2*s1_+c.a3*v3;
        const float high=input-c.k*band-low;
        s1_=2*band-s1_; s2_=2*low-s2_;
        // Deliberate state ceiling for extreme dynamic sweeps at large signals.
        // It is inactive in linear-response qualification; count every event.
        if (std::abs(s1_)>16 || std::abs(s2_)>16) {
            s1_=std::max(-16.0f,std::min(16.0f,s1_));
            s2_=std::max(-16.0f,std::min(16.0f,s2_));
            ++guards_;
        }
        if (std::abs(s1_)<1e-20f) s1_=0;
        if (std::abs(s2_)<1e-20f) s2_=0;
        return {low,band,high};
    }
    bool finite_state() const noexcept { return std::isfinite(s1_)&&std::isfinite(s2_); }
    bool has_subnormal_state() const noexcept {return std::fpclassify(s1_)==FP_SUBNORMAL||std::fpclassify(s2_)==FP_SUBNORMAL;}
    float peak_state() const noexcept { return std::max(std::abs(s1_),std::abs(s2_)); }
    uint64_t guard_count() const noexcept { return guards_; }
private:
    float s1_=0,s2_=0;
    uint64_t guards_=0;
};
struct Params {
    float cutoff_hz=1400;        // 80 .. 12000 before modulation
    float q=2.2f;               // 0.5 .. 8
    float morph=.65f;           // 0 LP, 1 unity-at-centre BP, 2 HP
    float lfo_hz=.28f;          // 0 .. 8
    float lfo_octaves=1.4f;     // 0 .. 4, bipolar octave displacement
    float stereo_phase=.25f;   // 0 .. 0.5 cycles
    float envelope_octaves=1.2f;// -3 .. 3, signal-dependent cutoff
    float drive=1.0f;           // 0.25 .. 4
    float mix=.85f;             // 0 .. 1
    float output=.55f;          // 0 .. 1
};

template<unsigned ControlStride=16>
class EngineT {
    static_assert(ControlStride>=1 && ControlStride<=64,"bounded control stride");
public:
    static constexpr unsigned sample_rate=48000,preset_count=3,control_stride=ControlStride;
    static constexpr const char* preset_name(unsigned i) noexcept {
        return i==1?"Vowel orbit":i==2?"Resonant scissors":"Velvet wah";
    }
    EngineT() noexcept { set_preset(0); reset(); }
    void set_preset(unsigned index) noexcept {
        Params p;
        if(index==1) {p.cutoff_hz=900;p.q=5.5f;p.morph=1;p.lfo_hz=.16f;p.lfo_octaves=2.3f;p.stereo_phase=.5f;p.envelope_octaves=.6f;p.drive=1.5f;p.mix=.95f;p.output=.7f;}
        if(index==2) {p.cutoff_hz=2400;p.q=4.0f;p.morph=1.55f;p.lfo_hz=1.2f;p.lfo_octaves=1.8f;p.stereo_phase=.25f;p.envelope_octaves=-1.5f;p.drive=1.3f;p.mix=.9f;p.output=.38f;}
        set_params(p);
    }
    void set_params(const Params& p,bool immediate=false) noexcept {
        target_.cutoff_hz=bounded(p.cutoff_hz,80,12000,1400);
        target_.q=bounded(p.q,.5f,8,2.2f);
        target_.morph=bounded(p.morph,0,2,.65f);
        target_.lfo_hz=bounded(p.lfo_hz,0,8,.28f);
        target_.lfo_octaves=bounded(p.lfo_octaves,0,4,1.4f);
        target_.stereo_phase=bounded(p.stereo_phase,0,.5f,.25f);
        target_.envelope_octaves=bounded(p.envelope_octaves,-3,3,1.2f);
        target_.drive=bounded(p.drive,.25f,4,1);
        target_.mix=bounded(p.mix,0,1,.85f);
        target_.output=bounded(p.output,0,1,.55f);
        if(immediate) {current_=target_;configure();}
    }
    Params parameters() const noexcept {return target_;}
    void set_bypass(bool bypass) noexcept {if(bypass_!=bypass){bypass_=bypass;reset();}}
    bool bypass() const noexcept {return bypass_;}
    void reset() noexcept {
        for(auto& f:filter_) f.reset();
        envelope_=0;phase_=0;control_counter_=0;updates_=0;current_=target_;configure();
    }
    bool finite_state() const noexcept {return filter_[0].finite_state()&&filter_[1].finite_state()&&std::isfinite(envelope_);}
    // Stopped-stream numerical diagnostic, not an audio deadline operation.
    bool has_subnormal_state() const noexcept {
        if(filter_[0].has_subnormal_state()||filter_[1].has_subnormal_state())return true;
        const float values[]={envelope_,current_.cutoff_hz,current_.q,current_.morph,current_.lfo_hz,current_.lfo_octaves,current_.stereo_phase,current_.envelope_octaves,current_.drive,current_.mix,current_.output};
        for(float x:values)if(std::fpclassify(x)==FP_SUBNORMAL)return true;
        return false;
    }
    uint64_t guard_count() const noexcept {return filter_[0].guard_count()+filter_[1].guard_count();}
    uint64_t control_updates() const noexcept {return updates_;}
    float cutoff(unsigned channel) const noexcept {return cutoff_[channel&1u];}
    float envelope() const noexcept {return envelope_;}
    // In-place stereo buffers supported; partially overlapping buffers excluded.
    // Serialize controls/reset with process; no asynchronous state mutation.
    void process(const int16_t* input,int16_t* output,std::size_t frames) noexcept {
        if(bypass_){if(input!=output)std::memmove(output,input,frames*2*sizeof(int16_t));return;}
        for(std::size_t i=0;i<frames;++i) {
            const float in[2]={input[2*i]*(1.0f/32768),input[2*i+1]*(1.0f/32768)};
            const float level=std::max(std::abs(in[0]),std::abs(in[1]));
            envelope_=zero_tiny(envelope_+(level>envelope_?.004158f:.00020831f)*(level-envelope_));
            if(control_counter_==0){control_step();++updates_;}
            control_counter_=(control_counter_+1)%ControlStride;
            for(unsigned c=0;c<2;++c){
                const Outputs f=filter_[c].process(in[c]*current_.drive,coeff_[c]);
                const float band=coeff_[c].k*f.band;
                const float wet=current_.morph<=1 ? f.low+current_.morph*(band-f.low) : band+(current_.morph-1)*(f.high-band);
                const float mixed=current_.output*(in[c]+current_.mix*(wet-in[c]));
                output[2*i+c]=quantize(soft_ceiling(mixed));
            }
        }
    }
    static float soft_ceiling(float x) noexcept {
        if(!std::isfinite(x))return 0;
        const float a=std::abs(x);
        if(a<=.75f)return x;
        const float d=a-.75f;
        return std::copysign(.75f+.20f*(d/(.20f+d)),x);
    }
    static int16_t quantize(float x) noexcept {
        if(!std::isfinite(x))return 0;
        const float y=std::max(-1.0f,std::min(32767.0f/32768,x))*32768;
        const int32_t v=static_cast<int32_t>(y>=0?y+.5f:y-.5f);
        return static_cast<int16_t>(std::max<int32_t>(-32768,std::min<int32_t>(32767,v)));
    }
private:
    Params target_{},current_{};
    SVF filter_[2]{};
    Coefficients coeff_[2]{};
    float cutoff_[2]{},envelope_=0;
    uint32_t phase_=0;
    unsigned control_counter_=0;
    uint64_t updates_=0;
    bool bypass_=false;
    void configure() noexcept {
        constexpr float tau=6.2831853071795864769f;
        const double base=static_cast<double>(phase_)*(1.0/4294967296.0);
        for(unsigned c=0;c<2;++c){
            const float lfo=std::sin(tau*static_cast<float>(base+c*current_.stereo_phase));
            const float octave=current_.lfo_octaves*lfo+current_.envelope_octaves*envelope_;
            cutoff_[c]=std::max(40.0f,std::min(18000.0f,current_.cutoff_hz*std::exp2(octave)));
            coeff_[c]=Coefficients::make(cutoff_[c],current_.q);
        }
    }
    void control_step() noexcept {
        // 12 ms one-pole smoothing, same time constant in both study variants.
        const float a=1-std::exp(-static_cast<float>(ControlStride)/(sample_rate*.012f));
        current_.cutoff_hz=zero_tiny(current_.cutoff_hz+a*(target_.cutoff_hz-current_.cutoff_hz));
        current_.q=zero_tiny(current_.q+a*(target_.q-current_.q));
        current_.morph=zero_tiny(current_.morph+a*(target_.morph-current_.morph));
        current_.lfo_hz=zero_tiny(current_.lfo_hz+a*(target_.lfo_hz-current_.lfo_hz));
        current_.lfo_octaves=zero_tiny(current_.lfo_octaves+a*(target_.lfo_octaves-current_.lfo_octaves));
        current_.stereo_phase=zero_tiny(current_.stereo_phase+a*(target_.stereo_phase-current_.stereo_phase));
        current_.envelope_octaves=zero_tiny(current_.envelope_octaves+a*(target_.envelope_octaves-current_.envelope_octaves));
        current_.drive=zero_tiny(current_.drive+a*(target_.drive-current_.drive));
        current_.mix=zero_tiny(current_.mix+a*(target_.mix-current_.mix));
        current_.output=zero_tiny(current_.output+a*(target_.output-current_.output));
        configure();
        const double increment=static_cast<double>(current_.lfo_hz)*(4294967296.0*ControlStride/sample_rate);
        phase_+=static_cast<uint32_t>(increment+.5); // defined uint32 phase wrap
    }
};
using Engine=EngineT<16>;
} // namespace fx08
