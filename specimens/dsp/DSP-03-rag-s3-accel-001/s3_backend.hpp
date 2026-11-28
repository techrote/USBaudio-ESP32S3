#pragma once
#include "kernels.hpp"
#ifdef ESP_PLATFORM
#include "sdkconfig.h"
#include "dsps_dotprod.h"
#if !CONFIG_IDF_TARGET_ESP32S3
#error This specimen requires ESP32-S3
#endif
namespace s3lab {
// Explicit symbol, never silently substitute a slower path. Caller can
// distinguish ineligible windows (including ordinary sliding FIR offsets).
inline bool aes3_eligible(const float* a,const float* b,std::size_t n){
    return n>0&&n<=2147483647u&&n%4==0&&
        ((reinterpret_cast<uintptr_t>(a)|reinterpret_cast<uintptr_t>(b))&15u)==0;
}
inline bool aes3_dot(const float* a,const float* b,std::size_t n,float& result){
    if(!aes3_eligible(a,b,n))return false;
    return dsps_dotprod_f32_aes3(a,b,&result,int(n))==ESP_OK;
}
}
#endif
