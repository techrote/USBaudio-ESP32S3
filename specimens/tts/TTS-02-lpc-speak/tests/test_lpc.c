#include "lpc_speak.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

static void render(float *dst,size_t n) {
    tts_plan_t p; assert(tts_plan_text(&p,"Predictive speech test 42?")==TTS_PARSE_OK);
    lpc_speak_t s; lpc_speak_init(&s,48000); lpc_speak_settings_t cfg; lpc_speak_default_settings(&cfg);
    assert(lpc_speak_start(&s,&p,&cfg));
    size_t off=0; while(off<n){size_t k=n-off>113?113:n-off; lpc_speak_render(&s,dst+off,k);off+=k;}
}
int main(void) {
    enum {N=48000}; static float a[N],b[N]; render(a,N); render(b,N);
    double e=0; for(size_t i=0;i<N;++i){assert(isfinite(a[i]));assert(a[i]>=-.83f&&a[i]<=.83f);assert(a[i]==b[i]);e+=(double)a[i]*a[i];}
    assert(e>0.0001);
    assert(lpc_speak_state_bytes()<8192);
    printf("lpc PASS energy=%f state=%zu\n",e,lpc_speak_state_bytes()); return 0;
}
