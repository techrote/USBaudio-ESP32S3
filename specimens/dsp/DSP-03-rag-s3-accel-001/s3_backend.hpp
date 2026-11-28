#pragma once
#include "kernels.hpp"
#ifdef ESP_PLATFORM
#include "sdkconfig.h"
#include "dsps_dotprod.h"
#include "dsps_biquad.h"
#include "dsps_fft2r.h"
#if !CONFIG_IDF_TARGET_ESP32S3
#error This specimen requires ESP32-S3
#endif
namespace s3lab {
// Explicit symbol, never silently substitute a slower path. Caller can
// distinguish ineligible windows (including ordinary sliding FIR offsets).
inline bool aes3_eligible(const float* a,const float* b,std::size_t n){
    return a&&b&&n>0&&n<=2147483647u&&n%4==0&&
        ((reinterpret_cast<uintptr_t>(a)|reinterpret_cast<uintptr_t>(b))&15u)==0;
}
inline bool aes3_dot(const float* a,const float* b,std::size_t n,float& result){
    if(!aes3_eligible(a,b,n))return false;
    return dsps_dotprod_f32_aes3(a,b,&result,int(n))==ESP_OK;
}
// Pinned AES3 implementation preloads one input beyond the final sample.
// Require a readable extra float and disjoint input/output.
inline bool aes3_biquad(const float* x,std::size_t capacity,float* y,std::size_t n,float* coeff,float* state){
    if(!x||!y||!coeff||!state||!n||n>=capacity||n>2147483647u)return false;
    // Require disjoint readable input (including preload) and output ranges.
    const auto in=reinterpret_cast<uintptr_t>(x),out=reinterpret_cast<uintptr_t>(y);
    if(n>SIZE_MAX/sizeof(float)-1)return false;
    const auto in_bytes=(n+1)*sizeof(float),out_bytes=n*sizeof(float);
    if((in<=out&&out-in<in_bytes)||(out<in&&in-out<out_bytes))return false;
    return dsps_biquad_f32_aes3(x,y,int(n),coeff,state)==ESP_OK;
}
// Caller owns a separate interleaved float array (no struct aliasing),
// initializes vendor FFT table once, and serializes access to its global state.
inline bool aes3_fft(float* x,std::size_t n,std::size_t table_capacity){
    if(!x||n<16||n>table_capacity||(n&(n-1))||(reinterpret_cast<uintptr_t>(x)&15u))return false;
    if(!dsps_fft2r_initialized||dsps_fft_w_table_size<int(n))return false;
    return dsps_fft2r_fc32_aes3(x,int(n))==ESP_OK&&dsps_bit_rev_fc32_ansi(x,int(n))==ESP_OK;
}
}
#endif
