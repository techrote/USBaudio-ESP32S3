#include "kernels.hpp"
#include "s3_backend.hpp"
#include <cstdio>
#include <cstring>
#include <limits>
#ifdef ESP_PLATFORM
#include "esp_timer.h"
#include "esp_cpu.h"
#include "esp_system.h"
#include "esp_heap_caps.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#else
#include <chrono>
#endif
using namespace s3lab;
namespace {
constexpr unsigned N=512,T=64,V=32,W=64,H=48;
alignas(16) float a[2*N+T],b[N],h[T],out[N],alt[N],tab[table_n],ring[1024],ring2[1024];
alignas(16) int16_t aq[N],bq[N],qt[table_n];
alignas(16) Complex z[N],tw[N/2];
#ifdef ESP_PLATFORM
alignas(16) float ez[2*N],ew[N];
#endif
alignas(16) Mode modes[V];
alignas(16) float mc[V],mr[V],my1[V],my2[V],mg[V];
alignas(16) Particle p[N];
alignas(16) float px[N],py[N],vx[N],vy[N];
alignas(16) uint8_t grid[W*H],next[W*H],other[W*H];
volatile float witness;
unsigned checks=0,failures=0;
uint32_t rng=23063;
float random_signal(){
    rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;
    return float(int32_t(rng&65535)-32768)/65536;
}
void init(){
    for(auto& x:a)x=random_signal();
    for(auto& x:b)x=random_signal();
    for(unsigned i=0;i<N;++i){aq[i]=q15(a[i]);bq[i]=q15(b[i]);}
    for(auto& x:grid)x=uint8_t(random_signal()>0.2f);
    make_tables(tab,qt);
}
void gate(const char* id,bool pass,double metric=0,double limit=0){
    ++checks;if(!pass)++failures;
    std::printf("CHECK,%s,%s,%.12g,%.12g\n",id,pass?"PASS":"FAIL",metric,limit);
}
struct Stats{
    double max=0,sq=0,ref=0,bias=0;unsigned n=0;
    void add(double x,double y){
        double e=x-y;
        max=std::max(max,std::isfinite(e)?std::fabs(e):std::numeric_limits<double>::infinity());
        sq+=e*e;ref+=y*y;bias+=e;++n;
    }
    void report(const char* id,double tol){
        gate(id,std::isfinite(max)&&max<=tol,max,tol);
        std::printf("QUALITY,%s,%u,%.12g,%.12g,%.12g,%.12g\n",id,n,max,std::sqrt(sq/n),bias/n,sq>0?10*std::log10(ref/sq):std::numeric_limits<double>::infinity());
    }
};
double oracle_dot(const float* x,const float* y,unsigned n){
    long double s=0;
    for(unsigned i=0;i<n;++i)s+=static_cast<long double>(x[i])*y[i];
    return double(s);
}
void reset_modes(){
    for(unsigned i=0;i<V;++i){
        double r=0.96+0.001*i;
        mc[i]=float(2*r*std::cos(0.08+0.07*i));mr[i]=float(r*r);mg[i]=0.005f;
        my1[i]=my2[i]=0;modes[i]={mc[i],mr[i],0,0,mg[i]};
    }
}
void reset_particles(){
    for(unsigned i=0;i<N;++i){
        px[i]=a[i];py[i]=b[i];vx[i]=a[i+1];vy[i]=b[(i+1)%N];
        p[i]={px[i],py[i],vx[i],vy[i]};
    }
}
void lowpass_taps(){
    double sum=0;
    for(unsigned i=0;i<T;++i){
        double k=double(i)-(T-1)*0.5;
        h[i]=float(std::sin(0.4*pi*k)/(pi*k)*(0.54-0.46*std::cos(2*pi*i/(T-1))));sum+=h[i];
    }
    for(unsigned i=0;i<T;++i)h[i]=float(h[i]/sum);
}
void numerical(){
    Stats d,d4,q,osc,oq,pm,pm0;
    for(unsigned n:{1u,3u,4u,31u,32u,64u,127u,128u,256u,512u}){
        const double ref=oracle_dot(a,b,n);
        d.add(dot(a,b,n),ref);d4.add(dot4(a,b,n),ref);
        double qr=0;for(unsigned i=0;i<n;++i)qr+=double(aq[i])/32768*(double(bq[i])/32768);
        q.add(double(dot_q15(aq,bq,n))/1073741824.0,qr);
    }
    d.report("dot_float",2e-5);d4.report("dot_unroll4",2e-5);q.report("dot_q15_quantized_inputs",0);
    const int16_t minq[]={-32768,-32768};
    gate("q15_fullscale",dot_q15(minq,minq,2)==2147483648LL);
    gate("q15_limits",q15(1)==32767&&q15(-1)==-32768);
#ifdef ESP_PLATFORM
    Stats opt;for(unsigned n:{32u,64u,128u,256u,512u}){
        float x=0;bool ok=aes3_dot(a,b,n,x);
        gate("aes3_aligned_dispatch",ok);opt.add(ok?x:std::numeric_limits<double>::infinity(),oracle_dot(a,b,n));
    }
    opt.report("aes3_dot",2e-5);
    float x=17;gate("aes3_refuse_misaligned_or_tail",!aes3_dot(a+1,b,32,x)&&!aes3_dot(a,b,31,x)&&!aes3_dot(a,b,0,x)&&x==17);
#endif
    const uint32_t step=39370534,ms=192837465;
    uint32_t phase=0xfffffff0,phaseq=phase,carrier=phase,mod=123;
    bool wrap_ok=true;
    for(unsigned j=0;j<48000;j+=N){
        const unsigned count=std::min(N,48000-j);uint32_t start=phase;
        oscillator(out,count,tab,phase,step);oscillator_q15(alt,count,qt,phaseq,step);
        for(unsigned i=0;i<count;++i){
            const double r=std::sin(2*pi*double(start)/phase_scale);
            osc.add(out[i],r);oq.add(alt[i],r);start+=step;
            const double c=2*pi*double(carrier)/phase_scale,m=2*pi*double(mod)/phase_scale;
            double ref=std::sin(c+double(2.3f)*std::sin(m));
            pm.add(pm_table(tab,carrier,mod,2.3f),ref);pm0.add(pm_direct(carrier,mod,2.3f),ref);
            carrier+=step;mod+=ms;
        }
        wrap_ok=wrap_ok&&phase==phaseq&&phase==start;
#ifdef ESP_PLATFORM
        if(j%(N*8)==0)vTaskDelay(1);
#endif
    }
    gate("phase_wrap_and_block_state",wrap_ok);
    osc.report("osc_float_linear",6e-6);oq.report("osc_q15_linear",5e-5);pm.report("pm_table",2e-5);pm0.report("pm_direct_float",3e-6);
    Biquad c{0.06745527f,0.13491055f,0.06745527f,-1.1429805f,0.4128016f};
    DF1 df;DF2 d2;TDF2 td;Stats f1,f2,fd2,sv,lad;
    double hx[2]={},hy[2]={},s1=0,s2=0,ls[4]={};SVF ss;float lf[4]={};
    const float g=0.21f,k=1.1f,alpha=0.19f;
    for(unsigned i=0;i<48000;++i){
        float x=i==0?1.0f:(i<1024?a[i%N]:0.0f);
        double ref=c.b0*double(x)+c.b1*hx[0]+c.b2*hx[1]-c.a1*hy[0]-c.a2*hy[1];
        hx[1]=hx[0];hx[0]=x;hy[1]=hy[0];hy[0]=ref;
        fd2.add(biquad_df2(x,c,d2),ref);f1.add(biquad_df1(x,c,df),ref);f2.add(biquad_tdf2(x,c,td),ref);
        double v=(s1+double(g)*(x-s2))/(1+double(g)*k+double(g)*g),low=s2+g*v;
        s1=2*v-s1;s2=2*low-s2;sv.add(svf(x,g,k,ss),low);
        double l=x;for(double& state:ls){state=(1-double(alpha))*state+alpha*l;l=state;}
        lad.add(ladder4(x,alpha,lf),l);
    }
    fd2.report("biquad_df2",2e-6);f1.report("biquad_df1",2e-6);f2.report("biquad_tdf2",2e-6);sv.report("svf_tpt",2e-6);lad.report("ladder_linear_control",2e-6);
#ifdef ESP_PLATFORM
    float coeff[]={c.b0,c.b1,c.b2,c.a1,c.a2},state2[2]={};
    Stats bqa;DF2 bqref;
    for(unsigned j=0;j<8;++j){
        bool ok=aes3_biquad(a,2*N+T,out,N,coeff,state2);
        gate("aes3_biquad_dispatch",ok);
        for(unsigned i=0;i<N;++i)bqa.add(ok?out[i]:std::numeric_limits<double>::infinity(),biquad_df2(a[i],c,bqref));
    }
    bqa.report("aes3_biquad_vs_df2",3e-6);
    gate("aes3_biquad_refuse_unpadded",!aes3_biquad(a,N,out,N,coeff,state2));
    gate("aes3_biquad_refuse_overlap",!aes3_biquad(a,2*N+T,a+1,N,coeff,state2));
    gate("aes3_dot_refuse_null",!aes3_dot(nullptr,b,32,x)&&!aes3_dot(a,nullptr,32,x));
    gate("aes3_fft_init",dsps_fft2r_init_fc32(ew,N)==ESP_OK);
#endif
    reset_modes();double m1[V]={},m2[V]={};Stats ma,ms2;
    for(unsigned i=0;i<8192;++i){
        float x=i<1024?a[i%N]:0;double ref=0;
        for(unsigned j=0;j<V;++j){double t=mc[j]*m1[j]-mr[j]*m2[j]+mg[j]*double(x);m2[j]=m1[j];m1[j]=t;ref+=t;}
        ma.add(modal_aos(x,modes,V),ref);ms2.add(modal_soa(x,mc,mr,my1,my2,mg,V),ref);
    }
    ma.report("modal_aos",2e-5);ms2.report("modal_soa",2e-5);
    lowpass_taps();fir(a,h,out,N,T,dot);fir(a,h,alt,N,T,dot4);
    Stats fs,fu,dec;for(unsigned i=0;i<N;++i){double r=oracle_dot(a+i,h,T);fs.add(out[i],r);fu.add(alt[i],r);}
    fs.report("fir_scalar",2e-6);fu.report("fir_unroll",2e-6);
    decimate2(a,h,out,N,T,dot4);for(unsigned i=0;i<N;++i)dec.add(out[i],oracle_dot(a+2*i,h,T));dec.report("fir_decimate2",2e-6);
    double dc=0,stop=0;for(unsigned i=0;i<T;++i){dc+=h[i];stop+=h[i]*(i%2?-1:1);}
    gate("decimator_dc",std::fabs(dc-1)<=1e-6,std::fabs(dc-1),1e-6);
    gate("decimator_nyquist",std::fabs(stop)<=1e-6,std::fabs(stop),1e-6);
    for(unsigned n:{32u,64u,128u,256u,512u}){
        twiddles(tw,n);for(unsigned i=0;i<n;++i)z[i]={a[i],a[i+N]};
        gate("fft_accept_power2",fft(z,n,tw));Stats ff;
#ifdef ESP_PLATFORM
        for(unsigned i=0;i<n;++i){ez[2*i]=a[i];ez[2*i+1]=a[i+N];}
        const bool opt_ok=aes3_fft(ez,n,N);gate("aes3_fft_dispatch",opt_ok);Stats eff;
#endif
        for(unsigned j=0;j<n;++j){
            long double re=0,im=0;
            for(unsigned i=0;i<n;++i){
                double ang=-2*pi*double(i)*j/n,co=std::cos(ang),si=std::sin(ang);
                re+=a[i]*co-a[i+N]*si;im+=a[i]*si+a[i+N]*co;
            }
            ff.add(z[j].re,double(re));ff.add(z[j].im,double(im));
#ifdef ESP_PLATFORM
            eff.add(opt_ok?ez[2*j]:std::numeric_limits<double>::infinity(),double(re));
            eff.add(opt_ok?ez[2*j+1]:std::numeric_limits<double>::infinity(),double(im));
#endif
#ifdef ESP_PLATFORM
            if(j%32==0)vTaskDelay(1);
#endif
        }
        ff.report("fft_vs_direct_dft",1e-4);
#ifdef ESP_PLATFORM
        eff.report("aes3_fft_vs_direct_dft",1e-4);
#endif
    }
    twiddles(tw,N);
    for(unsigned i=0;i<N;++i)z[i]={float(0.5*std::cos(2*pi*17*i/N)),0};
    fft(z,N,tw);auto feat=spectral_features(z,N);
    gate("spectral_centroid_bin",std::fabs(feat.centroid_bin-17)<=1e-4,std::fabs(feat.centroid_bin-17),1e-4);
    gate("spectral_parseval",std::fabs(feat.energy/(N*N)-0.125)<=1e-6,std::fabs(feat.energy/(N*N)-0.125),1e-6);
    gate("fft_refuse_invalid_length",!fft(z,0,tw)&&!fft(z,63,tw));
    std::fill_n(ring,1024,0);std::fill_n(ring2,1024,0);std::size_t pos=0,pos2=0;Stats dl,dm,ip;
    for(unsigned i=0;i<8192;++i){
        float x=a[i%N];const double r=i<17?0:0.63*double(a[(i-17)%N])+(i>=18?0.37*double(a[(i-18)%N]):0);
        dl.add(delay(x,ring,1024,pos,17,0.37f),r);dm.add(delay_mask(x,ring2,1024,pos2,17,0.37f),r);
        unsigned j=i%(N-1);ip.add(interp(a,j,0.31f),0.69*double(a[j])+0.31*double(a[j+1]));
    }
    dl.report("fractional_delay_modulo",1e-7);dm.report("fractional_delay_mask",1e-7);ip.report("linear_interp",1e-7);
    float state=0;double er=0;Stats en,co,sc,rt;
    for(unsigned i=0;i<8192;++i){
        float x=a[i%N];double mag=std::fabs(double(x)),coeff=mag>er?0.23:0.02;
        er=(1-coeff)*er+coeff*mag;
        float e=envelope(x,0.23f,0.02f,state);en.add(e,er);
        co.add(compressor(x,e,0.2f,4),x*(er>0.2?std::pow(0.2/er,0.75):1));
        float v=x*12;sc.add(softclip(v),double(v)/(1+std::fabs(double(v))));
        rt.add(rational_tanh(v),std::tanh(double(v)));
    }
    en.report("envelope",1e-6);co.report("compressor",1e-6);sc.report("softclip",1e-7);rt.report("rational_tanh_approx",0.025);
    reset_particles();particles_aos(p,N,0.01f);particles_soa(px,py,vx,vy,N,0.01f);
    Stats pa,ps;for(unsigned i=0;i<N;++i){
        double x=a[i]+0.01*double(vx[i]),y=b[i]+0.01*double(vy[i]);
        pa.add(p[i].x,x);pa.add(p[i].y,y);ps.add(px[i],x);ps.add(py[i],y);
    }
    pa.report("particle_aos",1e-7);ps.report("particle_soa",1e-7);
    life(grid,next,W,H);life_interior(grid,other,W,H);
    gate("life_seeded_equivalence",std::memcmp(next,other,sizeof next)==0);
    uint8_t blinker[25]={},expected[25]={},actual[25]={};
    blinker[11]=blinker[12]=blinker[13]=1;expected[7]=expected[12]=expected[17]=1;
    life_interior(blinker,actual,5,5);gate("life_blinker",std::memcmp(expected,actual,25)==0);
}
uint64_t now_ns(){
#ifdef ESP_PLATFORM
    return uint64_t(esp_timer_get_time())*1000;
#else
    return uint64_t(std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
#endif
}
template<class F> void bench(const char* id,unsigned n,unsigned units,F fn){
    constexpr unsigned reps=101;uint64_t ts[reps];
#ifdef ESP_PLATFORM
    uint32_t cs[reps];
#endif
    for(unsigned i=0;i<8;++i){witness=fn();asm volatile("" ::: "memory");}
    for(unsigned i=0;i<reps;++i){
        asm volatile("" ::: "memory");
        uint64_t t=now_ns();
#ifdef ESP_PLATFORM
        uint32_t c0=esp_cpu_get_cycle_count();
#endif
        witness=fn();asm volatile("" ::: "memory");
#ifdef ESP_PLATFORM
        cs[i]=uint32_t(esp_cpu_get_cycle_count()-c0);
#endif
        ts[i]=now_ns()-t;
    }
    // Emit paired unsorted readings after the measurement loop; serial I/O is excluded.
    for(unsigned i=0;i<reps;++i){
#ifdef ESP_PLATFORM
        std::printf("RAW,%s,%u,%u,%u,%llu,%llu\n",id,n,units,i,(unsigned long long)ts[i],(unsigned long long)cs[i]);
#else
        std::printf("RAW,%s,%u,%u,%u,%llu,NA\n",id,n,units,i,(unsigned long long)ts[i]);
#endif
    }
    std::sort(ts,ts+reps);
    std::printf("BENCH,%s,%u,%u,%u,%llu,%llu,%llu,%llu\n",id,n,units,reps,(unsigned long long)ts[50],(unsigned long long)ts[95],(unsigned long long)ts[99],(unsigned long long)ts[100]);
#ifdef ESP_PLATFORM
    std::sort(cs,cs+reps);
    std::printf("CYCLES,%s,%u,%u,%u,%u,%u,%u,%u\n",id,n,units,reps,unsigned(cs[50]),unsigned(cs[95]),unsigned(cs[99]),unsigned(cs[100]));
    vTaskDelay(1);
#endif
}
#ifdef ESP_PLATFORM
void memory_bench(){
    // Matched aligned allocation, combined working set = 2*n*sizeof(float).
    for(unsigned n:{512u,2048u,8192u,32768u}){
        for(bool external:{false,true}){
            uint32_t caps=MALLOC_CAP_8BIT|(external?MALLOC_CAP_SPIRAM:MALLOC_CAP_INTERNAL);
            float* x=static_cast<float*>(heap_caps_aligned_alloc(16,n*sizeof(float),caps));
            float* y=static_cast<float*>(heap_caps_aligned_alloc(16,n*sizeof(float),caps));
            if(!x||!y){
                std::printf("SKIP,memory_%s,%u,allocation_unavailable\n",external?"psram":"internal",n);
                heap_caps_free(x);heap_caps_free(y);continue;
            }
            for(unsigned i=0;i<n;++i){x[i]=a[i%N];y[i]=b[i%N];}
            const double ref=oracle_dot(x,y,n);
            float opt=0;bool ok=aes3_dot(x,y,n,opt);
            // Error bound is conservative, grows with term count; report actual error.
            double tol=1e-6*n;
            if(!ok||!std::isfinite(opt)||std::fabs(opt-ref)>tol||std::fabs(dot(x,y,n)-ref)>tol){
                std::printf("MEMORY_FAIL,%s,%u,%.12g,%.12g\n",external?"psram":"internal",n,ref,double(opt));
                gate("memory_dot_numeric",false);
            }else{
                gate("memory_dot_numeric",true);
                bench(external?"memory_psram_dot":"memory_internal_dot",n,n,[&]{return dot(x,y,n);});
                bench(external?"memory_psram_aes3":"memory_internal_aes3",n,n,[&]{float v=0;return aes3_dot(x,y,n,v)?v:std::numeric_limits<float>::quiet_NaN();});
            }
            heap_caps_free(x);heap_caps_free(y);
        }
    }
}
#endif
void benchmark(){
    bench("observer_empty",0,0,[]{return 0.0f;});
    // Reinitialize to the exact deterministic input, independent of FIR tests.
    rng=23063;init();lowpass_taps();
    for(unsigned n:{32u,64u,128u,256u,512u}){
        bench("dot_f32",n,n,[&]{return dot(a,b,n);});
        bench("dot4_f32",n,n,[&]{return dot4(a,b,n);});
        bench("dot_q15_q30_i64",n,n,[&]{return float(dot_q15(aq,bq,n))/1073741824.0f;});
#ifdef ESP_PLATFORM
        if(aes3_eligible(a,b,n))bench("dot_f32_aes3",n,n,[&]{float x=0;if(!aes3_dot(a,b,n,x))return std::numeric_limits<float>::quiet_NaN();return x;});
#endif
        bench("osc_float",n,n,[&]{uint32_t ph=0;oscillator(out,n,tab,ph,39370534);return out[n-1];});
        bench("osc_q15",n,n,[&]{uint32_t ph=0;oscillator_q15(out,n,qt,ph,39370534);return out[n-1];});
        bench("pm_direct",n,n,[&]{for(unsigned i=0;i<n;++i)out[i]=pm_direct(i*39370534u,i*192837465u,2.3f);return out[n-1];});
        bench("pm_table",n,n,[&]{for(unsigned i=0;i<n;++i)out[i]=pm_table(tab,i*39370534u,i*192837465u,2.3f);return out[n-1];});
        Biquad c{0.06745527f,0.13491055f,0.06745527f,-1.1429805f,0.4128016f};
        bench("biquad_df1_reset",n,n,[&]{DF1 s;for(unsigned i=0;i<n;++i)out[i]=biquad_df1(a[i],c,s);return out[n-1];});
        bench("biquad_df2_reset",n,n,[&]{DF2 s;for(unsigned i=0;i<n;++i)out[i]=biquad_df2(a[i],c,s);return out[n-1];});
#ifdef ESP_PLATFORM
        float coeff[]={c.b0,c.b1,c.b2,c.a1,c.a2};
        bench("biquad_df2_aes3_reset",n,n,[&]{float s[2]={};return aes3_biquad(a,2*N+T,out,n,coeff,s)?out[n-1]:std::numeric_limits<float>::quiet_NaN();});
#endif
        bench("biquad_tdf2_reset",n,n,[&]{TDF2 s;for(unsigned i=0;i<n;++i)out[i]=biquad_tdf2(a[i],c,s);return out[n-1];});
        bench("svf_reset",n,n,[&]{SVF s;for(unsigned i=0;i<n;++i)out[i]=svf(a[i],0.21f,1.1f,s);return out[n-1];});
        bench("ladder4_reset",n,n*4,[&]{float s[4]={};for(unsigned i=0;i<n;++i)out[i]=ladder4(a[i],0.19f,s);return out[n-1];});
        reset_modes();
        bench("modal_aos_32",n,n*V,[&]{for(unsigned i=0;i<n;++i)out[i]=modal_aos(a[i],modes,V);return out[n-1];});
        reset_modes();
        bench("modal_soa_32",n,n*V,[&]{for(unsigned i=0;i<n;++i)out[i]=modal_soa(a[i],mc,mr,my1,my2,mg,V);return out[n-1];});
        bench("fir64",n,n*T,[&]{fir(a,h,out,n,T,dot);return out[n-1];});
        bench("fir64_unroll",n,n*T,[&]{fir(a,h,out,n,T,dot4);return out[n-1];});
        bench("decimate2_fir64",n,n*T,[&]{decimate2(a,h,out,n,T,dot4);return out[n-1];});
        twiddles(tw,n);
        bench("fft_including_input_copy",n,n,[&]{for(unsigned i=0;i<n;++i)z[i]={a[i],a[i+N]};fft(z,n,tw);return z[0].re;});
#ifdef ESP_PLATFORM
        bench("fft_aes3_including_input_copy_bitrev",n,n,[&]{for(unsigned i=0;i<n;++i){ez[2*i]=a[i];ez[2*i+1]=a[i+N];}return aes3_fft(ez,n,N)?ez[0]:std::numeric_limits<float>::quiet_NaN();});
#endif
        for(unsigned i=0;i<n;++i){z[i]={a[i],0};}
        fft(z,n,tw);
        bench("spectral_features",n,n/2+1,[&]{return spectral_features(z,n).centroid_bin;});
        std::fill_n(ring,1024,0);std::size_t pos=0;
        bench("delay_modulo_1024",n,n,[&]{for(unsigned i=0;i<n;++i)out[i]=delay(a[i],ring,1024,pos,17,0.37f);return out[n-1];});
        std::fill_n(ring2,1024,0);pos=0;
        bench("delay_mask_1024",n,n,[&]{for(unsigned i=0;i<n;++i)out[i]=delay_mask(a[i],ring2,1024,pos,17,0.37f);return out[n-1];});
        bench("envelope_compressor_reset",n,n,[&]{float s=0;for(unsigned i=0;i<n;++i)out[i]=compressor(a[i],envelope(a[i],0.23f,0.02f,s),0.2f,4);return out[n-1];});
        bench("tanh_libm",n,n,[&]{for(unsigned i=0;i<n;++i)out[i]=std::tanh(12*a[i]);return out[n-1];});
        bench("tanh_rational",n,n,[&]{for(unsigned i=0;i<n;++i)out[i]=rational_tanh(12*a[i]);return out[n-1];});
        reset_particles();
        bench("particle_aos",n,n,[&]{particles_aos(p,n,0.01f);return p[n-1].x;});
        reset_particles();
        bench("particle_soa",n,n,[&]{particles_soa(px,py,vx,vy,n,0.01f);return px[n-1];});
    }
    bench("life_scalar",W*H,W*H,[]{life(grid,next,W,H);return float(next[0]);});
    bench("life_interior",W*H,W*H,[]{life_interior(grid,other,W,H);return float(other[0]);});
#ifdef ESP_PLATFORM
    memory_bench();
#endif
}
int run(){
#ifdef ESP_PLATFORM
    std::printf("META,physical-target,esp32s3,%s,timer_ns_resolution,1000\n",esp_get_idf_version());
    std::printf("CORE,main_task,%d,configured_cpu_mhz,%d\n",int(xPortGetCoreID()),CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ);
    std::printf("HEAP,internal_free,%u,largest,%u,spiram_free,%u\n",unsigned(heap_caps_get_free_size(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)),unsigned(heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL|MALLOC_CAP_8BIT)),unsigned(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)));
#else
    std::puts("META,host-native,not-target,steady_clock_ns");
#endif
    std::puts("SCHEMA,CHECK,id,status,max_or_indicator,limit");
    std::puts("SCHEMA,QUALITY,id,count,max_abs,rmse,bias,signal_to_error_dB");
    std::puts("SCHEMA,RAW,id,block,work_units,repetition,elapsed_ns,cycles_or_NA");
    std::puts("SCHEMA,BENCH,id,block,work_units,reps,median_ns,p95_ns,p99_ns,max_ns");
#ifdef ESP_PLATFORM
    std::puts("SCHEMA,CYCLES,id,block,work_units,reps,median_cycles,p95_cycles,p99_cycles,max_cycles");
#endif
    init();numerical();
    if(!failures)benchmark();
    std::printf("SUMMARY,%u,%u\n",checks,failures);
    std::puts("END");return failures?1:0;
}
} // namespace
#ifdef ESP_PLATFORM
extern "C" void app_main(){if(run())std::puts("QUALIFICATION_FAILED");}
#else
int main(){return run();}
#endif
