#include "dsp.hpp"
#include <chrono>
#include <iomanip>
#include <iostream>
#include <memory>
#include <vector>

namespace {
unsigned checks=0,failures=0;
void check(bool ok,const char* name) {++checks;if(!ok)++failures;std::cout<<(ok?"PASS ":"FAIL ")<<name<<'\n';}
std::vector<int16_t> signal(size_t frames) {
    std::vector<int16_t> x(frames*2);
    constexpr double pi=3.1415926535897932384626433832795;
    for(size_t i=0;i<frames;++i) {x[2*i]=static_cast<int16_t>(std::round(19000*std::sin(2*pi*997*i/48000)));x[2*i+1]=static_cast<int16_t>(std::round(12000*std::sin(2*pi*241*i/48000)));}
    return x;
}
bool zero(const std::vector<int16_t>& x) {return std::all_of(x.begin(),x.end(),[](int16_t v){return v==0;});}
int16_t reference_pcm(double x) {return static_cast<int16_t>(std::max(-32768.0,std::min(32767.0,std::round(x*32768.0))));}
}

int main() {
    std::cout<<std::setprecision(10);
    check(sizeof(fx10::Engine)<72*1024,"internal-RAM Engine below 72 KiB");
    auto e=std::make_unique<fx10::Engine>();
    std::vector<int16_t> silent(48000*2),out(silent.size());
    for(unsigned p=0;p<3;++p) {e->set_preset(p);e->reset();e->process(silent.data(),out.data(),48000);check(zero(out),fx10::Engine::preset_name(p));}
    std::vector<int16_t> codes(65536*2),codes_out(codes.size());
    for(size_t i=0;i<65536;++i) {codes[2*i]=static_cast<int16_t>(static_cast<int>(i)-32768);codes[2*i+1]=static_cast<int16_t>(32767-static_cast<int>(i));}
    e->set_bypass(true);e->process(codes.data(),codes_out.data(),65536);check(codes==codes_out,"bypass preserves all PCM16 values in stereo");
    e->process(codes_out.data(),codes_out.data(),65536);check(codes==codes_out,"bypass supports in-place PCM");e->set_bypass(false);
    fx10::Params dry;dry.wet=0;dry.level=1;e->set_params(dry);e->reset();e->process(codes.data(),codes_out.data(),65536);
    check(codes==codes_out,"wet=0 level=1 preserves complete PCM16 domain");

    // Isolate one grain: 100 grains/s schedules at frame 479, 384-frame length,
    // no random pitch/position/pan, 240-frame lookback, no overlap. This oracle
    // uses source-time arithmetic and an analytic cosine, not Engine history.
    fx10::Params one{8,100,5,0,0,0,0,1,1,false,false};
    e->set_params(one);e->reset();const auto input=signal(900);out.assign(input.size(),0);
    e->process(input.data(),out.data(),900);
    int max_lsb=0;unsigned first=99999;
    constexpr double pi=3.1415926535897932384626433832795;
    for(unsigned n=0;n<900;++n) {
        const bool active=n>=479 && n<479+384;
        const double env=active?0.5-0.5*std::cos(2*pi*(n-479)/383.0):0;
        for(unsigned c=0;c<2;++c) {
            const int16_t expected=active?reference_pcm((input[2*(n-239)+c]/32768.0)*env):0;
            max_lsb=std::max(max_lsb,std::abs(int(out[2*n+c])-int(expected)));
        }
        if(first==99999 && (out[2*n]||out[2*n+1])) first=n;
    }
    check(e->birth_count()==1 && e->last_birth().length==384,"deterministic scheduler births exactly one 384-frame grain");
    check(first==480,"Hann first sample is zero; first audible sample occurs at frame 480");
    check(max_lsb<=1,"single-grain source-time/cosine oracle differs by <= 1 PCM LSB");
    check(out[2*479]==0 && out[2*(479+383)]==0,"grain envelope starts and ends at exact zero");
    std::cout<<"METRIC grain_oracle_max_pcm_lsb "<<max_lsb<<'\n';

    // A fractional playback trajectory has 1.5x speed, independently reconstructed
    // from the stored birth delay and analytic source samples. Random draws exist
    // but all spread controls are exactly zero.
    one.pitch_semitones=static_cast<float>(12*std::log2(1.5));one.position_ms=8;one.envelope=fx10::Envelope::Parabolic;
    e->set_params(one);e->reset();e->process(input.data(),out.data(),900);
    const auto birth=e->last_birth();max_lsb=0;
    for(unsigned age=0;age<384;++age) {
        const double pos=480.0-birth.delay+birth.step*age;
        const unsigned ix=static_cast<unsigned>(std::floor(pos));const double frac=pos-ix;
        const double u=age/383.0,env=4*u*(1-u);
        for(unsigned c=0;c<2;++c) {
            const double sample=(input[2*ix+c]+frac*(int(input[2*(ix+1)+c])-input[2*ix+c]))/32768.0;
            const int16_t expected=reference_pcm(env*sample);
            max_lsb=std::max(max_lsb,std::abs(int(out[2*(479+age)+c])-int(expected)));
        }
    }
    check(std::fabs(birth.step-1.5f)<1e-6f,"pitch control produces 1.5x fractional source trajectory");
    check(max_lsb<=1,"fractional linear interpolation/source-time oracle <= 1 PCM LSB");
    std::cout<<"METRIC fractional_oracle_max_pcm_lsb "<<max_lsb<<'\n';

    // Regression from independent review: a float ABSOLUTE ring coordinate
    // loses non-dyadic increments at large indices, yielding thousands of PCM
    // codes of pitch/position error over a grain. Exercise many ring wraps,
    // both directions and four non-dyadic steps against a double source-time
    // calculation. The production split index/Q25 representation is not reused.
    std::vector<int16_t> trajectory_source(200000*2);
    for(unsigned n=0;n<200000;++n) {
        trajectory_source[2*n]=static_cast<int16_t>(std::lround(16000*std::sin(2*pi*997*n/48000)));
        trajectory_source[2*n+1]=static_cast<int16_t>(std::lround(14000*std::cos(2*pi*2203*n/48000)));
    }
    for(float rate:{0.37123f,0.81713f,1.37123f,1.97123f}) for(bool reverse:{false,true}) {
        fx10::Params trajectory{80,5,150,0,12*std::log2(rate),0,0,1,1,reverse,false,
                               fx10::Envelope::Parabolic,fx10::Interpolation::Linear};
        e->set_params(trajectory);e->reset();uint32_t births=0;unsigned born=0;
        fx10::Engine::Birth last{};int peak=0;double square=0;size_t count=0;bool valid=true;
        int16_t sample[2]{};
        for(unsigned n=0;n<200000;++n) {
            e->process(trajectory_source.data()+2*n,sample,1);
            if(e->birth_count()!=births) {births=e->birth_count();born=n;last=e->last_birth();}
            if(!births || n-born>=last.length) continue;
            const unsigned age=n-born;
            const double position=double(born+1)-last.delay+double(last.step)*age;
            if(position<0 || std::floor(position)+1>n) {valid=false;continue;}
            const unsigned index=static_cast<unsigned>(std::floor(position));
            const double fraction=position-index,u=double(age)/(last.length-1),env=4*u*(1-u);
            for(unsigned c=0;c<2;++c) {
                const double source=trajectory_source[2*index+c]+fraction*
                    (int(trajectory_source[2*(index+1)+c])-trajectory_source[2*index+c]);
                const int expected=static_cast<int>(std::lround(env*source));
                const int delta=int(sample[c])-expected;peak=std::max(peak,std::abs(delta));
                square+=double(delta)*delta;++count;
            }
        }
        check(valid && births>=19 && count>100000 && peak<=1,
              "non-dyadic/wrapped/reverse source-time oracle <= 1 PCM LSB");
        std::cout<<"METRIC trajectory_rate "<<rate<<" reverse "<<reverse<<" peak_pcm_lsb "<<peak
                 <<" rms_pcm_lsb "<<std::sqrt(square/count)<<'\n';
    }

    // Stereo histories remain separate even when grains use pan weights.
    auto left_only=signal(48000);for(size_t n=0;n<48000;++n)left_only[2*n+1]=0;
    e->set_preset(0);e->reset();out.resize(left_only.size());e->process(left_only.data(),out.data(),48000);
    bool right_zero=true;double left_energy=0;for(size_t n=0;n<48000;++n){right_zero&=out[2*n+1]==0;left_energy+=double(out[2*n])*out[2*n];}
    check(right_zero && left_energy>0,"grains preserve stereo channel identity without leakage");
    check(e->peak_active_grains()>=2 && e->peak_active_grains()<=fx10::Engine::max_grains,"default cloud actually overlaps multiple grains within fixed bound");

    const auto long_input=signal(72000);std::vector<int16_t> whole(long_input.size()),seg(long_input.size()),inplace=long_input;
    e->set_preset(1);e->reset();e->process(long_input.data(),whole.data(),72000);
    e->reset();size_t done=0;while(done<72000){const size_t n=std::min<size_t>(1+(done*7)%131,72000-done);e->process(long_input.data()+done*2,seg.data()+done*2,n);done+=n;}
    check(whole==seg,"random scheduling/controls invariant to block segmentation");
    e->reset();e->process(inplace.data(),inplace.data(),72000);check(whole==inplace,"DSP supports exact in-place input/output");
    e->reset();e->process(long_input.data(),seg.data(),72000);check(whole==seg,"reset replays deterministic seed and complete history");
    e->reset();out.resize(silent.size());e->process(silent.data(),out.data(),48000);check(zero(out),"reset removes grains/history and prevents stale sound");

    auto frozen_a=std::make_unique<fx10::Engine>(),frozen_b=std::make_unique<fx10::Engine>();
    frozen_a->set_preset(2);frozen_b->set_preset(2);
    auto freeze_params=frozen_a->params();freeze_params.wet=1;
    frozen_a->set_params(freeze_params);frozen_b->set_params(freeze_params);frozen_a->reset();frozen_b->reset();
    std::vector<int16_t> warm(20000*2);frozen_a->process(long_input.data(),warm.data(),20000);frozen_b->process(long_input.data(),warm.data(),20000);
    check(frozen_a->frozen() && frozen_a->available_history()==16384,"freeze preset captures full history then latches without utility");
    std::vector<int16_t> a(30000*2),b(a.size());frozen_a->process(long_input.data(),a.data(),30000);frozen_b->process(silent.data(),b.data(),30000);
    check(a==b && !zero(a),"fully wet freeze ignores later input and retains captured textured audio");
    freeze_params.freeze=false;frozen_a->set_params(freeze_params);frozen_a->process(silent.data(),a.data(),30000);
    check(!frozen_a->frozen(),"freeze release resumes recording after bounded fade");
    frozen_a->set_bypass(true);frozen_a->set_bypass(false);frozen_a->process(silent.data(),a.data(),30000);
    check(zero(a),"bypass transitions discard frozen history");

    fx10::Params invalid;invalid.grain_ms=NAN;invalid.pitch_semitones=INFINITY;invalid.density=-4;invalid.stereo_spread=4;
    invalid.envelope=static_cast<fx10::Envelope>(99);invalid.interpolation=static_cast<fx10::Interpolation>(99);e->set_params(invalid);
    check(e->params().grain_ms==48 && e->params().pitch_semitones==0 && e->params().density==5 && e->params().stereo_spread==1 && e->params().envelope==fx10::Envelope::Hann && e->params().interpolation==fx10::Interpolation::Linear,"nonfinite/range/enum parameter validation");

    e->set_preset(0);e->reset();auto control_zero=e->params();control_zero.wet=control_zero.level=0;
    e->set_params(control_zero);e->process(silent.data(),out.data(),48000);e->process(silent.data(),out.data(),48000);
    check(e->controls_are_normal(),"two-second zero-target controls do not strand subnormals");
    control_zero.wet=control_zero.level=1e-40f;e->set_params(control_zero);e->reset();
    check(e->controls_are_normal() && e->params().wet==0 && e->params().level==0,
          "subnormal control requests snap to documented zero floor");

    // Extreme valid trajectories: slow/fast/reverse, oldest/latest requests,
    // maximum length/density/spread and repeated freeze/release changes.
    e->reset();std::array<int16_t,128> full{},processed{};for(size_t i=0;i<full.size();++i)full[i]=i&1?32767:-32768;
    bool bounded=true;unsigned observed_peak=0;
    for(unsigned k=0;k<12000;++k) {
        if(k%97==0) e->set_params({80,100,k%194?280.0f:5.0f,120,k%291?12.0f:-24.0f,12,1,1,1,bool(k%388),bool(k%485),fx10::Envelope::Hann,fx10::Interpolation::Linear});
        e->process(full.data(),processed.data(),64);observed_peak=std::max(observed_peak,e->active_grains());
        // Stereo hard signs prove no wrap/clipping leakage through signed arithmetic.
        for(size_t i=0;i<64;++i) bounded&=processed[2*i]<=0 && processed[2*i+1]>=0;
    }
    check(bounded && observed_peak<=12 && observed_peak>=2,"16-second extreme-trajectory/freeze stress preserves channel signs and grain bound");
    std::cout<<"METRIC stress_max_active_grains "<<observed_peak<<"\nMETRIC stress_skipped_births "<<e->skipped_count()<<'\n';

    // Quality/cost alternative: same fractional trajectory, deterministic input,
    // envelope and controls; nearest and linear differ only in history reading.
    one.pitch_semitones=static_cast<float>(12*std::log2(1.5));one.position_ms=8;one.interpolation=fx10::Interpolation::Linear;
    e->set_params(one);e->reset();out.resize(input.size());e->process(input.data(),out.data(),900);
    one.interpolation=fx10::Interpolation::Nearest;e->set_params(one);e->reset();std::vector<int16_t> nearest(input.size());e->process(input.data(),nearest.data(),900);
    double delta=0;for(size_t i=0;i<out.size();++i){const double d=double(out[i])-nearest[i];delta+=d*d;}
    check(delta>0,"nearest interpolation alternative differs on fractional trajectory (not matched quality)");
    double linear_error=0,nearest_error=0;
    const auto interpolation_birth=e->last_birth();
    for(unsigned age=0;age<384;++age) {
        const double pos=480.0-interpolation_birth.delay+interpolation_birth.step*age;
        const double u=age/383.0,env=4*u*(1-u);
        const double expected=19000*std::sin(2*pi*997*pos/48000)*env;
        const double ld=out[2*(479+age)]-expected,nd=nearest[2*(479+age)]-expected;
        linear_error+=ld*ld;nearest_error+=nd*nd;
    }
    check(linear_error<nearest_error*0.1,"linear interpolation reduces error against continuous 997 Hz source at 1.5x rate");
    std::cout<<"METRIC nearest_vs_linear_pcm_rms "<<std::sqrt(delta/out.size())<<"\nMETRIC state_bytes "<<sizeof(fx10::Engine)<<'\n';
    std::cout<<"METRIC interpolation_linear_oracle_pcm_rms "<<std::sqrt(linear_error/384)
             <<"\nMETRIC interpolation_nearest_oracle_pcm_rms "<<std::sqrt(nearest_error/384)<<'\n';

    e->set_preset(0);e->reset();std::array<int16_t,256> block{},result{};
    for(size_t i=0;i<block.size();++i)block[i]=static_cast<int16_t>((int(i)*7919)%20000-10000);
    uint64_t checksum=0;const auto t0=std::chrono::steady_clock::now();
    for(unsigned i=0;i<4000;++i){e->process(block.data(),result.data(),128);checksum+=static_cast<uint16_t>(result[i%256]);}
    const auto elapsed=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-t0).count();
    std::cout<<"METRIC host_benchmark_us_per_128_frame_block "<<elapsed/4000<<"\nMETRIC benchmark_checksum "<<checksum<<'\n';
    std::cout<<"SUMMARY "<<checks<<' '<<failures<<'\n';return failures?1:0;
}
