// SPDX-License-Identifier: MIT
// Original implementation for USB-FX-POPULATION-001; see README.md for equations.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace fx07 {

inline float bounded(float x, float lo, float hi, float fallback) noexcept {
    if(!std::isfinite(x))return fallback;
    if(std::abs(x)<1e-20f)x=0;
    return std::max(lo,std::min(hi,x));
}
inline float zero_tiny(float x) noexcept { return std::abs(x)<1e-20f ? 0.0f : x; }

// C1-continuous cubic clipper. This exact same curve is used by both paths.
struct Curve {
    static float shape(float x) noexcept {
        if (!std::isfinite(x)) return 0.0f;
        if (x >= 1.0f) return 1.0f;
        if (x <= -1.0f) return -1.0f;
        return x * (1.5f - 0.5f * x * x);
    }
    static float integral(float x) noexcept {
        const float a = std::abs(x);
        if (a >= 1.0f) return a - 0.375f;
        const float z = x * x;
        return z * (0.75f - 0.125f * z);
    }
    static float average(float x, float previous) noexcept {
        if (!std::isfinite(x) || !std::isfinite(previous)) return 0.0f;
        // Algebraically factored divided difference avoids cancellation AND
        // division for pairs inside the polynomial region, including x==p.
        if (std::abs(x) <= 1.0f && std::abs(previous) <= 1.0f)
            return (x + previous) * (0.75f - 0.125f * (x*x + previous*previous));
        if (x >= 1.0f && previous >= 1.0f) return 1.0f;
        if (x <= -1.0f && previous <= -1.0f) return -1.0f;
        // Integrate at most three pieces instead of subtracting nearly equal
        // antiderivatives across a knot. Every interval contributes its width
        // times its exact polynomial/constant average; no epsilon workaround.
        float lo=std::min(x,previous),hi=std::max(x,previous);
        const float width=hi-lo;
        float area=0;
        if(lo<-1){const float edge=std::min(hi,-1.0f);area-=edge-lo;lo=edge;}
        if(hi>1){const float edge=std::max(lo,1.0f);area+=hi-edge;hi=edge;}
        if(hi>lo)area+=(hi-lo)*(hi+lo)*(.75f-.125f*(hi*hi+lo*lo));
        return std::max(-1.0f,std::min(1.0f,area/width));
    }
};

struct Params {
    float drive = 2.0f;           // 0.25 .. 12 linear input gain
    float bias = 0.0f;            // -0.45 .. +0.45, asymmetric harmonics
    float emphasis = 0.25f;       // 0 .. 2, high-frequency pre-emphasis
    float tone_hz = 7000.0f;      // 500 .. 18000 output lowpass
    float mix = 0.70f;            // 0 .. 1 wet fraction
    float output = 0.65f;         // 0 .. 1 output gain
    bool adaa = true;
};

