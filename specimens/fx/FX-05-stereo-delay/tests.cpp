// SPDX-License-Identifier: MIT
#include "dsp.hpp"
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <memory>
#include <string>
#include <vector>

namespace {
unsigned checks = 0, failures = 0;
void check(bool pass, const char* label, double metric = 0.0) {
    if (checks++) std::cout << ",\n";
    std::cout << "    {\"name\":\"" << label << "\",\"pass\":" << (pass ? "true" : "false")
              << ",\"metric\":" << metric << '}';
    if (!pass) ++failures;
}
uint32_t random_word(uint32_t& state) {
    state ^= state << 13; state ^= state >> 17; state ^= state << 5; return state;
}
fx05::Params transparent_delay(float frames = 48.0f) {
    fx05::Params p;
    p.left_ms = p.right_ms = frames / 48.0f;
    p.feedback = p.cross_feedback = p.damping = 0.0f;
    p.wet = p.input_gain = p.output_gain = 1.0f;
    return p;
}
std::vector<int16_t> execute(fx05::Engine& engine, const std::vector<int16_t>& input) {
    std::vector<int16_t> output(input.size());
    engine.process(input.data(), output.data(), input.size()/2);
    return output;
}
int peak(const std::vector<int16_t>& x) {
    int result = 0;
    for (auto v : x) result = std::max(result, std::abs(static_cast<int>(v)));
    return result;
}
bool allzero(const std::vector<int16_t>& x) { return peak(x) == 0; }
} // namespace

