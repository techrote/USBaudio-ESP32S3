#include "compute.hpp"
#include "esp_timer.h"
#include <cstdio>
extern "C" void app_main(){
 using namespace hac;static Q input[4096+1023],coeff[1024],out[4096],ref[4096];
 for(size_t i=0;i<sizeof(input)/sizeof(input[0]);++i)input[i]=Q(int(i%1024)*63-32000);
 for(size_t l:{8,64,256,1024})for(size_t n:{48,128,256,1024}){
 for(size_t i=0;i<l;++i)coeff[i]=Q(24576/int(l));
 fir(input,coeff,n,l,ref);
 for(int rep=0;rep<101;++rep){auto t=esp_timer_get_time();fir(input,coeff,n,l,out);auto elapsed=esp_timer_get_time()-t;bool equal=std::equal(out,out+n,ref);std::printf("hac_target,q15,%u,%u,%d,%lld,%d\n",unsigned(l),unsigned(n),rep,(long long)elapsed,int(equal));}
 }
 // Local task-paced benchmark only: no USB role or device activation.
}
