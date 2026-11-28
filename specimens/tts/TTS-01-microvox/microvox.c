#include "microvox.h"

#include <math.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

typedef struct {
    float f1,f2,f3;
    float bw1,bw2,bw3;
    float voiced, noise, amp;
} mv_shape_t;

static mv_shape_t vowel_shape(tts_phone_t p) {
    switch (p) {
    case TTS_AA: return (mv_shape_t){730,1090,2440,80,95,120,1.0f,0.03f,0.75f};
    case TTS_AE: return (mv_shape_t){660,1720,2410,85,100,120,1.0f,0.03f,0.72f};
    case TTS_AH: return (mv_shape_t){640,1190,2390,90,100,130,1.0f,0.03f,0.66f};
    case TTS_AO: return (mv_shape_t){570,840,2410,80,90,120,1.0f,0.02f,0.72f};
    case TTS_AW: return (mv_shape_t){620,1050,2450,95,110,130,1.0f,0.03f,0.72f};
    case TTS_AY: return (mv_shape_t){620,1600,2550,90,105,125,1.0f,0.03f,0.72f};
    case TTS_EH: return (mv_shape_t){530,1840,2480,80,100,120,1.0f,0.03f,0.70f};
    case TTS_ER: return (mv_shape_t){490,1350,1690,85,100,120,1.0f,0.03f,0.70f};
    case TTS_EY: return (mv_shape_t){500,2050,2700,85,105,130,1.0f,0.03f,0.70f};
    case TTS_IH: return (mv_shape_t){400,1990,2550,80,100,120,1.0f,0.03f,0.68f};
    case TTS_IY: return (mv_shape_t){270,2290,3010,70,95,120,1.0f,0.02f,0.66f};
    case TTS_OW: return (mv_shape_t){500,900,2400,85,95,120,1.0f,0.02f,0.70f};
    case TTS_OY: return (mv_shape_t){500,1500,2500,90,110,130,1.0f,0.03f,0.70f};
    case TTS_UH: return (mv_shape_t){440,1020,2240,85,100,120,1.0f,0.03f,0.66f};
    case TTS_UW: return (mv_shape_t){300,870,2240,75,90,120,1.0f,0.02f,0.65f};
    default: return (mv_shape_t){500,1500,2500,100,120,140,0,0,0};
    }
}

static mv_shape_t shape_for(tts_phone_t p) {
    if (tts_phone_is_vowel(p)) return vowel_shape(p);
    switch (p) {
    case TTS_PAUSE: return (mv_shape_t){500,1500,2500,120,150,180,0,0,0};
    case TTS_M: case TTS_N: case TTS_NG:
        return (mv_shape_t){300,1100,2100,120,170,220,0.85f,0.04f,0.42f};
    case TTS_L: case TTS_R: case TTS_W: case TTS_Y:
        return (mv_shape_t){420,1400,2450,110,140,180,0.90f,0.05f,0.46f};
    case TTS_B: case TTS_D: case TTS_G: case TTS_JH: case TTS_Z: case TTS_ZH: case TTS_V: case TTS_DH:
        return (mv_shape_t){500,1700,2800,150,220,300,0.45f,0.50f,0.42f};
    case TTS_P: case TTS_T: case TTS_K: case TTS_CH:
        return (mv_shape_t){700,2200,3400,180,280,420,0.04f,0.92f,0.52f};
    case TTS_S: case TTS_SH: case TTS_F: case TTS_TH: case TTS_HH:
        return (mv_shape_t){900,2800,3900,250,450,650,0.02f,1.0f,0.44f};
    default: return (mv_shape_t){500,1600,2600,150,200,260,0.3f,0.5f,0.35f};
    }
}

static float clampf(float x,float lo,float hi){return x<lo?lo:(x>hi?hi:x);}
static float cents_ratio(int cents){return powf(2.0f,(float)cents/1200.0f);}

void microvox_default_settings(microvox_settings_t *s) {
    if (s) *s=(microvox_settings_t){100,0,100,1};
}

void microvox_init(microvox_t *s, uint32_t sample_rate) {
    if (!s) return;
    memset(s,0,sizeof(*s));
    s->sample_rate=sample_rate ? sample_rate : 48000u;
    s->noise=0x31415926u;
    microvox_default_settings(&s->settings);
}

static float noise_sample(microvox_t *s) {
    uint32_t x=s->noise;
    x^=x<<13; x^=x>>17; x^=x<<5;
    s->noise=x ? x : 1u;
    return ((float)((int32_t)(s->noise&0x00ffffffu)-8388608) / 8388608.0f);
}

