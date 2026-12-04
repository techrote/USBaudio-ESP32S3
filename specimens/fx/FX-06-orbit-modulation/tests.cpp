// SPDX-License-Identifier: MIT
#include "dsp.hpp"
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <memory>
#include <vector>

namespace {
constexpr double pi=3.14159265358979323846;
unsigned checks=0, failures=0;
void check(bool pass,const char* label,double metric=0.0) {
    if(checks++) std::cout<<",\n";
    std::cout<<"    {\"name\":\""<<label<<"\",\"pass\":"<<(pass?"true":"false")<<",\"metric\":"<<metric<<'}';
    if(!pass) ++failures;
}
uint32_t random_word(uint32_t& s) { s^=s<<13; s^=s>>17; s^=s<<5; return s; }
fx06::Params clear_delay(float frames=48.0f) {
    fx06::Params p;
    p.base_ms=frames/48; p.depth_ms=p.rate_hz=p.stereo_phase=0;
    p.feedback=p.cross_feedback=p.damping=0; p.wet=p.input_gain=p.output_gain=1;
    p.voices=1; return p;
}
std::vector<int16_t> execute(fx06::Engine& engine,const std::vector<int16_t>& input) {
    std::vector<int16_t> out(input.size()); engine.process(input.data(),out.data(),input.size()/2); return out;
}
int peak(const std::vector<int16_t>& x) {
    int p=0; for(auto v:x) p=std::max(p,std::abs(static_cast<int>(v))); return p;
}
double sine_amplitude(const std::vector<int16_t>& data,double hz,unsigned start,unsigned count) {
    double re=0,im=0;
    for(unsigned n=start;n<start+count;++n) {
        const double phase=2*pi*hz*n/48000;
        re+=data[2*n]*std::cos(phase); im-=data[2*n]*std::sin(phase);
    }
    return 2*std::sqrt(re*re+im*im)/count;
}
} // namespace

