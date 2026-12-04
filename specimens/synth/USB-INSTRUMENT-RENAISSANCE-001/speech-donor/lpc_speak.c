#include "lpc_speak.h"

#include <math.h>
#include <string.h>

typedef struct {
    float k[LPC_SPEAK_ORDER];
    float gain;
    float voiced;
    float noise;
    float pitch_mul;
} lpc_shape_t;

static float clampf(float x,float lo,float hi){return x<lo?lo:(x>hi?hi:x);}
static float cents_ratio(int cents){return powf(2.0f,(float)cents/1200.0f);}

static lpc_shape_t shape_for(tts_phone_t p) {
    /* Original hand-authored reflection-coefficient vocabulary. Values are
     * deliberately conservative (|k| < 0.82) so interpolation remains stable.
     * They are synthesis parameters, not extracted speech recordings. */
    switch (p) {
    case TTS_AA: return (lpc_shape_t){{ .72f,-.44f,.28f,-.18f,.12f,-.08f,.05f,-.03f},.18f,1,.03f,1.00f};
    case TTS_AE: return (lpc_shape_t){{ .68f,-.30f,.39f,-.24f,.16f,-.10f,.06f,-.04f},.17f,1,.03f,1.03f};
    case TTS_AH: return (lpc_shape_t){{ .70f,-.40f,.25f,-.16f,.10f,-.07f,.04f,-.03f},.16f,1,.03f,.98f};
    case TTS_AO: return (lpc_shape_t){{ .76f,-.52f,.20f,-.12f,.08f,-.05f,.03f,-.02f},.17f,1,.02f,.96f};
    case TTS_AW: return (lpc_shape_t){{ .73f,-.43f,.31f,-.18f,.12f,-.08f,.05f,-.03f},.17f,1,.03f,.98f};
    case TTS_AY: return (lpc_shape_t){{ .64f,-.28f,.42f,-.24f,.17f,-.10f,.06f,-.04f},.17f,1,.03f,1.05f};
    case TTS_EH: return (lpc_shape_t){{ .62f,-.22f,.44f,-.27f,.18f,-.11f,.07f,-.04f},.16f,1,.03f,1.04f};
    case TTS_ER: return (lpc_shape_t){{ .69f,-.36f,.34f,-.28f,.21f,-.14f,.09f,-.05f},.16f,1,.03f,.99f};
    case TTS_EY: return (lpc_shape_t){{ .58f,-.16f,.49f,-.30f,.20f,-.12f,.07f,-.04f},.15f,1,.02f,1.06f};
    case TTS_IH: return (lpc_shape_t){{ .54f,-.12f,.50f,-.31f,.21f,-.12f,.07f,-.04f},.15f,1,.03f,1.04f};
    case TTS_IY: return (lpc_shape_t){{ .48f,-.05f,.53f,-.32f,.21f,-.12f,.07f,-.04f},.14f,1,.02f,1.08f};
    case TTS_OW: return (lpc_shape_t){{ .77f,-.53f,.18f,-.10f,.07f,-.05f,.03f,-.02f},.16f,1,.02f,.96f};
    case TTS_OY: return (lpc_shape_t){{ .66f,-.31f,.38f,-.22f,.15f,-.09f,.05f,-.03f},.16f,1,.03f,1.03f};
    case TTS_UH: return (lpc_shape_t){{ .74f,-.48f,.22f,-.13f,.09f,-.06f,.04f,-.02f},.15f,1,.03f,.96f};
    case TTS_UW: return (lpc_shape_t){{ .79f,-.57f,.16f,-.09f,.06f,-.04f,.03f,-.02f},.14f,1,.02f,.94f};
    case TTS_M: case TTS_N: case TTS_NG:
        return (lpc_shape_t){{ .67f,-.46f,.18f,-.09f,.05f,-.03f,.02f,-.01f},.09f,.80f,.04f,.92f};
    case TTS_L: case TTS_R: case TTS_W: case TTS_Y:
        return (lpc_shape_t){{ .60f,-.28f,.33f,-.18f,.11f,-.07f,.04f,-.02f},.11f,.85f,.06f,1.00f};
    case TTS_B: case TTS_D: case TTS_G: case TTS_JH: case TTS_Z: case TTS_ZH: case TTS_V: case TTS_DH:
        return (lpc_shape_t){{ .38f,-.14f,.18f,-.10f,.06f,-.04f,.02f,-.01f},.09f,.35f,.58f,1.00f};
    case TTS_P: case TTS_T: case TTS_K: case TTS_CH:
        return (lpc_shape_t){{ .20f,-.05f,.13f,-.06f,.04f,-.02f,.01f,-.01f},.11f,.02f,1.00f,1.00f};
    case TTS_S: case TTS_SH: case TTS_F: case TTS_TH: case TTS_HH:
        return (lpc_shape_t){{ .10f,.04f,.10f,-.04f,.03f,-.02f,.01f,0},.09f,.00f,1.00f,1.00f};
    case TTS_PAUSE: return (lpc_shape_t){{0},0,0,0,1};
    default: return (lpc_shape_t){{ .45f,-.18f,.21f,-.11f,.07f,-.04f,.02f,-.01f},.08f,.3f,.5f,1};
    }
}

