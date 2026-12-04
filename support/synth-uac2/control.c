#include "control.h"
#include <string.h>
static void le16(uint8_t *p, uint16_t v) { p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); }
static void le32(uint8_t *p, uint32_t v) { le16(p,(uint16_t)v); le16(p+2,(uint16_t)(v>>16)); }
bool synth_midi_decode(const uint8_t p[4], synth_event_t *e) {
    if (!p || !e || (p[0] >> 4) != 0 || (p[1] & 15) != 0) return false;
    unsigned cin = p[0] & 15u, status = p[1] >> 4;
    if (cin != status || p[2] > 127 || p[3] > 127) return false;
    if (status == 8 || status == 9) {
        *e=(synth_event_t){(status==8 || p[3]==0) ? EVENT_NOTE_OFF : EVENT_NOTE_ON,p[2],p[3]};
        return true;
    }
    if (status == 11) {
        uint8_t kind = (p[2]==120 || p[2]==123) ? EVENT_PANIC : (p[2]==119 ? EVENT_DEMO : EVENT_CONTROL);
        *e=(synth_event_t){kind,p[2],p[3]}; return true;
    }
    if (status == 12 && p[3] == 0) {
        *e=(synth_event_t){EVENT_PRESET,p[2],0}; return true;
    }
    return false;
}
size_t synth_uac_get(uint8_t entity,uint8_t sel,uint8_t ch,uint8_t req,
                     uint16_t len,uint8_t mute,int16_t vol,uint8_t out[14]) {
    if (!out || ch != 0) return 0;
    memset(out,0,14);
    size_t n=0;
    if (entity==4 && sel==1 && req==1) { le32(out,48000); n=4; }
    else if (entity==4 && sel==1 && req==2) {
        le16(out,1); le32(out+2,48000); le32(out+6,48000); le32(out+10,0); n=14;
    } else if (entity==4 && sel==2 && req==1) { out[0]=1; n=1; }
    else if (entity==2 && sel==1 && req==1) { out[0]=mute; n=1; }
    else if (entity==2 && sel==2 && req==1) { le16(out,(uint16_t)vol); n=2; }
    else if (entity==2 && sel==2 && req==2) {
        le16(out,1); le16(out+2,(uint16_t)(int16_t)(-60*256)); le16(out+4,0); le16(out+6,256); n=8;
    }
    /* GET RANGE header-only probing is legal. TinyUSB truncates to wLength. */
    return n && len ? (len < n ? len : n) : 0;
}
bool synth_uac_set(uint8_t entity,uint8_t sel,uint8_t ch,uint8_t req,
                   const uint8_t *data,size_t n,uint8_t *mute,int16_t *vol) {
    if (!data || !mute || !vol || ch!=0 || entity!=2 || req!=1) return false;
    if (sel==1 && n==1 && data[0]<=1) { *mute=data[0]; return true; }
    if (sel==2 && n==2) {
        int32_t v = (int32_t)((uint32_t)data[0] | ((uint32_t)data[1]<<8));
        if (v>=32768) v-=65536;
        if (v < -60*256 || v > 0 || v%256 != 0) return false;
        *vol=(int16_t)v; return true;
    }
    return false;
}
