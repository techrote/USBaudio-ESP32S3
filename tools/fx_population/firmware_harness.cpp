// Runs the actual specimen callback source against deliberately small HAL doubles.
// Verifies app adaptation only: no TinyUSB/RTOS timing or physical USB claim.
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "mock_hal.hpp"
#include FX_MAIN
extern "C" esp_err_t fx_identity_init(){return ESP_OK;}
extern "C" const uint32_t fx_usb_budget[8]={2,4312,2156,196,196,64,48000,4};
extern "C" bool fx_component_set_itf_cb(uint8_t,tusb_control_request_t const*){return true;}
extern "C" bool fx_component_set_itf_close_ep_cb(uint8_t,tusb_control_request_t const*){return true;}
static unsigned checks=0;
static void check(bool value,const char* name){
    ++checks;if(!value){std::fprintf(stderr,"FAIL %s\n",name);std::exit(1);}
}
static void alternate(unsigned itf,unsigned alt){
    tusb_control_request_t r{uint16_t(itf),uint16_t(alt)};
    if(alt)tud_audio_set_itf_cb(0,&r);else tud_audio_set_itf_close_ep_cb(0,&r);
}
static void command(uint8_t c,uint8_t value){
    uint8_t b[8]={c,value,0,0,0,0,0,0};
    tud_hid_set_report_cb(0,1,HID_REPORT_TYPE_FEATURE,b,8);
}
static bool zeros(const std::array<uint8_t,1920>& b){
    for(auto x:b) { if(x)return false; }
    return true;
}
int main(){
    app_main();tud_mount_cb();alternate(1,1);alternate(2,1);
    std::array<uint8_t,1920> src{},dest{};
    size_t read=0;
    for(size_t i=0;i<src.size();++i)src[i]=uint8_t(i*83+17);
    command(2,1); // exact bypass through the actual callback path at unity
    playback(src.data(),src.size(),nullptr);capture(dest.data(),dest.size(),&read,nullptr);
    check(read==dest.size()&&dest==src,"callback unity bypass preserves all frame bytes");
    capture(dest.data(),dest.size(),&read,nullptr);
    check(zeros(dest),"underflow is zero-filled, not stale audio");
    check(state.underflow_frames==480,"underflow counted as frames");
    mute_cb(1,nullptr);
    playback(src.data(),src.size(),nullptr);capture(dest.data(),dest.size(),&read,nullptr);
    check(zeros(dest),"standard UAC mute silences capture");
    mute_cb(0,nullptr);volume_cb(100,nullptr);
    playback(src.data(),src.size(),nullptr);capture(dest.data(),dest.size(),&read,nullptr);
    check(dest==src,"unmute restores exact unity bypass");
    command(2,0);
    for(unsigned i=0;i<90;++i){playback(src.data(),src.size(),nullptr);capture(dest.data(),dest.size(),&read,nullptr);}
    alternate(1,0);alternate(1,1);
    src.fill(0);playback(src.data(),src.size(),nullptr);capture(dest.data(),dest.size(),&read,nullptr);
    check(zeros(dest),"restart clears actual engine tail before new silence");
    src.fill(37);playback(src.data(),src.size(),nullptr);
    tud_suspend_cb(false);capture(dest.data(),dest.size(),&read,nullptr);
    check(zeros(dest),"suspended callback publishes silence");
    tud_resume_cb();src.fill(0);playback(src.data(),src.size(),nullptr);
    capture(dest.data(),dest.size(),&read,nullptr);
    check(zeros(dest),"resume starts without old DSP/queue history");
    command(1,2);src.fill(0);playback(src.data(),src.size(),nullptr);
    capture(dest.data(),dest.size(),&read,nullptr);
    check(state.preset==2&&zeros(dest),"valid HID preset reaches capture owner safely");
    const auto epoch=state.epoch;
    uint8_t malformed[8]={1,1,1,0,0,0,0,0};
    tud_hid_set_report_cb(0,1,HID_REPORT_TYPE_FEATURE,malformed,8);
    check(state.epoch==epoch,"reserved HID bytes rejected");
    malformed[2]=0;
    tud_hid_set_report_cb(0,1,HID_REPORT_TYPE_FEATURE,malformed,7);
    check(state.epoch==epoch,"short HID report rejected");
    command(2,1);src.fill(41);playback(src.data(),src.size(),nullptr);
    fake_timer_hook=[](){static unsigned calls=0;if(++calls==2)state.invalidate();};
    capture(dest.data(),dest.size(),&read,nullptr);fake_timer_hook=nullptr;
    check(zeros(dest),"epoch change during processing prevents stale publication");
    tud_umount_cb();src.fill(42);playback(src.data(),src.size(),nullptr);
    capture(dest.data(),dest.size(),&read,nullptr);
    check(zeros(dest)&&state.count==0,"disconnected input cannot be queued for next session");
    uint8_t status[40]={};
    check(tud_hid_get_report_cb(0,2,HID_REPORT_TYPE_INPUT,status,40)==40,"status packet is complete");
    check(status[0]==1&&status[1]>=5&&status[1]<=10,"status names specimen and protocol");
#ifdef FX_TEST_GRANULAR
    tud_mount_cb();alternate(1,1);alternate(2,1);command(2,0);command(1,2);
    src.fill(37);
    for(unsigned i=0;i<50;++i){playback(src.data(),src.size(),nullptr);capture(dest.data(),dest.size(),&read,nullptr);}
    src.fill(0);
    for(unsigned i=0;i<40;++i){playback(src.data(),src.size(),nullptr);capture(dest.data(),dest.size(),&read,nullptr);}
    check(!zeros(dest),"captured freeze remains audible against later zero input");
    command(3,0);
    bool reset_silent=true;
    for(unsigned i=0;i<50;++i){playback(src.data(),src.size(),nullptr);capture(dest.data(),dest.size(),&read,nullptr);
        reset_silent=reset_silent&&zeros(dest);}
    check(reset_silent,"HID reset clears frozen audio before silent recapture");
#endif
    std::printf("{\"suite\":\"actual-firmware-callbacks-with-host-HAL-doubles\",\"checks\":%u,\"failures\":0,\"USB_execution\":\"NOT-RUN\"}\n",checks);
}
