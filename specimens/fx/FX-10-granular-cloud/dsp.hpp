#pragma once

// FX-10: original independent bounded granular audio processor.
// PCM16 history, float interpolation/envelopes, no feedback or callback allocation.
#include <array>
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace fx10 {
enum class Envelope : uint8_t { Hann, Parabolic };
enum class Interpolation : uint8_t { Linear, Nearest };
struct Params {
    float grain_ms=48, density=60, position_ms=90, spray_ms=35;
    float pitch_semitones=0, pitch_spread=5, stereo_spread=0.8f;
    float wet=0.65f, level=0.80f;
    bool reverse=false, freeze=false;
    Envelope envelope=Envelope::Hann;
    Interpolation interpolation=Interpolation::Linear;
};
namespace detail {
inline float bounded(float x,float lo,float hi,float fallback) {
    const float value=std::isfinite(x) ? std::max(lo,std::min(hi,x)) : fallback;
    return std::fabs(value)<1.0e-20f ? 0.0f : value;
}
inline float smooth_control(float value,float target) {
    value+=(1.0f/480.0f)*(target-value);
    return std::fabs(value)<1.0e-20f ? 0.0f : value;
}
inline int16_t pcm(float x) {
    if(!std::isfinite(x)) return 0;
    x=std::max(-1.0f,std::min(32767.0f/32768.0f,x));
    const float y=x*32768.0f;
    return static_cast<int16_t>(static_cast<int32_t>(y>=0 ? y+0.5f : y-0.5f));
}
} // namespace detail

class Engine {
public:
    static constexpr unsigned sample_rate=48000, preset_count=3;
    static constexpr unsigned history_frames=16384, max_grains=12;
    struct Birth { float delay=0, step=0; unsigned length=0; };

    Engine() {
        constexpr double pi=3.1415926535897932384626433832795;
        for(unsigned i=0;i<=1024;++i)
            hann_[i]=static_cast<float>(0.5-0.5*std::cos(2*pi*i/1024));
        set_preset(0);reset();
    }
    void set_params(Params p) {
        p.grain_ms=detail::bounded(p.grain_ms,8,80,48);
        p.density=detail::bounded(p.density,5,100,60);
        p.position_ms=detail::bounded(p.position_ms,5,280,90);
        p.spray_ms=detail::bounded(p.spray_ms,0,120,35);
        p.pitch_semitones=detail::bounded(p.pitch_semitones,-24,12,0);
        p.pitch_spread=detail::bounded(p.pitch_spread,0,12,5);
        p.stereo_spread=detail::bounded(p.stereo_spread,0,1,0.8f);
        p.wet=detail::bounded(p.wet,0,1,0.65f);
        p.level=detail::bounded(p.level,0,1,0.8f);
        if(p.envelope!=Envelope::Hann && p.envelope!=Envelope::Parabolic) p.envelope=Envelope::Hann;
        if(p.interpolation!=Interpolation::Linear && p.interpolation!=Interpolation::Nearest)
            p.interpolation=Interpolation::Linear;
        target_=p;
    }
    const Params& params() const {return target_;}
    void set_preset(unsigned i) {
        if(i%preset_count==0) set_params({48,60,90,35,0,5,0.8f,0.65f,0.80f,false,false});
        else if(i%preset_count==1) set_params({72,75,175,85,-5,9,1,0.82f,0.72f,true,false});
        else set_params({65,65,160,110,0,7,0.95f,0.88f,0.72f,false,true});
    }
    static const char* preset_name(unsigned i) {
        constexpr const char* names[]={"pitch-cloud", "reverse-mist", "capture-freeze"};
        return names[i%preset_count];
    }
    void set_seed(uint32_t seed) { seed_=seed ? seed : 0x6d2b79f5u; rng_=seed_; }
    void reset() {
        history_.fill(0); grains_.fill(Grain{});
        write_=available_=0; rng_=seed_; scheduler_=0;
        wet_=target_.wet;level_=target_.level;density_=target_.density;
        frozen_=false;fade_=0;transition_=false;
        births_=skipped_=peak_active_=0;last_birth_={};
    }
    void set_bypass(bool enabled) {
        if(enabled!=bypass_) reset();
        bypass_=enabled;
    }
    bool bypass() const{return bypass_;}
    bool controls_are_normal() const {
        return std::fpclassify(wet_)!=FP_SUBNORMAL && std::fpclassify(level_)!=FP_SUBNORMAL;
    }
    bool frozen() const{return frozen_;}
    unsigned available_history() const{return available_;}
    uint32_t birth_count() const{return births_;}
    uint32_t skipped_count() const{return skipped_;}
    unsigned peak_active_grains() const{return peak_active_;}
    Birth last_birth() const{return last_birth_;}
    unsigned active_grains() const {
        unsigned n=0;for(const Grain& g:grains_) n+=g.active ? 1u:0u;return n;
    }

    void process(const int16_t* input,int16_t* output,size_t frames) {
        if(!output || frames==0) return;
        if(bypass_) {
            if(input) std::memmove(output,input,frames*2*sizeof(int16_t));
            else std::memset(output,0,frames*2*sizeof(int16_t));
            return;
        }
        constexpr float smoothing=1.0f/480.0f;
        for(size_t n=0;n<frames;++n) {
            // Read before writing output: exact input/output aliasing is supported.
            const int16_t il=input?input[2*n]:0,ir=input?input[2*n+1]:0;
            wet_=detail::smooth_control(wet_,target_.wet);
            level_=detail::smooth_control(level_,target_.level);
            density_+=smoothing*(target_.density-density_);
            const bool desired=target_.freeze && available_==history_frames;
            if(desired!=frozen_) transition_=true;
            if(transition_) {
                fade_=std::max(0.0f,fade_-1.0f/256.0f);
                if(fade_==0) {
                    frozen_=desired;transition_=false;
                    grains_.fill(Grain{});scheduler_=0;
                }
            } else fade_=std::min(1.0f,fade_+1.0f/256.0f);

            if(!frozen_) {
                history_[write_*2]=il;history_[write_*2+1]=ir;
                write_=(write_+1)&(history_frames-1);
                if(available_<history_frames) ++available_;
            }
            scheduler_+=density_/sample_rate;
            if(scheduler_>=1) {
                scheduler_-=1;
                if(!transition_) spawn();
            }
            float sum_l=0,sum_r=0,weight_l=0,weight_r=0;
            unsigned active=0;
            for(Grain& g:grains_) {
                if(!g.active) continue;
                ++active;
                const float phase=static_cast<float>(g.age)/static_cast<float>(g.length-1);
                float env;
                if(g.envelope==Envelope::Parabolic) env=4*phase*(1-phase);
                else {
                    const float hp=phase*1024;
                    const unsigned h=std::min(1023u,static_cast<unsigned>(hp));
                    const float f=hp-h;
                    env=hann_[h]+f*(hann_[h+1]-hann_[h]);
                }
                const unsigned a=g.position;
                const unsigned b=(a+1)&(history_frames-1);
                const float frac=static_cast<float>(g.fraction)*(1.0f/33554432.0f);
                float l,r;
                if(g.interpolation==Interpolation::Nearest) {
                    const unsigned at=frac<0.5f?a:b;
                    l=history_[2*at]*(1.0f/32768.0f);
                    r=history_[2*at+1]*(1.0f/32768.0f);
                } else {
                    l=(history_[2*a]+frac*(static_cast<float>(history_[2*b])-history_[2*a]))*(1.0f/32768.0f);
                    r=(history_[2*a+1]+frac*(static_cast<float>(history_[2*b+1])-history_[2*a+1]))*(1.0f/32768.0f);
                }
                const float wl=env*g.pan_l,wr=env*g.pan_r;
                sum_l+=wl*l;sum_r+=wr*r;weight_l+=wl;weight_r+=wr;
                // A large absolute float ring coordinate loses small playback
                // increments. Q25 retains every allowed float rate exactly,
                // without audio-rate double/64-bit arithmetic or cumulative
                // float rounding. The signed intermediate is bounded to
                // [-2*2^25,3*2^25), safely inside int32_t.
                int32_t next=static_cast<int32_t>(g.fraction)+g.step_q25;
                int advance=0;
                if(next<0) {next+=2*33554432;advance=-2;}
                advance+=next/33554432;
                g.fraction=static_cast<uint32_t>(next)&33554431u;
                g.position=static_cast<unsigned>(static_cast<int>(g.position)+
                                                 int(history_frames)+advance)&(history_frames-1);
                if(++g.age==g.length) g.active=false;
            }
            peak_active_=std::max(peak_active_,active);
            // Each wet channel is a convex combination (or attenuation) of PCM input.
            const float wet_l=fade_*sum_l/std::max(1.0f,weight_l);
            const float wet_r=fade_*sum_r/std::max(1.0f,weight_r);
            output[2*n]=detail::pcm(level_*((1-wet_)*il*(1.0f/32768.0f)+wet_*wet_l));
            output[2*n+1]=detail::pcm(level_*((1-wet_)*ir*(1.0f/32768.0f)+wet_*wet_r));
        }
    }

private:
    struct Grain {
        unsigned position=0;
        uint32_t fraction=0;
        int32_t step_q25=0;
        float pan_l=1,pan_r=1;
        unsigned age=0,length=0;
        Envelope envelope=Envelope::Hann;
        Interpolation interpolation=Interpolation::Linear;
        bool active=false;
    };
    float random_signed() {
        rng_^=rng_<<13;rng_^=rng_>>17;rng_^=rng_<<5;
        return static_cast<float>(rng_>>8)*(2.0f/16777216.0f)-1.0f;
    }
    void spawn() {
        Grain* slot=nullptr;
        for(Grain& g:grains_) if(!g.active) {slot=&g;break;}
        if(!slot) {++skipped_;return;}
        const unsigned length=static_cast<unsigned>(target_.grain_ms*(sample_rate/1000.0f)+0.5f);
        const float semitones=target_.pitch_semitones+target_.pitch_spread*random_signed();
        float step=std::max(0.25f,std::min(2.0f,std::pow(2.0f,semitones/12.0f)));
        if(target_.reverse) step=-step;
        const float span=static_cast<float>(length-1);
        // Keep the COMPLETE grain away from the unwritten head/overwritten tail.
        // A live writer advances one frame; a frozen writer does not advance.
        const float minimum=2+std::max(0.0f,step-(frozen_?0.0f:1.0f))*span;
        float maximum=static_cast<float>(available_)-2-std::max(0.0f,-step)*span;
        if(!frozen_) maximum=std::min(maximum,history_frames-2-std::max(0.0f,1-step)*span);
        const float proposed=(target_.position_ms+target_.spray_ms*random_signed())*(sample_rate/1000.0f);
        const float pan=target_.stereo_spread*random_signed();
        if(maximum<minimum) {++skipped_;return;}
        const float delay=std::max(minimum,std::min(maximum,proposed));
        // Split the float delay BEFORE subtracting from the large write index.
        // This preserves its fractional part at every ring location.
        const unsigned delay_integer=static_cast<unsigned>(delay);
        const float delay_fraction=delay-static_cast<float>(delay_integer);
        slot->position=(write_+history_frames-delay_integer-(delay_fraction>0?1u:0u))&(history_frames-1);
        slot->fraction=delay_fraction>0?static_cast<uint32_t>((1-delay_fraction)*33554432.0f):0;
        slot->step_q25=static_cast<int32_t>(step*33554432.0f);
        slot->length=length;slot->age=0;
        slot->pan_l=std::sqrt(1-pan);slot->pan_r=std::sqrt(1+pan);
        slot->envelope=target_.envelope;slot->interpolation=target_.interpolation;slot->active=true;
        ++births_;last_birth_={delay,step,length};
    }
    std::array<int16_t,history_frames*2> history_{};
    std::array<float,1025> hann_{};
    std::array<Grain,max_grains> grains_{};
    Params target_{};
    unsigned write_=0,available_=0,peak_active_=0;
    uint32_t seed_=0x6d2b79f5u,rng_=0x6d2b79f5u,births_=0,skipped_=0;
    float scheduler_=0,wet_=0,level_=0,density_=0,fade_=0;
    bool frozen_=false,bypass_=false,transition_=false;
    Birth last_birth_{};
};
} // namespace fx10