static void reflection_to_lpc(const float k[LPC_SPEAK_ORDER],float a[LPC_SPEAK_ORDER+1]) {
    float prev[LPC_SPEAK_ORDER+1]={0};
    float next[LPC_SPEAK_ORDER+1]={0};
    prev[0]=1.0f;
    for (unsigned m=1;m<=LPC_SPEAK_ORDER;++m) {
        memset(next,0,sizeof(next));
        next[0]=1.0f;
        next[m]=clampf(k[m-1],-.92f,.92f);
        for (unsigned i=1;i<m;++i)
            next[i]=prev[i] + next[m]*prev[m-i];
        memcpy(prev,next,sizeof(prev));
    }
    memcpy(a,prev,sizeof(prev));
}

void lpc_speak_default_settings(lpc_speak_settings_t *s){if(s)*s=(lpc_speak_settings_t){100,0,100,1};}

void lpc_speak_init(lpc_speak_t *s,uint32_t sample_rate) {
    if(!s)return;
    memset(s,0,sizeof(*s));
    s->sample_rate=sample_rate?sample_rate:48000u;
    s->noise=0x27182818u;
    s->a[0]=1.0f;
    lpc_speak_default_settings(&s->settings);
}

static float noise_sample(lpc_speak_t *s) {
    uint32_t x=s->noise;
    x^=x<<13; x^=x>>17; x^=x<<5;
    s->noise=x?x:1u;
    return (float)((int32_t)(s->noise&0x00ffffffu)-8388608)/8388608.0f;
}

static void begin_unit(lpc_speak_t *s) {
    if(s->unit_index>=s->plan.count){s->active=false;return;}
    const tts_unit_t *u=&s->plan.units[s->unit_index];
    unsigned rate=(unsigned)(s->settings.rate_percent<50?50:(s->settings.rate_percent>200?200:s->settings.rate_percent));
    uint64_t ms=(uint64_t)u->duration_ms*100u/rate;
    if(ms<12u)ms=12u;
    s->unit_total=(uint32_t)((ms*s->sample_rate)/1000u);
    if(!s->unit_total)s->unit_total=1;
    s->unit_sample=0;
    memset(s->history,0,sizeof(s->history));
}

