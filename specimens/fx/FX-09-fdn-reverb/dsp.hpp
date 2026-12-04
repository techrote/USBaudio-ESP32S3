#pragma once

// FX-09: an original, independent scalar-float eight-line FDN reverb.
// All state belongs to the caller; controls/reset/process must have one owner.
#include <array>
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace fx09 {
struct Params {
    float decay_seconds = 1.8f;
    float damping = 0.38f;       // Feedback one-pole memory, not hertz.
    float diffusion = 0.58f;     // Input all-pass coefficient.
    float early = 0.24f;
    float wet = 0.32f;
    float level = 0.78f;
};

namespace detail {
inline float bounded(float x, float lo, float hi, float fallback) {
    const float value=std::isfinite(x) ? std::max(lo, std::min(hi, x)) : fallback;
    return std::fabs(value)<1.0e-20f ? 0.0f : value;
}
inline float smooth_control(float value,float target) {
    value+=(1.0f/480.0f)*(target-value);
    return std::fabs(value)<1.0e-20f ? 0.0f : value;
}
inline float state(float x) {
    if (!std::isfinite(x) || std::fabs(x) < 1.0e-20f) return 0.0f;
    return std::max(-8.0f, std::min(8.0f, x));
}
inline int16_t pcm(float x) {
    if (!std::isfinite(x)) return 0;
    x = std::max(-1.0f, std::min(32767.0f / 32768.0f, x));
    const float y = x * 32768.0f;
    // Explicit nearest, ties away from zero; conversion is now in int16 range.
    return static_cast<int16_t>(static_cast<int32_t>(y >= 0 ? y + 0.5f : y - 0.5f));
}
inline void hadamard8(std::array<float,8>& h) {
    // Unnormalized Walsh-Hadamard butterfly; caller applies 1/sqrt(8).
    for(unsigned stride=1;stride<8;stride*=2)
        for(unsigned base=0;base<8;base+=2*stride)
            for(unsigned j=0;j<stride;++j) {
                const float a=h[base+j],b=h[base+j+stride];
                h[base+j]=a+b; h[base+j+stride]=a-b;
            }
}
} // namespace detail

class Engine {
public:
    static constexpr unsigned sample_rate = 48000;
    static constexpr unsigned preset_count = 3;
    static constexpr size_t delay_samples = 15540;
    static constexpr std::array<unsigned, 8> lengths{1493,1601,1747,1867,1999,2141,2281,2411};

    Engine() { set_preset(0); reset(); }

    void set_params(Params p) {
        p.decay_seconds = detail::bounded(p.decay_seconds, 0.12f, 8.0f, 1.8f);
        p.damping = detail::bounded(p.damping, 0.0f, 0.98f, 0.38f);
        p.diffusion = detail::bounded(p.diffusion, 0.0f, 0.72f, 0.58f);
        p.early = detail::bounded(p.early, 0.0f, 0.5f, 0.24f);
        p.wet = detail::bounded(p.wet, 0.0f, 1.0f, 0.32f);
        p.level = detail::bounded(p.level, 0.0f, 1.0f, 0.78f);
        target_ = p;
        for (unsigned k=0; k<8; ++k)
            gain_target_[k] = std::pow(10.0f, -3.0f * static_cast<float>(lengths[k]) /
                                                   (sample_rate * p.decay_seconds));
    }
    const Params& params() const { return target_; }
    void set_preset(unsigned i) {
        if (i % preset_count == 0) set_params({0.65f,0.48f,0.54f,0.32f,0.28f,0.78f});
        else if (i % preset_count == 1) set_params({2.8f,0.38f,0.64f,0.18f,0.42f,0.74f});
        else set_params({6.2f,0.12f,0.70f,0.08f,0.60f,0.62f});
    }
    static const char* preset_name(unsigned i) {
        constexpr const char* names[] = {"short-room", "wide-hall", "glass-orbit"};
        return names[i % preset_count];
    }

    // Reset is bounded O(state size), intended for a stopped stream/control boundary.
    // The transport must serialize it against process(). Parameters/bypass persist.
    void reset() {
        delay_.fill(0); early_l_.fill(0); early_r_.fill(0);
        ap_l1_.fill(0); ap_l2_.fill(0); ap_r1_.fill(0); ap_r2_.fill(0);
        position_.fill(0); lowpass_.fill(0);
        ap_positions_.fill(0); early_position_=0;
        gain_=gain_target_; current_=target_;
    }
    void set_bypass(bool enabled) {
        if (enabled != bypass_) reset();
        bypass_=enabled;
    }
    bool bypass() const { return bypass_; }
    bool controls_are_normal() const {
        for(float value:{current_.damping,current_.diffusion,current_.early,current_.wet,current_.level})
            if(std::fpclassify(value)==FP_SUBNORMAL) return false;
        return true;
    }

    void process(const int16_t* input, int16_t* output, size_t frames) {
        if (!output || frames == 0) return;
        if (bypass_) {
            if (input) std::memmove(output,input,frames*2*sizeof(int16_t));
            else std::memset(output,0,frames*2*sizeof(int16_t));
            return;
        }
        for (size_t n=0;n<frames;++n) {
            const float l=input ? input[n*2] * (1.0f/32768.0f) : 0.0f;
            const float r=input ? input[n*2+1] * (1.0f/32768.0f) : 0.0f;
            float yl,yr;
            process_frame(l,r,yl,yr);
            output[n*2]=detail::pcm(yl); output[n*2+1]=detail::pcm(yr);
        }
    }

    // Native reference/analysis entry point; finite normalized input is clamped.
    // Bypass semantics belong to the PCM adapter above.
    void process_frame(float l,float r,float& yl,float& yr) {
        l=detail::bounded(l,-1,1,0); r=detail::bounded(r,-1,1,0);
        constexpr float smooth=1.0f/480.0f; // ~10 ms one-pole time constant.
        current_.damping=detail::smooth_control(current_.damping,target_.damping);
        current_.diffusion=detail::smooth_control(current_.diffusion,target_.diffusion);
        current_.early=detail::smooth_control(current_.early,target_.early);
        current_.wet=detail::smooth_control(current_.wet,target_.wet);
        current_.level=detail::smooth_control(current_.level,target_.level);
        for(unsigned k=0;k<8;++k) gain_[k]+=smooth*(gain_target_[k]-gain_[k]);

        const unsigned e=early_position_;
        early_l_[e]=l; early_r_[e]=r;
        const float el=0.45f*early_l_[(e+2048-211)&2047]
                      +0.25f*early_r_[(e+2048-443)&2047]
                      -0.18f*early_l_[(e+2048-829)&2047]
                      +0.12f*early_r_[(e+2048-1289)&2047];
        const float er=0.45f*early_r_[(e+2048-293)&2047]
                      +0.25f*early_l_[(e+2048-577)&2047]
                      -0.18f*early_r_[(e+2048-997)&2047]
                      +0.12f*early_l_[(e+2048-1553)&2047];
        early_position_=(e+1)&2047;

        const float dl=allpass(allpass(l,ap_l1_,ap_positions_[0],current_.diffusion),
                               ap_l2_,ap_positions_[1],current_.diffusion);
        const float dr=allpass(allpass(r,ap_r1_,ap_positions_[2],current_.diffusion),
                               ap_r2_,ap_positions_[3],current_.diffusion);
        std::array<float,8> d{},h{};
        size_t offset=0;
        for(unsigned k=0;k<8;++k) {
            d[k]=delay_[offset+position_[k]];
            lowpass_[k]=detail::state(lowpass_[k]+(1.0f-current_.damping)*(d[k]-lowpass_[k]));
            h[k]=lowpass_[k]; offset+=lengths[k];
        }
        // Walsh-Hadamard butterfly: 24 adds/subtracts, orthonormal scale.
        detail::hadamard8(h);
        constexpr float norm=0.3535533905932737622f;
        constexpr int in_l[8]={1,1,1,1,-1,-1,-1,-1};
        constexpr int in_r[8]={1,1,-1,-1,1,1,-1,-1};
        constexpr int out_l[8]={1,-1,1,-1,1,-1,1,-1};
        constexpr int out_r[8]={1,-1,-1,1,-1,1,1,-1};
        float ol=0,orr=0; offset=0;
        for(unsigned k=0;k<8;++k) {
            const float injection=0.45f*norm*(in_l[k]*dl+in_r[k]*dr);
            delay_[offset+position_[k]]=detail::state(injection+gain_[k]*norm*h[k]);
            ol+=out_l[k]*d[k]; orr+=out_r[k]*d[k];
            if(++position_[k]==lengths[k]) position_[k]=0;
            offset+=lengths[k];
        }
        const float wet_l=1.3f*norm*ol+current_.early*el;
        const float wet_r=1.3f*norm*orr+current_.early*er;
        yl=current_.level*((1.0f-current_.wet)*l+current_.wet*wet_l);
        yr=current_.level*((1.0f-current_.wet)*r+current_.wet*wet_r);
        // Output PCM adapter saturates; floating analysis retains overload visibility.
    }

    // O(state size), for stopped-stream diagnostics/tests only.
    float state_peak() const {
        float peak=0;
        const auto scan=[&peak](const auto& a) {
            for(float x:a) { if(!std::isfinite(x)) {peak=INFINITY;return;} peak=std::max(peak,std::fabs(x)); }
        };
        scan(delay_);scan(early_l_);scan(early_r_);scan(ap_l1_);scan(ap_l2_);
        scan(ap_r1_);scan(ap_r2_);scan(lowpass_);
        return peak;
    }

private:
    template<size_t N> float allpass(float x,std::array<float,N>& line,unsigned& at,float g) {
        const float y=line[at]-g*x;
        line[at]=detail::state(x+g*y);
        if(++at==N) at=0;
        return y;
    }
    std::array<float,delay_samples> delay_{};
    std::array<float,2048> early_l_{},early_r_{};
    std::array<float,127> ap_l1_{};
    std::array<float,389> ap_l2_{};
    std::array<float,173> ap_r1_{};
    std::array<float,463> ap_r2_{};
    std::array<unsigned,8> position_{};
    std::array<unsigned,4> ap_positions_{};
    std::array<float,8> lowpass_{},gain_{},gain_target_{};
    unsigned early_position_=0;
    Params target_{},current_{};
    bool bypass_=false;
};
} // namespace fx09
