#include "dsp.hpp"
#include <chrono>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <limits>
#include <memory>
#include <numeric>
#include <string>
#include <vector>

namespace {
unsigned checks=0,failures=0;
void check(bool ok,const char* name) {
    ++checks;if(!ok) ++failures;
    std::cout << (ok?"PASS ":"FAIL ") << name << '\n';
}
std::vector<int16_t> noise(size_t frames,uint32_t seed=0x5397a31u) {
    std::vector<int16_t> result(frames*2);
    for(auto& s:result) {seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;s=static_cast<int16_t>(seed&65535u);}
    return result;
}
bool zero(const std::vector<int16_t>& x) {return std::all_of(x.begin(),x.end(),[](int16_t v){return v==0;});}
int16_t reference_pcm(double x) {
    const double y=std::round(x*32768.0);
    return static_cast<int16_t>(std::max(-32768.0,std::min(32767.0,y)));
}
std::array<float,8> dense_float_mix(const std::array<float,8>& input) {
    std::array<float,8> out{};
    for(unsigned row=0;row<8;++row)
        for(unsigned col=0;col<8;++col) {
            unsigned bits=row&col,parity=0;
            while(bits) {parity^=bits&1u;bits>>=1;}
            out[row]+=(parity?-1.0f:1.0f)*input[col];
        }
    return out;
}

// Deliberately independent dense-matrix, double-precision reference. No production
// butterfly, production clamp/converter, production delay storage or helpers used.
struct Reference {
    const std::array<unsigned,8> n{1493,1601,1747,1867,1999,2141,2281,2411};
    std::array<std::vector<double>,8> lines;
    std::array<size_t,8> cursor{};
    std::array<double,8> lp{},gain{};
    double damping;
    explicit Reference(double seconds,double damp):damping(damp) {
        for(unsigned j=0;j<8;++j) {lines[j].resize(n[j]);gain[j]=std::pow(10.0,-3.0*n[j]/(48000.0*seconds));}
    }
    std::array<double,2> step(double l,double r) {
        std::array<double,8> delayed{},filtered{},mixed{};
        for(unsigned j=0;j<8;++j) {
            delayed[j]=lines[j][cursor[j]];
            filtered[j]=lp[j]=(1-damping)*delayed[j]+damping*lp[j];
        }
        for(unsigned row=0;row<8;++row)
            for(unsigned col=0;col<8;++col) {
                unsigned bits=row&col,parity=0;
                while(bits) {parity^=bits&1u;bits>>=1;}
                mixed[row]+=(parity?-1:1)*filtered[col]/std::sqrt(8.0);
            }
        constexpr int il[8]={1,1,1,1,-1,-1,-1,-1},ir[8]={1,1,-1,-1,1,1,-1,-1};
        constexpr int ol[8]={1,-1,1,-1,1,-1,1,-1},orr[8]={1,-1,-1,1,-1,1,1,-1};
        std::array<double,2> out{};
        for(unsigned j=0;j<8;++j) {
            lines[j][cursor[j]]=0.45/std::sqrt(8.0)*(il[j]*l+ir[j]*r)+gain[j]*mixed[j];
            cursor[j]=(cursor[j]+1)%n[j];
            out[0]+=1.3/std::sqrt(8.0)*ol[j]*delayed[j];
            out[1]+=1.3/std::sqrt(8.0)*orr[j]*delayed[j];
        }
        return out;
    }
};
std::vector<double> impulse(fx09::Params p,size_t frames) {
    auto e=std::make_unique<fx09::Engine>();e->set_params(p);e->reset();
    std::vector<double> energy(frames);
    for(size_t n=0;n<frames;++n) {float l,r;e->process_frame(n==0?0.5f:0,0,l,r);energy[n]=double(l)*l+double(r)*r;}
    return energy;
}
double t60_from_edc(const std::vector<double>& impulse_energy) {
    std::vector<double> edc(impulse_energy.size());
    double sum=0;for(size_t i=edc.size();i-->0;) edc[i]=sum+=impulse_energy[i];
    double x=0,y=0,xx=0,xy=0;size_t count=0;
    for(size_t i=0;i<edc.size();++i) {
        const double db=10*std::log10(std::max(1e-300,edc[i]/edc[0]));
        if(db<=-5 && db>=-25) {const double t=double(i)/48000;x+=t;y+=db;xx+=t*t;xy+=t*db;++count;}
    }
    if(count<100) return 0;
    const double slope=(count*xy-x*y)/(count*xx-x*x);
    return -60/slope;
}
} // namespace