int main() {
    std::cout<<"{\n  \"specimen\":\"FX-06\",\"scope\":\"native numerical execution; physical NOT-RUN\",\n  \"checks\":[\n";
    auto e=std::make_unique<fx06::Engine>();
    std::vector<int16_t> codes(65536*2);
    for(unsigned n=0;n<65536;++n) {codes[2*n]=static_cast<int16_t>(int(n)-32768); codes[2*n+1]=static_cast<int16_t>(32767-int(n));}
    e->set_bypass(true);
    check(execute(*e,codes)==codes,"bit_exact_bypass_all_65536_codes_per_channel");
    auto inplace=codes; e->process(inplace.data(),inplace.data(),inplace.size()/2);
    check(inplace==codes,"inplace_bypass_exact"); e->set_bypass(false);

    double sine_error=0;
    uint32_t phase=0x7ffabc91U;
    for(unsigned n=0;n<100003;++n) {
        sine_error=std::max(sine_error,std::abs(fx06::sine(phase)-std::sin(2*pi*double(phase)/4294967296.0)));
        phase+=0x16c16c17U;
    }
    // Linear interpolation error for sin on 256 intervals <= (2*pi/256)^2/8.
    check(sine_error<0.0000754,"sine_table_matches_independent_libm_bound",sine_error);

    auto p=clear_delay(); e->set_params(p); e->reset();
    std::vector<int16_t> impulse(4096*2); impulse[0]=16384; impulse[1]=-8192;
    auto y=execute(*e,impulse);
    bool timing=true;
    for(unsigned n=0;n<4096;++n) timing &= y[2*n]==(n==48?16384:0) && y[2*n+1]==(n==48?-8192:0);
    check(timing,"zero_depth_integer_delay_timing_and_stereo_sign");

    p=clear_delay(48.5f); e->set_params(p); e->reset(); y=execute(*e,impulse);
    bool half=true;
    for(unsigned n=0;n<4096;++n) half &= std::abs(y[2*n]-((n==48||n==49)?8192:0))<=1 && std::abs(y[2*n+1]-((n==48||n==49)?-4096:0))<=1;
    check(half,"linear_half_frame_impulse");
    p.interpolation=fx06::Interpolation::cubic; e->set_params(p); e->reset(); y=execute(*e,impulse);
    bool cubic=true;
    for(unsigned n=0;n<4096;++n) {
        int expected=(n==47||n==50)?-1024:(n==48||n==49)?9216:0;
        cubic &= std::abs(y[2*n]-expected)<=1 && std::abs(y[2*n+1]+expected/2)<=1;
    }
    check(cubic,"cubic_half_frame_four_analytic_weights");

    p=clear_delay(); p.feedback=-0.5f; e->set_params(p); e->reset(); y=execute(*e,impulse);
    bool feedback=true;
    for(unsigned k=1;k<=10;++k) {
        const int expected=(k%2?1:-1)*(16384>>(k-1));
        feedback &= y[2*48*k]==expected && y[2*48*k+1]==-expected/2;
    }
    check(feedback,"signed_flanger_feedback_geometric_impulse");

    // Independent analytic time-varying delay of a 2 kHz sinusoid. Its ideal
    // interpolant is intentionally different from engine table/buffer code.
    std::vector<int16_t> tone(96000*2);
    for(unsigned n=0;n<96000;++n) tone[2*n]=tone[2*n+1]=static_cast<int16_t>(std::lround(10000*std::sin(2*pi*2000*n/48000)));
    p=clear_delay(480); p.depth_ms=0.2f; p.rate_hz=2.0f;
    e->set_params(p); e->reset(); y=execute(*e,tone);
    double ideal_error=0, squared_error=0;
    const uint32_t increment=static_cast<uint32_t>(std::floor(2.0*4294967296.0/48000+0.5));
    for(unsigned n=1000;n<96000;++n) {
        const uint32_t q=static_cast<uint32_t>(uint64_t(n)*increment);
        const double delay=480+9.6*std::sin(2*pi*double(q)/4294967296.0);
        const double reference=10000*std::sin(2*pi*2000*(n-delay)/48000);
        ideal_error=std::max(ideal_error,std::abs(y[2*n]-reference));
        squared_error+=(y[2*n]-reference)*(y[2*n]-reference);
    }
    // At 2 kHz / 48 kHz, linear interpolation curvature bound is ~85.68 PCM
    // counts; quantized source, LFO table and rounding account for < 3 more.
    check(ideal_error<89,"modulated_output_matches_analytic_delay_bound_pcm_counts",ideal_error);
    check(std::sqrt(squared_error/95000)<50,"modulated_output_rms_error_pcm_counts",std::sqrt(squared_error/95000));
    const double lower=sine_amplitude(y,1998,48000,48000);
    const double upper=sine_amplitude(y,2002,48000,48000);
    const double unrelated=sine_amplitude(y,2007,48000,48000);
    check(lower>4000 && upper>4000,"actual_lfo_creates_expected_two_hz_sidebands",std::min(lower,upper));
    check(unrelated<10,"sideband_spacing_rejects_unrelated_seven_hz_bin",unrelated);

    p.stereo_phase=0.5f; e->set_params(p); e->reset(); y=execute(*e,tone);
    double stereo_difference=0;
    for(unsigned n=1000;n<96000;++n) {double d=y[2*n]-y[2*n+1]; stereo_difference+=d*d;}
    stereo_difference=std::sqrt(stereo_difference/95000);
    check(stereo_difference>3000,"opposed_stereo_lfo_produces_distinct_motion",stereo_difference);

    // Three phases should differ substantially from the single-voice control.
    p.stereo_phase=0.25f; p.voices=1; p.depth_ms=2; p.rate_hz=0.8f;
    e->set_params(p); e->reset(); const auto one_voice=execute(*e,tone);
    p.voices=3; e->set_params(p); e->reset(); y=execute(*e,tone);
    double voice_difference=0;
    for(unsigned n=1000;n<96000;++n) {double d=y[2*n]-one_voice[2*n]; voice_difference+=d*d;}
    voice_difference=std::sqrt(voice_difference/95000);
    check(voice_difference>3000,"three_voice_orbit_is_not_single_static_delay",voice_difference);

    // Independent-channel processing with optional crosstalk disabled.
    for(unsigned n=0;n<96000;++n) tone[2*n+1]=0;
    p.cross_feedback=0; p.feedback=0.6f;
    e->set_params(p); e->reset(); y=execute(*e,tone);
    bool isolated=true; for(unsigned n=0;n<96000;++n) isolated &= y[2*n+1]==0;
    check(isolated,"stereo_isolation_when_cross_feedback_zero");

    std::vector<int16_t> random(120003*2); uint32_t seed=0x715f390bU;
    for(auto& v:random) v=static_cast<int16_t>(int(random_word(seed)&65535U)-32768);
    e->set_preset(1); e->reset(); const auto whole=execute(*e,random);
    e->reset(); std::vector<int16_t> segmented(random.size());
    std::size_t at=0; unsigned index=0; const unsigned sizes[]={1,7,48,64,127,251};
    while(at<random.size()/2) {std::size_t count=std::min<std::size_t>(sizes[index++%6],random.size()/2-at);e->process(random.data()+2*at,segmented.data()+2*at,count);at+=count;}
    check(whole==segmented,"arbitrary_block_segmentation_exact");
    e->reset(); inplace=random;e->process(inplace.data(),inplace.data(),inplace.size()/2);
    check(inplace==whole,"wet_processing_inplace_exact");
    e->reset(); check(execute(*e,random)==whole,"reset_replay_is_deterministic");
    e->reset(); check(peak(execute(*e,std::vector<int16_t>(48000*2)))==0,"stream_reset_clears_history_and_silence");
    e->process(random.data(),segmented.data(),random.size()/2);e->set_bypass(true);e->set_bypass(false);
    check(peak(execute(*e,std::vector<int16_t>(48000*2)))==0,"bypass_reengagement_clears_tail");

    std::vector<int16_t> stress(480*2),stressout(stress.size());
    for(unsigned block=0;block<1500;++block) {
        p=clear_delay();p.base_ms=block%2?0.25f:25;p.depth_ms=12;p.rate_hz=8;
        p.stereo_phase=(block%3)/3.0f;p.feedback=block%2?0.72f:-0.72f;p.cross_feedback=(block%5)/4.0f;
        p.damping=(block%2)*0.95f;p.voices=1+block%3;p.interpolation=block%2?fx06::Interpolation::linear:fx06::Interpolation::cubic;
        e->set_params(p);
        for(auto& v:stress) v=block%3==0?32767:block%3==1?-32768:static_cast<int16_t>(int(random_word(seed)&65535U)-32768);
        e->process(stress.data(),stressout.data(),stress.size()/2);
    }
    check(std::isfinite(e->maximum_state()) && e->maximum_state()<=0.980001f,"extreme_feedback_cubic_minmax_delay_and_control_stress",e->maximum_state());
    p.base_ms=std::numeric_limits<float>::quiet_NaN();p.depth_ms=std::numeric_limits<float>::infinity();
    p.rate_hz=-100;p.stereo_phase=100;p.feedback=100;p.voices=0;
    p.wet=std::numeric_limits<float>::quiet_NaN();p.damping=std::numeric_limits<float>::infinity();
    p.input_gain=-1;p.output_gain=100;
    e->set_params(p);e->reset();const auto clean=e->params();
    check(std::isfinite(clean.base_ms)&&std::isfinite(clean.depth_ms)&&clean.rate_hz==0&&clean.feedback==0.72f&&clean.voices==1&&clean.input_gain==0&&clean.output_gain==1,"invalid_controls_clamped_and_nonfinite_recovered");
    check(peak(execute(*e,std::vector<int16_t>(4096*2)))==0,"silence_after_control_recovery");
    e->set_preset(0);e->reset();int16_t pulse[2]={12000,-16000},pulseout[2];e->process(pulse,pulseout,1);
    p=e->params();p.depth_ms=p.rate_hz=p.stereo_phase=p.feedback=p.cross_feedback=p.wet=p.input_gain=p.output_gain=0;
    e->set_params(p);stress.assign(stress.size(),0);
    for(unsigned block=0;block<400;++block)e->process(stress.data(),stressout.data(),480);
    check(!e->has_subnormal_state(),"four_second_tail_and_zero_target_controls_have_no_subnormal_state");
    for(unsigned preset=0;preset<fx06::Engine::preset_count;++preset) {
        e->set_preset(preset);e->reset();y=execute(*e,random);
        check(y!=random&&peak(y)>0,"preset_has_measurable_transformation",preset);
    }
    check(fx06::Engine::history_bytes==16384,"derived_history_storage_bytes",sizeof(fx06::Engine));
    std::cout<<"\n  ],\n  \"total\":"<<checks<<",\"failed\":"<<failures<<",\"physical\":\"NOT-RUN\"\n}\n";
    return failures?1:0;
}