static void setup_resonators(microvox_t *s, mv_shape_t sh) {
    const float fs=(float)s->sample_rate;
    const float f[3]={sh.f1,sh.f2,sh.f3};
    const float bw[3]={sh.bw1,sh.bw2,sh.bw3};
    for (unsigned i=0;i<3;++i) {
        float ff=clampf(f[i],40.0f,0.45f*fs);
        float r=expf(-(float)M_PI*clampf(bw[i],30.0f,2000.0f)/fs);
        s->r_a1[i]=2.0f*r*cosf(2.0f*(float)M_PI*ff/fs);
        s->r_a2[i]=-r*r;
        s->r_gain[i]=1.0f-r;
        s->r_y1[i]=s->r_y2[i]=0.0f;
    }
}

static void begin_unit(microvox_t *s) {
    if (s->unit_index>=s->plan.count) { s->active=false; return; }
    const tts_unit_t *u=&s->plan.units[s->unit_index];
    unsigned rate=(unsigned)(s->settings.rate_percent<50?50:(s->settings.rate_percent>200?200:s->settings.rate_percent));
    uint64_t scaled_ms=(uint64_t)u->duration_ms*100u/rate;
    if (scaled_ms<12u) scaled_ms=12u;
    s->unit_total=(uint32_t)((scaled_ms*s->sample_rate)/1000u);
    if (!s->unit_total) s->unit_total=1;
    s->unit_sample=0;
    setup_resonators(s,shape_for((tts_phone_t)u->phone));
}

bool microvox_start(microvox_t *s,const tts_plan_t *p,const microvox_settings_t *settings) {
    if (!s||!p||!p->count||p->count>TTS_MAX_UNITS) return false;
    s->plan=*p;
    if (settings) s->settings=*settings;
    if (s->settings.rate_percent<50) s->settings.rate_percent=50;
    if (s->settings.rate_percent>200) s->settings.rate_percent=200;
    if (s->settings.pitch_cents<-1200) s->settings.pitch_cents=-1200;
    if (s->settings.pitch_cents>1200) s->settings.pitch_cents=1200;
    if (s->settings.stress_percent<50) s->settings.stress_percent=50;
    if (s->settings.stress_percent>200) s->settings.stress_percent=200;
    if (s->settings.voice<0) s->settings.voice=0;
    if (s->settings.voice>3) s->settings.voice=3;
    s->unit_index=0; s->phase=0; s->active=true;
    s->noise=0x31415926u;
    begin_unit(s);
    return true;
}

static float envelope(uint32_t pos,uint32_t total,tts_phone_t p) {
    if (p==TTS_PAUSE) return 0.0f;
    uint32_t edge=total/10u; if(edge<8u)edge=8u;
    float a=pos<edge ? (float)pos/(float)edge : 1.0f;
    uint32_t rem=total>pos?total-pos:0;
    float r=rem<edge ? (float)rem/(float)edge : 1.0f;
    return clampf(a<r?a:r,0.0f,1.0f);
}

size_t microvox_render(microvox_t *s,float *out,size_t frames) {
    if (!s||!out) return 0;
    static const float base_pitch[4]={92.0f,112.0f,137.0f,168.0f};
    size_t made=0;
    for (;made<frames;++made) {
        if (!s->active) { out[made]=0; continue; }
        if (s->unit_sample>=s->unit_total) {
            ++s->unit_index;
            begin_unit(s);
            if (!s->active) { out[made]=0; continue; }
        }
        const tts_unit_t *u=&s->plan.units[s->unit_index];
        tts_phone_t ph=(tts_phone_t)u->phone;
        mv_shape_t sh=shape_for(ph);
        if (ph==TTS_PAUSE) { out[made]=0; ++s->unit_sample; continue; }
        float stress=1.0f + 0.08f*(float)u->stress*((float)s->settings.stress_percent/100.0f);
        int cents=s->settings.pitch_cents + (int)u->pitch_step*100 + (int)u->stress*35;
        float f0=base_pitch[s->settings.voice]*cents_ratio(cents);
        s->phase += f0/(float)s->sample_rate;
        if (s->phase>=1.0f) s->phase-=floorf(s->phase);
        float glottal=(s->phase<0.08f)?(1.0f-s->phase/0.08f):-0.11f;
        float n=noise_sample(s);
        float src=sh.voiced*glottal + sh.noise*n;
        float sum=0;
        for(unsigned k=0;k<3;++k) {
            float y=s->r_gain[k]*src + s->r_a1[k]*s->r_y1[k] + s->r_a2[k]*s->r_y2[k];
            s->r_y2[k]=s->r_y1[k]; s->r_y1[k]=y;
            sum += y*(k==0?1.0f:(k==1?0.55f:0.28f));
        }
        float e=envelope(s->unit_sample,s->unit_total,ph);
        float y=0.55f*sh.amp*stress*e*tanhf(sum*1.6f);
        if (!isfinite(y)) y=0;
        out[made]=clampf(y,-0.82f,0.82f);
        ++s->unit_sample;
    }
    return made;
}

void microvox_cancel(microvox_t *s){if(s)s->active=false;}
bool microvox_active(const microvox_t *s){return s&&s->active;}
size_t microvox_state_bytes(void){return sizeof(microvox_t);}
