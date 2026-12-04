#pragma once
#include <cstdint>
#include <fstream>
#include <string>
#include <vector>
inline bool write_wav(const std::string& path,const std::vector<int16_t>& pcm){
 if(pcm.size()%2||pcm.size()>0x7fffffe0u)return false;
 std::ofstream f(path,std::ios::binary);
 auto u16=[&](uint16_t x){f.put(char(x&255));f.put(char(x>>8));};
 auto u32=[&](uint32_t x){u16(uint16_t(x));u16(uint16_t(x>>16));};
 f.write("RIFF",4);u32(uint32_t(36+2*pcm.size()));f.write("WAVEfmt ",8);u32(16);
 u16(1);u16(2);u32(48000);u32(192000);u16(4);u16(16);
 f.write("data",4);u32(uint32_t(2*pcm.size()));
 for(int16_t x:pcm)u16(uint16_t(x));
 f.close();return bool(f);
}
