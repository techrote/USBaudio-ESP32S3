#pragma once
#include "graph.hpp"
#include <array>
#include <istream>
#include <ostream>
#include <string>
namespace instrument {
struct Setup { int engine=0,patch=0,gain=75,mod=0,trim=1;std::array<int,fx_count> fx{}; };
inline bool valid_setup(const Setup&s){
 if(s.engine<0||s.engine>=int(engine_count)||s.patch<0||unsigned(s.patch)>=Graph::info(unsigned(s.engine)).presets||
 s.gain<0||s.gain>100||s.mod<0||s.mod>127||s.trim<1||s.trim>8)return false;
 for(auto x:s.fx)if(x<0||x>3)return false;
 return true;
}
inline bool write_setup(std::ostream& o,const Setup&s){
 if(!valid_setup(s))return false;
 o<<"USB-INSTRUMENT-PATCH-1\n"<<s.engine<<' '<<s.patch<<' '<<s.gain<<' '<<s.mod<<' '<<s.trim;
 for(auto x:s.fx)o<<' '<<x;
 o<<'\n';return bool(o);
}
inline bool read_setup(std::istream&i,Setup&out){
 std::string tag;Setup s;
 if(!(i>>tag)||tag!="USB-INSTRUMENT-PATCH-1"||!(i>>s.engine>>s.patch>>s.gain>>s.mod>>s.trim))return false;
 for(auto&x:s.fx)if(!(i>>x))return false;
 i>>std::ws;if(!i.eof()||!valid_setup(s))return false;
 out=s;return true;
}
}