class Engine {
public:
    static constexpr unsigned sample_rate = 48000;
    static constexpr unsigned preset_count = 3;
    static constexpr const char* preset_name(unsigned index) noexcept {
        return index == 1 ? "Split reed" : index == 2 ? "Broken diode" : "Warm oxide";
    }
    Engine() noexcept { set_preset(0); reset(); }
    void set_preset(unsigned index) noexcept {
        Params p;
        if (index == 1) { p.drive=4.5f; p.bias=0.25f; p.emphasis=0.7f; p.tone_hz=8000; p.mix=.90f; p.output=.52f; }
        if (index == 2) { p.drive=10.0f; p.bias=-0.28f; p.emphasis=1.0f; p.tone_hz=11000; p.mix=1; p.output=.40f; }
        set_params(p);
    }
    void set_params(const Params& p, bool immediate=false) noexcept {
        target_.drive=bounded(p.drive,.25f,12,2);
        target_.bias=bounded(p.bias,-.45f,.45f,0);
        target_.emphasis=bounded(p.emphasis,0,2,.25f);
        target_.tone_hz=bounded(p.tone_hz,500,18000,7000);
        target_.mix=bounded(p.mix,0,1,.7f);
        target_.output=bounded(p.output,0,1,.65f);
        target_.adaa=p.adaa;
        // Control-rate transcendental: never evaluated in the sample loop.
        tone_target_=1.0f-std::exp(-6.283185307179586f*target_.tone_hz/sample_rate);
        if (immediate) snap_controls();
    }
    Params parameters() const noexcept { return target_; }
    void set_bypass(bool bypass) noexcept {
        if (bypass_ != bypass) { bypass_=bypass; reset(); }
    }
    bool bypass() const noexcept { return bypass_; }
    void reset() noexcept {
        snap_controls();
        for (auto& s: channel_) { s=Channel{}; s.previous_nonlinear=current_.bias; }
    }
    bool finite_state() const noexcept {
        for (const auto& s: channel_)
            if (!std::isfinite(s.low_input) || !std::isfinite(s.previous_nonlinear) ||
                !std::isfinite(s.dc_input) || !std::isfinite(s.dc_output) || !std::isfinite(s.tone)) return false;
        return true;
    }
    // Stopped-stream diagnostic; never needed by the real-time adapter.
    bool has_subnormal_state() const noexcept {
        const float controls[]={current_.drive,current_.bias,current_.emphasis,current_.mix,current_.output,tone_current_,adaa_mix_};
        for(float x:controls)if(std::fpclassify(x)==FP_SUBNORMAL)return true;
        for(const auto& s:channel_){
            const float values[]={s.low_input,s.previous_nonlinear,s.dc_input,s.dc_output,s.tone,s.previous_dry};
            for(float x:values)if(std::fpclassify(x)==FP_SUBNORMAL)return true;
        }
        return false;
    }
    // Exact in-place operation is supported. Partial overlapping buffers are not.
    // Control setters/reset must be serialized with processing by the caller.
    void process(const int16_t* input, int16_t* output, std::size_t frames) noexcept {
        if (bypass_) {
            if (input != output) std::memmove(output,input,frames*2*sizeof(int16_t));
            return;
        }
        for (std::size_t i=0;i<frames;++i) {
            smooth_controls();
            const float bias_level=Curve::shape(current_.bias);
            for (unsigned c=0;c<2;++c) {
                Channel& s=channel_[c];
                const float dry=static_cast<float>(input[2*i+c])*(1.0f/32768.0f);
                s.low_input=zero_tiny(s.low_input+0.230334587f*(dry-s.low_input)); // fixed 2 kHz one-pole
                const float driven=current_.drive*(dry+current_.emphasis*(dry-s.low_input))+current_.bias;
                const float plain=Curve::shape(driven);
                const float integrated=adaa_mix_>0 ? Curve::average(driven,s.previous_nonlinear) : plain;
                s.previous_nonlinear=driven;
                const float shaped=plain+adaa_mix_*(integrated-plain)-bias_level;
                const float dc=shaped-s.dc_input+0.997385442f*s.dc_output; // ~20 Hz DC rejection
                s.dc_input=shaped;
                s.dc_output=std::isfinite(dc) ? zero_tiny(std::max(-4.0f,std::min(4.0f,dc))) : 0;
                s.tone=zero_tiny(s.tone+tone_current_*(s.dc_output-s.tone));
                // Match the ADAA path's half-sample average in the parallel dry
                // path. Hard bypass remains bit-exact and has no DSP latency.
                const float aligned_dry=dry+adaa_mix_*0.5f*(s.previous_dry-dry);
                s.previous_dry=dry;
                const float mixed=current_.output*(aligned_dry+current_.mix*(s.tone-aligned_dry));
                output[2*i+c]=quantize(mixed);
            }
        }
    }
    static int16_t quantize(float x) noexcept {
        if (!std::isfinite(x)) return 0;
        x=std::max(-1.0f,std::min(32767.0f/32768.0f,x));
        // Explicit nearest rounding, halfway away from zero, then saturation.
        const float scaled=x*32768.0f;
        const int32_t v=static_cast<int32_t>(scaled>=0 ? scaled+.5f : scaled-.5f);
        return static_cast<int16_t>(std::max<int32_t>(-32768,std::min<int32_t>(32767,v)));
    }
private:
    struct Channel { float low_input=0,previous_nonlinear=0,dc_input=0,dc_output=0,tone=0,previous_dry=0; };
    Params target_{}, current_{};
    Channel channel_[2]{};
    float tone_target_=0, tone_current_=0, adaa_mix_=1;
    bool bypass_=false;
    void snap_controls() noexcept { current_=target_; tone_current_=tone_target_; adaa_mix_=target_.adaa?1.0f:0.0f; }
    void smooth_controls() noexcept {
        constexpr float a=0.00208116470f; // 10 ms time constant at 48 kHz
        current_.drive=zero_tiny(current_.drive+a*(target_.drive-current_.drive));
        current_.bias=zero_tiny(current_.bias+a*(target_.bias-current_.bias));
        current_.emphasis=zero_tiny(current_.emphasis+a*(target_.emphasis-current_.emphasis));
        current_.mix=zero_tiny(current_.mix+a*(target_.mix-current_.mix));
        current_.output=zero_tiny(current_.output+a*(target_.output-current_.output));
        tone_current_ += a*(tone_target_-tone_current_);
        const float target=target_.adaa?1.0f:0.0f;
        adaa_mix_ += a*(target-adaa_mix_);
        if (std::abs(adaa_mix_-target)<1e-6f) adaa_mix_=target;
    }
};
} // namespace fx07
