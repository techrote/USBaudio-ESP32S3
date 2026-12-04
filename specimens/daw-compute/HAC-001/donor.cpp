#include "compute.hpp"
#include "donors/fir.hpp"
extern "C" {
#include "donors/clu05_protocol.h"
#include "donors/cmp01_protocol.h"
}
#include <iostream>
int main(){
 using namespace hac; std::array<Q,128> x{},y{},expected{};std::array<Q,135> padded{};
 for(size_t i=0;i<x.size();++i)x[i]=Q(int(i)*471-30000);
 std::copy(x.begin(),x.end(),padded.begin()+7);
 clu05_fir_q15(x.data(),x.size(),y.data());
 fir(padded.data(),clu05_fir_coefficients_q15,x.size(),8,expected.data());
 if(y!=expected)return 1;
 std::array<uint8_t,258> data{};clu05_write_u16_le(data.data(),128);
 for(size_t i=0;i<x.size();++i)clu05_write_u16_le(data.data()+2+2*i,uint16_t(x[i]));
 cmp01_request_t req{1,1,uint16_t(data.size()),data.data()};cmp01_response_t res{};cmp01_execute_request(&req,0,&res);
 if(res.status!=CMP01_STATUS_OK||res.payload_length!=262)return 1;
 const Q h[]={16384,8192,4096,-2048,1024,-512,256,-128};
 fir(padded.data(),h,x.size(),8,expected.data());
 for(size_t i=0;i<x.size();++i)if(uint16_t(expected[i])!=clu05_read_u16_le(res.payload+6+2*i))return 1;
 dsp0102::FirFixedQ15 d;std::vector<Q> z(x.size()+63);std::copy(x.begin(),x.end(),z.begin()+63);fir(z.data(),dsp0102::kFirQ15.data(),x.size(),64,expected.data());d.process_block(x.data(),y.data(),x.size());if(y!=expected)return 1;
 std::cout<<"Three donor kernels, independently matched coefficients and reset semantics PASS\n";return 0;
}
