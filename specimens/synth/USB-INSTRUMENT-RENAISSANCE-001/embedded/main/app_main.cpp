#include "selected_graph.hpp"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <array>
#include <algorithm>
#include <cstdint>
namespace {
constexpr char tag[]="selected-instrument";
}
extern "C" void app_main(){
 // Diagnostic-only finite native render, never initializes USB, radio, I2S or PSRAM.
 // This executes only if explicitly installed and booted later; build is not execution.
 using namespace selected_graph;
 std::array<int16_t,max_frames*2> pcm{};
 unsigned long long witness=0;
 uint64_t epoch=0;
 for(unsigned preset=0;preset<presets();++preset)for(unsigned n:{48u,96u,192u})for(bool wet:{false,true}){
   if(!start(++epoch,preset,true))return;
   if(wet){effect(epoch,0,true,0);effect(epoch,1,true,0);}
   for(unsigned i=0;i<6;++i)midi(epoch,0x90,uint8_t(48+2*i),100);
   int64_t max_us=0;unsigned misses=0;
   for(unsigned block=0;block<512;++block){
     auto start_us=esp_timer_get_time();
     if(!render(epoch,nullptr,pcm.data(),n))return;
     auto elapsed=esp_timer_get_time()-start_us;
     max_us=std::max(max_us,elapsed);misses+=elapsed>int64_t(n*1000/48);
     for(unsigned j=0;j<2*n;++j)witness+=uint64_t(int64_t(pcm[j])*pcm[j]);
     // Bound CPU occupation in this diagnostic; timing excludes task delay.
     if(block%16==15)vTaskDelay(1);
   }
   auto d=stats();
   ESP_LOGI(tag,"preset=%u frames=%u wet=%u max_us=%lld misses=%u invalid=%llu clips=%llu state=%u",preset,n,unsigned(wet),(long long)max_us,misses,(unsigned long long)d.invalid,(unsigned long long)d.clipped,unsigned(state_bytes()));
   stop(epoch);
 }
 ESP_LOGI(tag,"finite render complete witness=%llu; USB absent, no transport qualification",witness);
}
