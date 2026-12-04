// SPDX-License-Identifier: MIT
#include "dsp.hpp"
#include <array>
#include <complex>
#include <iostream>
#include <limits>
#include <string>
#include <vector>

namespace {
int checks=0,failures=0;
void check(bool ok,const char* name){++checks;if(!ok)++failures;std::cout<<(ok?"PASS ":"FAIL ")<<name<<'\n';}
uint32_t rng=0x7b53a921u;
uint32_t random_u32(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
double shape_reference(double x){return x<-1?-1:x>1?1:1.5*x-.5*x*x*x;}
// Independent Simpson quadrature split at BOTH curve knots. Cubic Simpson
// integration is exact in real arithmetic; no antiderivative code is reused.
double integral_reference(double a,double b){
    if(a==b)return shape_reference(a);
    if(a>b)std::swap(a,b);
    std::vector<double> knots={a,b};
    if(a<-1&&b>-1)knots.push_back(-1);
    if(a<1&&b>1)knots.push_back(1);
    std::sort(knots.begin(),knots.end());
    double area=0;
    for(std::size_t i=1;i<knots.size();++i){double lo=knots[i-1],hi=knots[i];area+=(hi-lo)*(shape_reference(lo)+4*shape_reference((lo+hi)/2)+shape_reference(hi))/6;}
    return area/(b-a);
}
double amplitude(const std::vector<double>& x,unsigned frequency){
    std::complex<double> sum(0,0);
    for(std::size_t i=0;i<x.size();++i){double p=-6.283185307179586*frequency*i/48000;sum+=x[i]*std::complex<double>(std::cos(p),std::sin(p));}
    return 2*std::abs(sum)/x.size();
}
std::vector<int16_t> noise(std::size_t frames){std::vector<int16_t> v(frames*2);for(auto& s:v)s=static_cast<int16_t>(static_cast<int>(random_u32()&65535u)-32768);return v;}
}
int main(){
    using namespace fx07;
    double shape_error=0,average_error=0,odd_error=0;
    for(int i=0;i<100000;++i){
        float x=static_cast<int32_t>(random_u32()%12000001u)/100000.0f-60;
        float p=static_cast<int32_t>(random_u32()%12000001u)/100000.0f-60;
        shape_error=std::max(shape_error,std::abs(Curve::shape(x)-shape_reference(x)));
        average_error=std::max(average_error,std::abs(Curve::average(x,p)-integral_reference(x,p)));
        odd_error=std::max(odd_error,std::abs(static_cast<double>(Curve::average(x,p)+Curve::average(-x,-p))));
    }
    check(shape_error<2e-7,"curve vs independent double polynomial (100000 pairs)");
    check(average_error<5e-7,"ADAA vs knot-split independent quadrature (100000 pairs)");
    check(odd_error<1e-7,"ADAA odd symmetry");
    double boundary_error=0;
    for(float knot:{-1.f,0.f,1.f})for(float d:{0.f,1e-7f,1e-6f,1e-5f,.0001f,.0008f,.0011f,.01f}){
        float x=knot+d,p=knot-d;
        boundary_error=std::max(boundary_error,std::abs(Curve::average(x,p)-integral_reference(x,p)));
    }
    check(boundary_error<3e-7,"coincident and boundary-straddling inputs remain accurate");
    check(Curve::average(4,4)==1&&Curve::average(-5,-5)==-1,"saturated constant-input limit exact");
    check(Curve::shape(std::numeric_limits<float>::infinity())==0&&Curve::average(0,std::numeric_limits<float>::quiet_NaN())==0,"nonfinite curve arguments rejected");
    const unsigned n=48000,f=10000,alias=18000;std::vector<double> plain(n),adaa(n);
    float previous=.9f*std::sin(-6.283185307179586*f/48000);
    for(unsigned i=0;i<n;++i){float x=.9f*std::sin(6.283185307179586*f*i/48000);plain[i]=Curve::shape(x);adaa[i]=Curve::average(x,previous);previous=x;}
    double p_fund=amplitude(plain,f),p_alias=amplitude(plain,alias),a_fund=amplitude(adaa,f),a_alias=amplitude(adaa,alias);
    const double analytic_fund=1.5*.9-.375*.9*.9*.9,analytic_third=.125*.9*.9*.9;
    check(std::abs(p_fund-analytic_fund)<3e-7&&std::abs(p_alias-analytic_third)<3e-7,"memoryless fundamental and aliased third vs analytic cubic spectrum");
    double improvement=20*std::log10((p_alias/p_fund)/(a_alias/a_fund));
    check(improvement>12&&improvement<12.6,"ADAA reduces coherent aliased third relative to fundamental at 10 kHz");
    check(a_fund<p_fund*.9,"ADAA high-frequency droop measured, not hidden as equal response");
    std::cout<<"METRIC quadrature_max_error "<<average_error<<" boundary_max_error "<<boundary_error<<" alias_reduction_db "<<improvement<<" fundamental_ratio "<<a_fund/p_fund<<'\n';
    auto in=noise(20000);std::vector<int16_t> out(in.size());
    Engine e;e.set_bypass(true);e.process(in.data(),out.data(),in.size()/2);
    check(in==out,"bit-exact stereo-distinct PCM16 bypass");
    e.set_bypass(false);e.reset();e.process(in.data(),out.data(),in.size()/2);
    check(out!=in,"default produces a real transformation");
    e.reset();std::vector<int16_t> same(in.size());e.process(in.data(),same.data(),in.size()/2);check(same==out,"reset deterministic");
    e.reset();auto inplace=in;e.process(inplace.data(),inplace.data(),inplace.size()/2);check(inplace==out,"in-place output equals out-of-place");
    e.reset();std::vector<int16_t> split(in.size());std::size_t at=0;
    for(std::size_t size:{1u,17u,48u,64u,511u,1000u,18359u}){e.process(in.data()+2*at,split.data()+2*at,size);at+=size;}
    check(at==20000&&split==out,"stream segmentation independent including odd block sizes");
    bool silence=true,channels=true,finite=true,quiet_after=false;
    std::vector<int16_t> zero(24000*2,0),quiet(zero.size());
    for(unsigned preset=0;preset<3;++preset){
        e.set_preset(preset);e.reset();e.process(zero.data(),quiet.data(),zero.size()/2);
        silence=silence&&std::all_of(quiet.begin(),quiet.end(),[](int16_t x){return x==0;});
        auto left=noise(24000);for(std::size_t i=1;i<left.size();i+=2)left[i]=0;
        e.reset();e.process(left.data(),quiet.data(),left.size()/2);for(std::size_t i=1;i<quiet.size();i+=2)channels=channels&&quiet[i]==0;
        finite=finite&&e.finite_state();
    }
    check(silence,"all presets start with exact silence including asymmetric bias");
    check(channels,"silent right input stays silent with driven left, all presets");
    check(finite,"all preset states finite after sustained stimulus");
    Params bad;bad.drive=std::numeric_limits<float>::quiet_NaN();bad.bias=std::numeric_limits<float>::infinity();bad.emphasis=1e30f;bad.tone_hz=-1;bad.mix=3;bad.output=-2;
    e.set_params(bad,true);const auto safe=e.parameters();check(safe.drive==2&&safe.bias==0&&safe.emphasis==2&&safe.tone_hz==500&&safe.mix==1&&safe.output==0,"invalid/nonfinite controls sanitized explicitly");
    Params tiny;tiny.bias=tiny.emphasis=tiny.mix=tiny.output=std::numeric_limits<float>::denorm_min();e.set_params(tiny,true);const auto canonical=e.parameters();
    check(canonical.bias==0&&canonical.emphasis==0&&canonical.mix==0&&canonical.output==0,"literal subnormal control targets canonicalized to zero");
    bool stress=true;
    std::array<int16_t,128> alternating{},stressout{};for(std::size_t i=0;i<alternating.size();++i)alternating[i]=(i%3)?32767:-32768;
    for(unsigned block=0;block<12000;++block){
        if(block%11==0){Params p;p.drive=(block&1)?12:.25f;p.bias=(block&2)?.45f:-.45f;p.emphasis=(block&4)?2:0;p.tone_hz=(block&8)?18000:500;p.mix=(block&16)?1:0;p.output=1;p.adaa=block&32;e.set_params(p);}
        e.process(alternating.data(),stressout.data(),64);stress=stress&&e.finite_state();
    }
    check(stress,"768000 full-scale frames with extreme control and algorithm changes");
    e.set_preset(0);e.reset();std::array<int16_t,2> impulse={32767,-32768},impout{};e.process(impulse.data(),impout.data(),1);e.process(zero.data(),quiet.data(),zero.size()/2);
    quiet_after=std::all_of(quiet.end()-2000,quiet.end(),[](int16_t x){return x==0;});check(quiet_after,"DC/tone tail decays to PCM silence");
    e.set_bypass(true);e.process(in.data(),out.data(),in.size()/2);e.set_bypass(false);e.process(zero.data(),quiet.data(),zero.size()/2);
    check(std::all_of(quiet.begin(),quiet.end(),[](int16_t x){return x==0;}),"bypass transitions reset state and cannot reveal stale processed audio");
    e.set_preset(1);e.reset();e.process(impulse.data(),impout.data(),1);
    Params fading;fading.bias=0;fading.emphasis=0;fading.mix=0;fading.output=0;e.set_params(fading);
    for(unsigned i=0;i<6;++i)e.process(zero.data(),quiet.data(),zero.size()/2);
    check(!e.has_subnormal_state(),"three-second tail and controls fading to zero retain no subnormal state");
    check(Engine::quantize(-1)==-32768&&Engine::quantize(1)==32767&&Engine::quantize(.5f/32768)==1&&Engine::quantize(-.5f/32768)==-1,"PCM conversion round/saturate endpoints and ties");
    std::cout<<"SUMMARY "<<checks<<' '<<failures<<" state_bytes "<<sizeof(Engine)<<'\n';
    return failures?1:0;
}