bool lpc_speak_start(lpc_speak_t *s,const tts_plan_t *p,const lpc_speak_settings_t *settings) {
    if(!s||!p||!p->count||p->count>TTS_MAX_UNITS)return false;
    s->plan=*p;
    if(settings)s->settings=*settings;
    if(s->settings.rate_percent<50)s->settings.rate_percent=50;
    if(s->settings.rate_percent>200)s->settings.rate_percent=200;
    if(s->settings.pitch_cents<-1200)s->settings.pitch_cents=-1200;
    if(s->settings.pitch_cents>1200)s->settings.pitch_cents=1200;
    if(s->settings.stress_percent<50)s->settings.stress_percent=50;
    if(s->settings.stress_percent>200)s->settings.stress_percent=200;
    if(s->settings.voice<0)s->settings.voice=0;
    if(s->settings.voice>3)s->settings.voice=3;
    s->unit_index=0;s->phase=0;s->active=true;s->noise=0x27182818u;
    memset(s->history,0,sizeof(s->history));
    begin_unit(s);
    return true;
}

static float envelope(uint32_t pos,uint32_t total,tts_phone_t p) {
    if(p==TTS_PAUSE)return 0;
    uint32_t edge=total/12u;if(edge<8u)edge=8u;
    float a=pos<edge?(float)pos/(float)edge:1;
    uint32_t rem=total>pos?total-pos:0;
    float r=rem<edge?(float)rem/(float)edge:1;
    return clampf(a<r?a:r,0,1);
}

size_t lpc_speak_render(lpc_speak_t *s,float *out,size_t frames) {
    if(!s||!out)return 0;
    static const float base_pitch[4]={88.0f,108.0f,132.0f,160.0f};
    size_t made=0;
    for(;made<frames;++made) {
        if(!s->active){out[made]=0;continue;}
        if(s->unit_sample>=s->unit_total){++s->unit_index;begin_unit(s);if(!s->active){out[made]=0;continue;}}
        const tts_unit_t *u=&s->plan.units[s->unit_index];
        tts_phone_t ph=(tts_phone_t)u->phone;
        if(ph==TTS_PAUSE){out[made]=0;++s->unit_sample;continue;}
        lpc_shape_t cur=shape_for(ph);
        lpc_shape_t nxt=cur;
        if(s->unit_index+1<s->plan.count)nxt=shape_for((tts_phone_t)s->plan.units[s->unit_index+1].phone);
        float t=(float)s->unit_sample/(float)s->unit_total;
        if((s->unit_sample&15u)==0u) {
            float k[LPC_SPEAK_ORDER];
            for(unsigned j=0;j<LPC_SPEAK_ORDER;++j)k[j]=cur.k[j]+(nxt.k[j]-cur.k[j])*t;
            reflection_to_lpc(k,s->a);
        }
        int cents=s->settings.pitch_cents+(int)u->pitch_step*100+(int)u->stress*30;
        float f0=base_pitch[s->settings.voice]*cur.pitch_mul*cents_ratio(cents);
        s->phase += f0/(float)s->sample_rate;
        float pulse=0;
        if(s->phase>=1.0f){s->phase-=floorf(s->phase);pulse=1.0f;}
        float n=noise_sample(s);
        float excitation=cur.voiced*pulse + cur.noise*n*0.26f;
        float y=excitation*cur.gain;
        for(unsigned j=1;j<=LPC_SPEAK_ORDER;++j)y-=s->a[j]*s->history[j-1];
        if(!isfinite(y)||fabsf(y)>12.0f){y=0;memset(s->history,0,sizeof(s->history));}
        for(unsigned j=LPC_SPEAK_ORDER-1;j>0;--j)s->history[j]=s->history[j-1];
        s->history[0]=y;
        float stress=1.0f+0.10f*(float)u->stress*((float)s->settings.stress_percent/100.0f);
        y=tanhf(y*2.2f)*0.72f*stress*envelope(s->unit_sample,s->unit_total,ph);
        out[made]=clampf(y,-0.82f,0.82f);
        ++s->unit_sample;
    }
    return made;
}

void lpc_speak_cancel(lpc_speak_t *s){if(s)s->active=false;}
bool lpc_speak_active(const lpc_speak_t *s){return s&&s->active;}
size_t lpc_speak_state_bytes(void){return sizeof(lpc_speak_t);}
