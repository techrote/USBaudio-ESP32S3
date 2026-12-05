#include "compute.hpp"
#include <iostream>
using namespace hac;
struct Node {
 Worker ledger; std::vector<Q> h;
 bool configure(std::uint64_t version,std::vector<Q> coefficients){if(coefficients.empty()||coefficients.size()>max_taps||!ledger.register_coeff(version))return false;h=std::move(coefficients);return true;}
 std::vector<Q> execute_fir(const Identity& id,const std::vector<Q>& x,size_t n){if(h.empty()||!n||n>max_samples||x.size()!=n+h.size()-1)throw std::invalid_argument("job shape");bool found=false;for(const auto& s:ledger.slots)if(s.busy&&s.id==id&&s.samples==n)found=true;if(!found)throw std::invalid_argument("job identity");std::vector<Q> y(n);fir(x.data(),h.data(),n,h.size(),y.data());return y;}
};
int main(){try{Node a,b;if(!a.ledger.reconnect(1,1)||!b.ledger.reconnect(2,1))return 1;std::vector<Q> h(512,32);if(!a.configure(1,h)||!b.configure(1,h))return 1;
 // Stereo convolution: independent channels, explicit history, resident coefficients.
 constexpr size_t n=256;std::vector<Q> x(n+h.size()-1),z(x.size());for(size_t i=0;i<x.size();++i){x[i]=Q(15000*std::sin(2*pi*440*i/48000));z[i]=Q(12000*std::sin(2*pi*660*i/48000));}Identity left{1,1,1,1},right{2,1,1,1};if(!a.ledger.submit(left,n,0,1000)||!b.ledger.submit(right,n,0,1000))return 1;auto l=a.execute_fir(left,x,n),r=b.execute_fir(right,z,n);if(!a.ledger.accept(left,n,500))return 1;bool fallback=!b.ledger.accept(right,n,1000);if(!fallback)return 1;fir(z.data(),h.data(),n,h.size(),r.data());for(size_t i=0;i<n;++i){double dl=0,dr=0;for(size_t k=0;k<h.size();++k){dl+=double(x[i+h.size()-1-k])*h[k]/32768.;dr+=double(z[i+h.size()-1-k])*h[k]/32768.;}if(l[i]!=saturate(std::llround(dl))||r[i]!=saturate(std::llround(dr)))return 1;}
 std::cout<<"stereo convolution: exact reference, second worker deadline fallback PASS\n";
 // Noncritical spectral visualization: worker produces spectrum, audio remains local.
 std::vector<C> spectrum(1024);for(size_t i=0;i<spectrum.size();++i)spectrum[i]=std::sin(2*pi*11*i/spectrum.size());fft(spectrum);size_t peak=1;for(size_t i=2;i<512;++i)if(std::abs(spectrum[i])>std::abs(spectrum[peak]))peak=i;if(peak!=11||std::abs(std::abs(spectrum[peak])-512)>0.05)return 1;std::cout<<"spectral visualization: peak bin "<<peak<<", magnitude "<<std::abs(spectrum[peak])<<" PASS\n";
 // Background modulation planning: compute immutable envelope for a future block.
 std::array<float,256> env{};double sum=0;for(size_t i=0;i<env.size();++i){env[i]=float(0.5-0.5*std::cos(2*pi*i/(env.size()-1)));sum+=env[i];}if(std::abs(sum-127.5)>0.001)return 1;double energy=0;for(size_t i=0;i<env.size();++i){double sample=env[i]*std::sin(2*pi*440*i/48000);energy+=sample*sample;}std::cout<<"block-ahead envelope: sum "<<sum<<", local output energy "<<energy<<" PASS\n";
 return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