int main() {
    std::cout << "{\n  \"specimen\":\"FX-05\",\"scope\":\"native numerical execution; physical NOT-RUN\",\n  \"checks\":[\n";
    auto e = std::make_unique<fx05::Engine>();

    // Every PCM16 code in each channel, including asymmetric endpoints.
    std::vector<int16_t> all_codes(65536 * 2);
    for (unsigned i = 0; i < 65536; ++i) {
        all_codes[2*i] = static_cast<int16_t>(static_cast<int>(i) - 32768);
        all_codes[2*i+1] = static_cast<int16_t>(32767 - static_cast<int>(i));
    }
    e->set_bypass(true);
    check(execute(*e, all_codes) == all_codes, "bit_exact_bypass_all_65536_codes_per_channel");
    auto in_place = all_codes;
    e->process(in_place.data(), in_place.data(), in_place.size()/2);
    check(in_place == all_codes, "bit_exact_inplace_bypass");
    e->set_bypass(false);

    // Analytic impulse timing: write/read convention is independently checked.
    auto p = transparent_delay(); p.right_ms = 2.0f;
    e->set_params(p); e->reset();
    std::vector<int16_t> impulse(2048*2); impulse[0] = 16384; impulse[1] = -8192;
    auto y = execute(*e, impulse);
    bool timing = true;
    for (unsigned n=0;n<2048;++n) {
        timing &= y[2*n] == (n==48 ? 16384 : 0);
        timing &= y[2*n+1] == (n==96 ? -8192 : 0);
    }
    check(timing, "integer_delay_left_48_right_96_frames_exact");

    p = transparent_delay(48.5f); e->set_params(p); e->reset();
    y = execute(*e, impulse);
    bool fractional = true;
    for (unsigned n=0;n<2048;++n) {
        const int want_l = (n==48 || n==49) ? 8192 : 0;
        const int want_r = (n==48 || n==49) ? -4096 : 0;
        fractional &= std::abs(y[2*n] - want_l)<=1 && std::abs(y[2*n+1] - want_r)<=1;
    }
    check(fractional, "half_frame_impulse_two_equal_taps");

    p = transparent_delay(); p.feedback = 0.5f;
    e->set_params(p); e->reset(); y = execute(*e, impulse);
    bool decay = true;
    for (unsigned k=1;k<=10;++k) {
        decay &= y[2*48*k] == (16384 >> (k-1));
        decay &= y[2*48*k+1] == -(8192 >> (k-1));
    }
    check(decay, "geometric_feedback_half_amplitude_ten_repeats");

    impulse[1] = 0;
    p.cross_feedback = 1.0f; e->set_params(p); e->reset(); y = execute(*e, impulse);
    bool pingpong = true;
    for (unsigned k=1;k<=10;++k) {
        const unsigned active = (k+1)%2;
        pingpong &= y[2*48*k+active] == (16384 >> (k-1));
        pingpong &= y[2*48*k+(1-active)] == 0;
    }
    check(pingpong, "cross_feedback_alternates_channels_exactly");

    // The second echo is the first-order lowpass impulse, before later echoes overlap.
    p = transparent_delay(96); p.feedback=0.5f; p.damping=0.75f;
    e->set_params(p); e->reset(); y=execute(*e,impulse);
    int damping_error=0;
    for (unsigned k=0;k<16;++k) {
        const int expected = static_cast<int>(std::lround(16384.0*0.5*0.25*std::pow(0.75,k)));
        damping_error=std::max(damping_error,std::abs(y[2*(192+k)]-expected));
    }
    check(damping_error<=1,"feedback_damping_matches_analytic_pole",damping_error);

    // A ramp gives an independent fractional read-position witness during a
    // parameter transition: delay rises exactly 0.25 frame per input frame.
    p=transparent_delay(48);e->set_params(p);e->reset();
    std::vector<int16_t> ramp(600*2),rampout(ramp.size());
    for(unsigned n=0;n<600;++n)ramp[2*n]=ramp[2*n+1]=static_cast<int16_t>(n*8);
    e->process(ramp.data(),rampout.data(),300);
    p.left_ms=p.right_ms=96.0f/48;e->set_params(p);
    e->process(ramp.data()+600,rampout.data()+600,300);
    int slew_error=0;
    for(unsigned n=300;n<600;++n) {
        const double delay=std::min(96.0,48.0+0.25*(n-299));
        const int expected=int(std::lround(8.0*(n-delay)));
        slew_error=std::max(slew_error,std::abs(rampout[2*n]-expected));
    }
    check(slew_error<=1,"delay_change_has_bounded_quarter_frame_slew",slew_error);

    // At 12 kHz and half a sample, linear interpolation has sqrt(1/2) gain.
    // This records a real quality limitation, not a pass based on loose identity.
    constexpr double pi=3.14159265358979323846;
    std::vector<int16_t> tone(48000*2);
    for(unsigned n=0;n<48000;++n) tone[2*n]=static_cast<int16_t>(std::lround(12000*std::sin(2*pi*12000*n/48000)));
    p=transparent_delay(31.5f); e->set_params(p); e->reset(); y=execute(*e,tone);
    double e_in=0,e_out=0;
    for(unsigned n=1000;n<48000;++n) { e_in+=double(tone[2*n])*tone[2*n]; e_out+=double(y[2*n])*y[2*n]; }
    const double gain=std::sqrt(e_out/e_in);
    check(std::abs(gain-std::sqrt(0.5))<0.0001,"linear_fractional_delay_measured_high_frequency_droop",gain);
    p.interpolation=fx05::Interpolation::nearest; e->set_params(p); e->reset(); y=execute(*e,tone);
    e_out=0; for(unsigned n=1000;n<48000;++n) e_out+=double(y[2*n])*y[2*n];
    check(std::abs(std::sqrt(e_out/e_in)-1.0)<1e-6,"nearest_comparator_preserves_tone_gain_but_quantizes_delay",std::sqrt(e_out/e_in));

    // No cross-channel contamination when explicit cross feedback is zero.
    p=transparent_delay(81.25f); p.feedback=0.83f; p.damping=0.8f;
    e->set_params(p); e->reset(); y=execute(*e,tone);
    bool isolated=true; for(unsigned n=0;n<48000;++n) isolated &= y[2*n+1]==0;
    check(isolated,"stereo_isolation_without_cross_feedback");

    std::vector<int16_t> random(120003*2); uint32_t seed=0x347f91a5;
    for(auto& sample:random) sample=static_cast<int16_t>(int(random_word(seed)&65535U)-32768);
    e->set_preset(2); e->reset(); const auto whole=execute(*e,random);
    e->reset(); std::vector<int16_t> chunks(random.size());
    std::size_t at=0;
    const unsigned sizes[]={1,7,48,64,127,251}; unsigned part=0;
    while(at<random.size()/2) {
        const std::size_t n=std::min<std::size_t>(sizes[part++%6],random.size()/2-at);
        e->process(random.data()+2*at,chunks.data()+2*at,n); at+=n;
    }
    check(whole==chunks,"arbitrary_block_segmentation_exact");
    e->reset(); in_place=random; e->process(in_place.data(),in_place.data(),in_place.size()/2);
    check(in_place==whole,"wet_processing_inplace_exact");
    e->reset(); check(execute(*e,random)==whole,"reset_replay_is_deterministic");
    e->reset(); check(allzero(execute(*e,std::vector<int16_t>(48000*2))),"stream_reset_erases_all_old_audio");
    e->process(random.data(),chunks.data(),random.size()/2);
    e->set_bypass(true); e->set_bypass(false);
    check(allzero(execute(*e,std::vector<int16_t>(48000*2))),"bypass_reengagement_erases_old_tail");

    // Pathological valid endpoints, rapid preset changes, saturation and NaNs.
    std::vector<int16_t> stress(480*2), stressout(stress.size());
    bool bounded=true;
    for(unsigned block=0;block<1200;++block) {
        p=transparent_delay(block%2 ? 1.0f : 32766.0f);
        p.right_ms=block%3 ? fx05::Engine::maximum_delay_ms : 1.0f/48.0f;
        p.feedback=0.86f; p.cross_feedback=(block%5)/4.0f; p.damping=(block%2)*0.98f;
        p.interpolation=block%2 ? fx05::Interpolation::linear : fx05::Interpolation::nearest;
        e->set_params(p);
        for(std::size_t n=0;n<stress.size();++n) stress[n]=(block%3==0 ? 32767 : block%3==1 ? -32768 : static_cast<int16_t>(int(random_word(seed)&65535U)-32768));
        e->process(stress.data(),stressout.data(),stress.size()/2);
        bounded &= peak(stressout)<=32768;
    }
    check(bounded && e->maximum_state()<=0.98002f,"extreme_feedback_delay_and_parameter_change_stress",e->maximum_state());
    p.left_ms=std::numeric_limits<float>::quiet_NaN(); p.right_ms=std::numeric_limits<float>::infinity();
    p.feedback=-100; p.cross_feedback=42; p.wet=std::numeric_limits<float>::quiet_NaN();
    p.damping=std::numeric_limits<float>::infinity(); p.input_gain=-1; p.output_gain=100;
    e->set_params(p); e->reset();
    const auto cleaned=e->params();
    check(std::isfinite(cleaned.left_ms) && std::isfinite(cleaned.right_ms) && cleaned.feedback==0 &&
          cleaned.cross_feedback==1 && cleaned.input_gain==0 && cleaned.output_gain==1,
          "nonfinite_and_out_of_range_controls_sanitized");
    check(allzero(execute(*e,std::vector<int16_t>(2000*2))),"silence_after_invalid_control_recovery");

    // Exercise maximum history index and both interpolation branches under ASan.
    p=transparent_delay(32766.0f); e->set_params(p); e->reset();
    std::vector<int16_t> long_impulse(65540*2); long_impulse[0]=12345; long_impulse[1]=-23456;
    y=execute(*e,long_impulse);
    bool maximum_delay=y[2*32766]==12345 && y[2*32766+1]==-23456;
    y[2*32766]=y[2*32766+1]=0;
    check(maximum_delay && allzero(y),"maximum_delay_ring_wrap_impulse_exact");

    // Maximum recurrence gain and history length must eventually become exact
    // PCM silence; this detects quantized feedback limit cycles.
    p=transparent_delay(32766.0f);p.feedback=0.86f;p.cross_feedback=0.5f;
    e->set_params(p);e->reset();
    int16_t first[2]={16384,-8192},firstout[2];e->process(first,firstout,1);
    std::vector<int16_t> quiet(480*2),quietout(quiet.size());
    for(unsigned block=0;block<12000;++block)e->process(quiet.data(),quietout.data(),480);
    check(e->maximum_state()==0.0f && allzero(quietout),"max_feedback_tail_reaches_exact_silence_by_120_native_seconds");
    e->set_preset(0);e->reset();e->process(first,firstout,1);
    p=e->params();p.feedback=p.cross_feedback=p.wet=p.input_gain=p.output_gain=0;
    e->set_params(p);
    for(unsigned block=0;block<400;++block)e->process(quiet.data(),quietout.data(),480);
    check(!e->has_subnormal_state(),"four_second_tail_and_zero_target_controls_have_no_subnormal_state");
    for(unsigned preset=0;preset<fx05::Engine::preset_count;++preset) {
        e->set_preset(preset); e->reset(); y=execute(*e,random);
        check(y!=random && peak(y)>0,"preset_has_measurable_transformation",preset);
    }
    check(fx05::Engine::history_bytes==131072 && fx05::FloatEngine::history_bytes==262144,
          "derived_history_storage_sizes",sizeof(fx05::Engine));

    std::cout << "\n  ],\n  \"total\":"<<checks<<",\"failed\":"<<failures<<",\"physical\":\"NOT-RUN\"\n}\n";
    return failures ? 1 : 0;
}
