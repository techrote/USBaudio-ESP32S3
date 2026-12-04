#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <vector>
namespace hac {
constexpr double pi=3.14159265358979323846;
constexpr size_t max_samples=4096, max_taps=1024;
using Q=std::int16_t;
using C=std::complex<float>;
inline Q saturate(std::int64_t x){return static_cast<Q>(std::clamp<std::int64_t>(x,-32768,32767));}
inline Q quant(std::int64_t a){return saturate(a>=0?(a+16384)/32768:-((-a+16384)/32768));}
// Input includes L-1 explicit history samples, in chronological order.
inline void fir(const Q* x,const Q* h,size_t n,size_t l,Q* y){
 for(size_t i=0;i<n;++i){std::int64_t a=0;for(size_t k=0;k<l;++k)a+=std::int64_t(x[i+l-1-k])*h[k];y[i]=quant(a);}
}
inline void fir_float(const Q* x,const Q* h,size_t n,size_t l,Q* y){
 for(size_t i=0;i<n;++i){float a=0;for(size_t k=0;k<l;++k)a+=float(x[i+l-1-k])*float(h[k])/32768.f;y[i]=saturate(std::llround(a));}
}
inline void fft(std::vector<C>& a,bool inverse=false){
 const size_t n=a.size();if(!n||n>max_samples||(n&(n-1)))throw std::invalid_argument("FFT length");
 for(size_t i=1,j=0;i<n;++i){size_t b=n>>1;for(;j&b;b>>=1)j^=b;j^=b;if(i<j)std::swap(a[i],a[j]);}
 for(size_t l=2;l<=n;l*=2){C w=std::polar(1.f,float((inverse?2:-2)*pi/l));for(size_t i=0;i<n;i+=l){C z(1);for(size_t j=0;j<l/2;++j){C u=a[i+j],v=a[i+j+l/2]*z;a[i+j]=u+v;a[i+j+l/2]=u-v;z*=w;}}}
 if(inverse)for(auto& v:a)v/=float(n);
}
// This simulator is single-owner, not a concurrent audio-callback API.
struct Identity{std::uint64_t session=0,generation=0,job=0,coeff=0;bool operator==(const Identity& b)const{return session==b.session&&generation==b.generation&&job==b.job&&coeff==b.coeff;}};
struct Slot{bool busy=false;Identity id{};std::uint64_t deadline=0;size_t samples=0;};
struct Worker{std::uint64_t session=0,generation=0,coeff=0,last_job=0;bool online=false;std::array<Slot,2> slots{};
 bool reconnect(std::uint64_t s,std::uint64_t g){if(!s||g<=generation)return false;session=s;generation=g;coeff=last_job=0;online=true;slots={};return true;}
 void disconnect(){online=false;slots={};coeff=0;}
 bool register_coeff(std::uint64_t c){if(!online||!c||c<=coeff)return false;for(auto& x:slots)if(x.busy)return false;coeff=c;return true;}
 bool submit(Identity id,size_t n,std::uint64_t now,std::uint64_t deadline){if(!online||id.session!=session||id.generation!=generation||!coeff||id.coeff!=coeff||id.job<=last_job||!n||n>max_samples||deadline<=now)return false;for(auto& x:slots)if(!x.busy){x={true,id,deadline,n};last_job=id.job;return true;}return false;}
 bool accept(Identity id,size_t n,std::uint64_t now){if(!online)return false;for(auto& x:slots)if(x.busy&&x.id==id){if(now>=x.deadline){x.busy=false;return false;}if(n!=x.samples)return false;x.busy=false;return true;}return false;}
 size_t expire(std::uint64_t now){size_t n=0;for(auto& x:slots)if(x.busy&&now>=x.deadline){x.busy=false;++n;}return n;}
 bool cancel(Identity id){for(auto& x:slots)if(x.busy&&x.id==id){x.busy=false;return true;}return false;}
};
// Timing in microseconds. Effective payload goodput excludes USB protocol overhead.
struct Transport{size_t limit,request_overhead,response_overhead;double goodput_Bps,turn_us;double cost(size_t samples)const{const auto jobs=(samples+limit-1)/limit;return jobs*turn_us+1e6*(4.0*samples+jobs*(request_overhead+response_overhead))/goodput_Bps;}};
inline bool offload(double local,double remote,double transport,double queue,double deadline){return remote+transport+queue<local&&remote+transport+queue<deadline;}
}
