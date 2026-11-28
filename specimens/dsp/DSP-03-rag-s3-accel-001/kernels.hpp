#pragma once
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace s3lab {
constexpr double pi = 3.1415926535897932384626433832795;
constexpr std::size_t table_n = 1024;
constexpr double phase_scale = 4294967296.0;

// Contracts: disjoint arrays unless stated, finite bounded inputs, n > 0
// for circular operations, caller-owned initialized state, no allocation.
inline float dot(const float* a, const float* b, std::size_t n) {
    float s=0;
    for(std::size_t i=0;i<n;++i) s+=a[i]*b[i];
    return s;
}
inline float dot4(const float* a,const float* b,std::size_t n) {
    float s[4]={}; std::size_t i=0;
    for(;n-i>=4;i+=4) for(unsigned k=0;k<4;++k) s[k]+=a[i+k]*b[i+k];
    float r=(s[0]+s[1])+(s[2]+s[3]);
    for(;i<n;++i) r+=a[i]*b[i];
    return r;
}
// Exact Q15 product accumulation in Q30. n <= 2^30; no shift/round per tap.
inline int64_t dot_q15(const int16_t* a,const int16_t* b,std::size_t n) {
    int64_t r=0;
    for(std::size_t i=0;i<n;++i) r+=int32_t(a[i])*int32_t(b[i]);
    return r;
}
inline int16_t q15(float x) {
    const double y=std::max(-32768.0,std::min(32767.0,double(x)*32768.0));
    return int16_t(std::lround(y));
}
inline void make_tables(float* f,int16_t* q) {
    for(std::size_t i=0;i<table_n;++i) {
        f[i]=float(std::sin(2*pi*double(i)/table_n));
        q[i]=q15(f[i]);
    }
}
inline float wave(const float* t,uint32_t phase) {
    constexpr uint32_t mask=(1u<<22)-1;
    const unsigned i=phase>>22;
    const float u=float(phase&mask)*(1.0f/4194304.0f);
    return t[i]+u*(t[(i+1)&1023]-t[i]);
}
inline float wave_q15(const int16_t* t,uint32_t phase) {
    // Q15 table, Q16 interpolation fraction; rounded to nearest Q15.
    const unsigned i=phase>>22, u=(phase>>6)&65535;
    const int64_t v=int64_t(t[i])*(65536-u)+int64_t(t[(i+1)&1023])*u;
    const int64_t r=v>=0?(v+32768)/65536:-((-v+32768)/65536);
    return float(r)*(1.0f/32768.0f);
}
inline void oscillator(float* y,std::size_t n,const float* t,uint32_t& phase,uint32_t step) {
    for(std::size_t i=0;i<n;++i){ y[i]=wave(t,phase); phase+=step; }
}
inline void oscillator_q15(float* y,std::size_t n,const int16_t* t,uint32_t& phase,uint32_t step) {
    for(std::size_t i=0;i<n;++i){ y[i]=wave_q15(t,phase); phase+=step; }
}
// Biquad convention H(z)=(b0+b1*z^-1+b2*z^-2)/(1+a1*z^-1+a2*z^-2).
struct Biquad {float b0,b1,b2,a1,a2;};
struct DF1 {float x1=0,x2=0,y1=0,y2=0;};
struct DF2 {float w0=0,w1=0;};
inline float biquad_df2(float x,Biquad c,DF2& s){
    float d=x-c.a1*s.w0-c.a2*s.w1;
    float y=c.b0*d+c.b1*s.w0+c.b2*s.w1;
    s.w1=s.w0;s.w0=d;return y;
}
struct TDF2 {float z1=0,z2=0;};
inline float biquad_df1(float x,Biquad c,DF1& s) {
    float y=c.b0*x+c.b1*s.x1+c.b2*s.x2-c.a1*s.y1-c.a2*s.y2;
    s.x2=s.x1;s.x1=x;s.y2=s.y1;s.y1=y;return y;
}
inline float biquad_tdf2(float x,Biquad c,TDF2& s) {
    float y=c.b0*x+s.z1;
    s.z1=c.b1*x-c.a1*y+s.z2;s.z2=c.b2*x-c.a2*y;return y;
}
struct SVF {float ic1=0,ic2=0;};
// TPT state variable lowpass, g=tan(pi*fc/fs), k=1/Q > 0.
inline float svf(float x,float g,float k,SVF& s) {
    const float a=1/(1+g*(g+k));
    const float v1=a*(s.ic1+g*(x-s.ic2));
    const float v2=s.ic2+g*v1;
    s.ic1=2*v1-s.ic1;s.ic2=2*v2-s.ic2;return v2;
}
// Four cascaded one-poles (linear, zero feedback ladder control).
inline float ladder4(float x,float a,float* state) {
    for(unsigned j=0;j<4;++j){state[j]+=a*(x-state[j]);x=state[j];}
    return x;
}
struct Mode {float c,r2,y1,y2,gain;};
inline float modal_aos(float x,Mode* m,std::size_t n) {
    float sum=0;
    for(std::size_t i=0;i<n;++i) {
        auto& a=m[i];const float y=a.c*a.y1-a.r2*a.y2+a.gain*x;
        a.y2=a.y1;a.y1=y;sum+=y;
    }
    return sum;
}
inline float modal_soa(float x,const float* c,const float* r2,float* y1,float* y2,const float* gain,std::size_t n) {
    float sum=0;
    for(std::size_t i=0;i<n;++i){
        const float y=c[i]*y1[i]-r2[i]*y2[i]+gain[i]*x;
        y2[i]=y1[i];y1[i]=y;sum+=y;
    }
    return sum;
}
// Phase modulation index in radians; use finite index |index| <= 3.
inline float pm_direct(uint32_t carrier,uint32_t mod,float index) {
    const float k=float(2*pi/phase_scale);
    return std::sin(k*float(carrier)+index*std::sin(k*float(mod)));
}
inline float pm_table(const float* t,uint32_t carrier,uint32_t mod,float index) {
    const int64_t offset=std::llround(double(index)*wave(t,mod)*(phase_scale/(2*pi)));
    return wave(t,carrier+uint32_t(offset));
}
// Contiguous FIR windows: input length n+taps-1, h[0] oldest.
template<class Dot> inline void fir(const float* x,const float* h,float* y,std::size_t n,std::size_t taps,Dot d) {
    for(std::size_t i=0;i<n;++i)y[i]=d(x+i,h,taps);
}
struct Complex {float re,im;};
// In-place forward radix-2 FFT; reject non powers of two. twiddle tables
// precomputed by caller (n/2 entries, exp(-2*pi*i*k/n)).
inline bool fft(Complex* z,std::size_t n,const Complex* tw) {
    if(!n||(n&(n-1)))return false;
    for(std::size_t i=1,j=0;i<n;++i){
        std::size_t bit=n>>1;
        for(;j&bit;bit>>=1)j^=bit;
        j^=bit;if(i<j)std::swap(z[i],z[j]);
    }
    for(std::size_t len=2;len<=n;len*=2){
        const std::size_t half=len/2;
        for(std::size_t i=0;i<n;i+=len)for(std::size_t j=0;j<half;++j){
            const Complex w=tw[j*(n/len)], b=z[i+j+half], a=z[i+j];
            const float r=w.re*b.re-w.im*b.im, im=w.re*b.im+w.im*b.re;
            z[i+j]={a.re+r,a.im+im};z[i+j+half]={a.re-r,a.im-im};
        }
        if(len==n)break;
    }
    return true;
}
inline void twiddles(Complex* tw,std::size_t n) {
    for(std::size_t k=0;k<n/2;++k){double a=-2*pi*double(k)/double(n);tw[k]={float(std::cos(a)),float(std::sin(a))};}
}
// One-sided real-FFT power centroid in bins, energy sum with DC/Nyquist
// undoubled. Only valid for the spectrum of a real input, n even.
struct Features {float energy,centroid_bin;};
inline Features spectral_features(const Complex* z,std::size_t n){
    float e=0,weighted=0;
    for(std::size_t k=0;k<=n/2;++k){
        float p=z[k].re*z[k].re+z[k].im*z[k].im;
        if(k&&k!=n/2)p*=2;
        e+=p;weighted+=float(k)*p;
    }
    return {e,e>0?weighted/e:0};
}
// Delay of d+u samples, 1 <= d, d+1 < cap, 0<=u<1; read before write.
inline float delay(float x,float* ring,std::size_t cap,std::size_t& pos,std::size_t d,float u) {
    const auto i=(pos+cap-d)%cap,j=(i+cap-1)%cap;
    const float y=ring[i]+u*(ring[j]-ring[i]);
    ring[pos]=x;pos=(pos+1)%cap;return y;
}
// Same delay, power-of-two capacity, bit-mask wrapping.
inline float delay_mask(float x,float* ring,std::size_t cap,std::size_t& pos,std::size_t d,float u) {
    const auto mask=cap-1,i=(pos-d)&mask,j=(i-1)&mask;
    const float y=ring[i]+u*(ring[j]-ring[i]);
    ring[pos]=x;pos=(pos+1)&mask;return y;
}
// Linear fractional sample interpolation, not an anti-aliasing resampler.
inline float interp(const float* x,std::size_t i,float u){return x[i]+u*(x[i+1]-x[i]);}
// FIR decimation by 2; caller provides anti-alias coefficients and history.
template<class Dot> inline void decimate2(const float* x,const float* h,float* y,std::size_t n,std::size_t taps,Dot d){
    for(std::size_t i=0;i<n;++i)y[i]=d(x+2*i,h,taps);
}
inline float envelope(float x,float attack,float release,float& state){
    const float m=std::fabs(x), a=m>state?attack:release;
    state+=a*(m-state);return state;
}
inline float compressor(float x,float env,float threshold,float ratio){
    const float gain=env>threshold?std::pow(threshold/env,1-1/ratio):1;
    return x*gain;
}
inline float softclip(float x){return x/(1+std::fabs(x));}
inline float rational_tanh(float x){
    x=std::max(-3.0f,std::min(3.0f,x));
    const float x2=x*x;return x*(27+x2)/(27+9*x2);
}
struct Particle{float x,y,vx,vy;};
inline void particles_aos(Particle* p,std::size_t n,float dt){
    for(std::size_t i=0;i<n;++i){p[i].x+=dt*p[i].vx;p[i].y+=dt*p[i].vy;}
}
inline void particles_soa(float* x,float* y,const float* vx,const float* vy,std::size_t n,float dt){
    for(std::size_t i=0;i<n;++i){x[i]+=dt*vx[i];y[i]+=dt*vy[i];}
}
// Conway B3/S23, zero exterior, distinct input/output, w,h >= 3.
inline void life(const uint8_t* in,uint8_t* out,int w,int h){
    for(int y=0;y<h;++y)for(int x=0;x<w;++x){
        unsigned s=0;
        for(int dy=-1;dy<=1;++dy)for(int dx=-1;dx<=1;++dx){
            int xx=x+dx,yy=y+dy;
            if((dx||dy)&&xx>=0&&xx<w&&yy>=0&&yy<h)s+=in[yy*w+xx];
        }
        out[y*w+x]=uint8_t(s==3||(s==2&&in[y*w+x]));
    }
}
// Interior stencil with boundary handled by same zero-exterior rule.
inline void life_interior(const uint8_t* in,uint8_t* out,int w,int h){
    for(int y=0;y<h;++y)for(int x=0;x<w;++x){
        int i=y*w+x;unsigned s=0;
        if(x>0&&x<w-1&&y>0&&y<h-1){
            s=in[i-w-1]+in[i-w]+in[i-w+1]+in[i-1]+in[i+1]+in[i+w-1]+in[i+w]+in[i+w+1];
        }else for(int dy=-1;dy<=1;++dy)for(int dx=-1;dx<=1;++dx){
            int xx=x+dx,yy=y+dy;
            if((dx||dy)&&xx>=0&&xx<w&&yy>=0&&yy<h)s+=in[yy*w+xx];
        }
        out[i]=uint8_t(s==3||(s==2&&in[i]));
    }
}
} // namespace s3lab
