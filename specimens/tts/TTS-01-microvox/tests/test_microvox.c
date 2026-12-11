#include "microvox.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static void render(float *dst,size_t n) {
    tts_plan_t p; assert(tts_plan_text(&p,"Machine voice test 42?")==TTS_PARSE_OK);
    microvox_t s; microvox_init(&s,48000); microvox_settings_t cfg; microvox_default_settings(&cfg);
    assert(microvox_start(&s,&p,&cfg));
    size_t off=0; while(off<n){size_t k=n-off>97?97:n-off; microvox_render(&s,dst+off,k);off+=k;}
}
int main(void) {
    enum {N=48000}; static float a[N],b[N]; render(a,N); render(b,N);
    double e=0; for(size_t i=0;i<N;++i){assert(isfinite(a[i]));assert(a[i]>=-.83f&&a[i]<=.83f);assert(a[i]==b[i]);e+=(double)a[i]*a[i];}
    assert(e>0.01);
    microvox_t s; microvox_init(&s,48000); microvox_cancel(&s); assert(!microvox_active(&s));
    assert(microvox_state_bytes()<8192);
    printf("microvox PASS energy=%f state=%zu\n",e,microvox_state_bytes()); return 0;
}