int main() {
    std::cout<<std::setprecision(10);
    check(sizeof(fx09::Engine)<96*1024,"internal-RAM Engine below 96 KiB");
    std::array<std::array<float,8>,256> vectors{};uint32_t rng=0x33731u;
    float mix_error=0;
    for(auto& row:vectors) {
        for(float& v:row) {rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;v=static_cast<float>(int(rng&65535u)-32768)/32768.0f;}
        auto fast=row;fx09::detail::hadamard8(fast);const auto dense=dense_float_mix(row);
        for(unsigned i=0;i<8;++i)mix_error=std::max(mix_error,std::fabs(fast[i]-dense[i]));
    }
    check(mix_error<2e-6f,"butterfly vs dense float matrix: matched 256-vector workload within 2e-6");
    volatile double mix_checksum=0;
    const auto mix_start=std::chrono::steady_clock::now();
    for(unsigned n=0;n<200000;++n){const auto v=dense_float_mix(vectors[n&255]);mix_checksum+=v[n&7];}
    const auto dense_end=std::chrono::steady_clock::now();
    for(unsigned n=0;n<200000;++n){auto v=vectors[n&255];fx09::detail::hadamard8(v);mix_checksum+=v[n&7];}
    const auto fast_end=std::chrono::steady_clock::now();
    std::cout<<"METRIC mix_max_absolute_error "<<mix_error
             <<"\nMETRIC host_dense_mix_ns "<<std::chrono::duration<double,std::nano>(dense_end-mix_start).count()/200000
             <<"\nMETRIC host_butterfly_mix_ns "<<std::chrono::duration<double,std::nano>(fast_end-dense_end).count()/200000
             <<"\nMETRIC mix_checksum "<<mix_checksum<<'\n';
    auto engine=std::make_unique<fx09::Engine>();
    std::vector<int16_t> silent(24000*2),out(silent.size());
    for(unsigned p=0;p<3;++p) {
        engine->set_preset(p);engine->reset();engine->process(silent.data(),out.data(),silent.size()/2);
        check(zero(out),fx09::Engine::preset_name(p));
    }
    auto random=noise(65536);
    for(size_t i=0;i<65536;++i) {random[2*i]=static_cast<int16_t>(static_cast<int>(i)-32768);random[2*i+1]=static_cast<int16_t>(32767-static_cast<int>(i));}
    out.resize(random.size());engine->set_bypass(true);engine->process(random.data(),out.data(),65536);
    check(out==random,"bypass preserves all 65536 PCM16 codes in both channels");
    engine->process(out.data(),out.data(),65536);check(out==random,"bypass supports exact in-place PCM");
    engine->set_bypass(false);

    fx09::Params dry;dry.wet=0;dry.level=1;engine->set_params(dry);engine->reset();
    engine->process(random.data(),out.data(),65536);
    check(out==random,"wet=0 level=1 preserves all PCM16 codes");

    fx09::Params isolated{0.8f,0.31f,0,0,1,1};
    engine->set_params(isolated);engine->reset();Reference ref(isolated.decay_seconds,isolated.damping);
    double max_float_error=0;int max_lsb=0;size_t first=999999;
    for(size_t n=0;n<96000;++n) {
        const float in=n==0?0.5f:0;
        // At g=0 an all-pass is a pure delay, not an identity: left stages
        // contribute 127+389=516 frames (right stages would contribute 636).
        float l,r;engine->process_frame(in,0,l,r);const auto expected=ref.step(n==516?0.5:0,0);
        if(first==999999 && (l!=0 || r!=0)) first=n;
        max_float_error=std::max({max_float_error,std::fabs(double(l)-expected[0]),std::fabs(double(r)-expected[1])});
        max_lsb=std::max({max_lsb,std::abs(int(fx09::detail::pcm(l))-int(reference_pcm(expected[0]))),std::abs(int(fx09::detail::pcm(r))-int(reference_pcm(expected[1])))});
    }
    check(first==2009,"first fully wet reflection at exact 1493+516=2009-frame delay");
    check(max_float_error<2e-7,"dense double-matrix reference: max float error < 2e-7 over 2 seconds");
    check(max_lsb<=1,"dense double-matrix reference: PCM difference <= 1 LSB");
    std::cout<<"METRIC reference_max_float_error "<<max_float_error<<"\nMETRIC reference_max_pcm_lsb "<<max_lsb<<'\n';

    fx09::Params decay{1.8f,0,0,0,1,1};
    const auto ir=impulse(decay,5*48000);const double measured=t60_from_edc(ir);
    check(measured>1.7 && measured<1.9,"undamped EDC T20 extrapolated RT60 within 0.1 seconds of 1.8-second model");
    std::cout<<"METRIC undamped_rt60_seconds "<<measured<<'\n';
    engine->set_preset(0);const auto short_ir=impulse(engine->params(),6*48000);
    engine->set_preset(1);const auto hall_ir=impulse(engine->params(),6*48000);
    const double short_t60=t60_from_edc(short_ir),hall_t60=t60_from_edc(hall_ir);
    check(hall_t60>short_t60*2.0,"wide-hall decay is more than twice short-room decay");
    std::cout<<"METRIC short_room_rt60_seconds "<<short_t60<<"\nMETRIC wide_hall_rt60_seconds "<<hall_t60<<'\n';

    engine->set_preset(1);engine->reset();double ll=0,rr=0,lr=0,tail_energy=0;size_t active=0;
    for(size_t n=0;n<48000;++n) {
        float l,r;engine->process_frame(n==0?0.5f:0,0,l,r);
        if(n>=4800) {ll+=double(l)*l;rr+=double(r)*r;lr+=double(l)*r;active+=(l!=0||r!=0);tail_energy+=double(l)*l+double(r)*r;}
    }
    const double correlation=lr/std::sqrt(ll*rr);
    check(ll>0 && rr>0 && std::fabs(correlation)<0.8,"left impulse produces decorrelated stereo tail");
    check(active>40000 && tail_energy>1e-8,"FDN produces dense nonzero late reverberation");
    std::cout<<"METRIC late_stereo_correlation "<<correlation<<'\n';

    const auto input=noise(50000);std::vector<int16_t> whole(input.size()),seg(input.size()),inplace=input;
    engine->set_preset(2);engine->reset();engine->process(input.data(),whole.data(),50000);
    engine->reset();size_t done=0;while(done<50000) {const size_t n=std::min<size_t>(1+(done*13)%137,50000-done);engine->process(input.data()+2*done,seg.data()+2*done,n);done+=n;}
    check(whole==seg,"processing is invariant to arbitrary block segmentation");
    engine->reset();engine->process(inplace.data(),inplace.data(),50000);check(whole==inplace,"DSP supports exact in-place buffers");
    engine->reset();out.assign(silent.size(),99);engine->process(silent.data(),out.data(),silent.size()/2);check(zero(out),"reset removes complete reverb and early-reflection history");
    engine->process(input.data(),whole.data(),50000);engine->set_bypass(true);engine->set_bypass(false);
    engine->process(silent.data(),out.data(),silent.size()/2);check(zero(out),"bypass transitions clear stale tail");

    fx09::Params invalid;invalid.decay_seconds=INFINITY;invalid.damping=NAN;invalid.diffusion=-100;invalid.early=100;invalid.wet=NAN;invalid.level=-1;
    engine->set_params(invalid);
    check(engine->params().decay_seconds==1.8f && engine->params().damping==0.38f && engine->params().diffusion==0 && engine->params().early==0.5f && engine->params().level==0,"parameter nonfinite fallback and range clamp");

    engine->set_preset(1);engine->reset();
    auto zero_controls=engine->params();
    zero_controls.damping=zero_controls.diffusion=zero_controls.early=zero_controls.wet=zero_controls.level=0;
    engine->set_params(zero_controls);
    for(unsigned n=0;n<96000;++n){float l,r;engine->process_frame(0,0,l,r);}
    check(engine->controls_are_normal(),"two-second zero-control smoothing does not strand subnormals");
    zero_controls.damping=zero_controls.diffusion=zero_controls.early=zero_controls.wet=zero_controls.level=1.0e-40f;
    engine->set_params(zero_controls);engine->reset();
    check(engine->controls_are_normal() && engine->params().wet==0 && engine->params().damping==0,
          "subnormal control requests snap to documented zero floor");

    engine->set_params({8,0.98f,0.72f,0.5f,1,1});engine->reset();
    bool finite=true;float maximum=0;
    for(size_t n=0;n<480000;++n) {
        if(n%6400==0) engine->set_params({n%12800?8.0f:0.12f,n%19200?0.98f:0.0f,n%25600?0.72f:0.0f,0.5f,1,1});
        float l,r;engine->process_frame(n%96000<48000?1.0f:-1.0f,n&1?-1.0f:1.0f,l,r);
        finite&=std::isfinite(l)&&std::isfinite(r);maximum=std::max({maximum,std::fabs(l),std::fabs(r)});
    }
    check(finite && std::isfinite(engine->state_peak()) && engine->state_peak()<=8,"10-second full-scale/control-corner stress remains finite and state bounded");
    std::cout<<"METRIC stress_float_output_peak "<<maximum<<"\nMETRIC state_bytes "<<sizeof(fx09::Engine)<<'\n';

    engine->set_preset(1);engine->reset();std::array<int16_t,256> block{},result{};
    for(size_t i=0;i<block.size();++i) block[i]=static_cast<int16_t>((int(i)*7919)%20000-10000);
    uint64_t checksum=0;const auto t0=std::chrono::steady_clock::now();
    for(unsigned i=0;i<4000;++i) {engine->process(block.data(),result.data(),128);checksum+=static_cast<uint16_t>(result[i%256]);}
    const auto elapsed=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-t0).count();
    std::cout<<"METRIC host_benchmark_us_per_128_frame_block "<<elapsed/4000<<"\nMETRIC benchmark_checksum "<<checksum<<'\n';
    std::cout<<"SUMMARY "<<checks<<' '<<failures<<'\n';return failures?1:0;
}
