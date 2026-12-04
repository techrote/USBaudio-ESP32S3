#include "compute.hpp"
#include <chrono>
#include <fstream>
#include <iostream>
#include <random>
#include <string>
using namespace hac;
void check(bool ok){if(!ok)throw std::runtime_error("qualification failure");}
std::vector<Q> signal(size_t n){std::vector<Q> x(n);std::mt19937 r(42);for(auto& v:x)v=static_cast<Q>(int(r()%65536)-32768);return x;}
std::vector<Q> coefficients(size_t l){std::vector<Q> h(l);for(size_t i=0;i<l;++i)h[i]=static_cast<Q>((i%2? -1:1)*int(24576/l));return h;}
void verify(){
 for(size_t l:{8,64,256,1024})for(size_t n:{1,17,48,64,127,128,255,256,1024,4096}){
  auto x=signal(n+l-1),h=coefficients(l);std::vector<Q> y(n),f(n),split(n);fir(x.data(),h.data(),n,l,y.data());fir_float(x.data(),h.data(),n,l,f.data());
  for(size_t i=0;i<n;++i){double a=0;for(size_t k=0;k<l;++k)a+=double(x[i+l-1-k])*h[k]/32768.;check(y[i]==saturate(std::llround(a)));check(std::abs(int(y[i])-f[i])<=1);}
  for(size_t i=0;i<n;i+=17){fir(x.data()+i,h.data(),std::min<size_t>(17,n-i),l,split.data()+i);}check(y==split);
 }
 Q x[]={32767,32767,-32768,-32768},h[]={32767,32767},y[3];fir(x,h,3,2,y);check(y[0]==32767&&y[2]==-32768);
 for(size_t n:{1,2,16,64,256,1024}){auto x=signal(n);std::vector<C>a(n);for(size_t i=0;i<n;++i)a[i]=float(x[i])/32768.f;auto orig=a;fft(a);for(size_t k=0;k<n;++k){std::complex<double> v{};for(size_t i=0;i<n;++i)v+=std::complex<double>(orig[i])*std::polar(1.,-2*pi*k*i/n);check(std::abs(std::complex<double>(a[k])-v)<0.005);}fft(a,true);for(size_t i=0;i<n;++i)check(std::abs(a[i]-orig[i])<0.0002);}
 Worker w,v;check(w.reconnect(1,1)&&v.reconnect(2,1));check(w.register_coeff(1)&&v.register_coeff(1));Identity a{1,1,1,1},b{1,1,2,1},c{1,1,3,1};check(w.submit(a,48,0,10));check(w.submit(b,48,0,20));check(!w.submit(c,48,0,30));check(!w.register_coeff(2));check(!w.accept(a,47,1));check(w.accept(a,48,2));check(!w.accept(a,48,3));check(w.submit(c,48,3,30));check(w.expire(20)==1);check(!w.accept(b,48,20));check(w.cancel(c));check(w.register_coeff(2));w.disconnect();check(!w.accept(c,48,21));check(w.reconnect(1,2)&&w.register_coeff(1));check(!w.submit(c,48,21,30));Identity d{1,2,std::numeric_limits<std::uint64_t>::max(),1};check(w.submit(d,1,21,30));check(!w.submit({1,2,0,1},1,21,30));check(w.reconnect(1,3));check(!w.accept(d,1,22));check(v.submit({2,1,1,1},48,0,10));check(v.accept({2,1,1,1},48,9));
 std::cout<<"FIR references, block continuity, saturation, FFT/DFT and worker lifecycle PASS\n";
}
int main(int argc,char** argv){try{verify();if(argc>1&&std::string(argv[1])=="--test")return 0;
 Transport bulk{256,24,32,800000,250},cdc{128,26,30,500000,500};
 std::cout<<"taps,samples,format,host_median_us,host_p99_us,bulk_v1_bytes_cost_us,cdc_v1_bytes_cost_us,block_us,assumed_s3_local_us,assumed_s3_remote_us,modeled_bulk_faster\n";
 volatile std::int64_t sink=0;
 for(size_t l:{8,64,256,1024})for(size_t n:{16,48,64,128,256,1024,4096}){
 auto x=signal(n+l-1),h=coefficients(l);std::vector<Q>y(n);for(int mode=0;mode<2;++mode){std::vector<double> times;for(int rep=0;rep<121;++rep){auto t=std::chrono::steady_clock::now();if(mode)fir_float(x.data(),h.data(),n,l,y.data());else fir(x.data(),h.data(),n,l,y.data());auto e=std::chrono::steady_clock::now();sink=sink+y[rep%n];if(rep>20)times.push_back(std::chrono::duration<double,std::micro>(e-t).count());}std::sort(times.begin(),times.end());double local=double(l*n)/20.,remote=double(l*n)/40.,deadline=1e6*n/48000.;std::cout<<l<<','<<n<<','<<(mode?"float32":"q15")<<','<<times[50]<<','<<times[98]<<','<<bulk.cost(n)<<','<<cdc.cost(n)<<','<<deadline<<','<<local<<','<<remote<<','<<offload(local,remote,bulk.cost(n),0,deadline)<<'\n';}}
 (void)sink;return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
