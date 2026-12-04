#include "../transition.h"
#include <math.h>
#include <stdio.h>
static unsigned checks,failures;
static void check(int ok,const char *label) {
    ++checks;if(!ok){++failures;fprintf(stderr,"FAIL: %s\n",label);}
}
int main(void) {
    synth_fade_t fade;synth_fade_reset(&fade,0);synth_fade_to(&fade,1,192);
    float previous=-1;int smooth=1;
    for(unsigned i=0;i<192;++i) {
        float level=synth_fade_next(&fade);
        if(level<previous || fabsf(level-(float)i/192)>2e-6f)smooth=0;
        previous=level;
    }
    check(smooth&&fade.level==1&&fade.remaining==0,"192-frame analytic fade-in and exact endpoint");
    synth_fade_to(&fade,0,192);previous=1;
    for(unsigned i=0;i<192;++i) {
        float level=synth_fade_next(&fade);
        if(level>previous || fabsf(level-(1-(float)i/192))>2e-6f)smooth=0;
        previous=level;
    }
    check(smooth&&fade.level==0&&fade.remaining==0,"192-frame analytic fade-out and exact silence");
    synth_fade_to(&fade,1,192);for(unsigned i=0;i<48;++i)(void)synth_fade_next(&fade);
    float before=fade.level;synth_fade_to(&fade,0,192);
    check(fabsf(synth_fade_next(&fade)-before)<1e-8f,"mid-ramp retarget preserves current amplitude");
    for(unsigned i=1;i<192;++i)(void)synth_fade_next(&fade);
    check(fade.level==0,"retargeted ramp reaches exact mute before engine reset");
    int bounded=1;
    for(unsigned i=0;i<100000;++i) {
        float old=fade.level;
        synth_fade_to(&fade,(i%3u)?0:1,192);
        float v=synth_fade_next(&fade);
        if(v!=old || v<0 || v>1 || !isfinite(v))bounded=0;
    }
    check(bounded,"100000 rapid retargets stay continuous and bounded");
    synth_fade_reset(&fade,0);
    check(synth_fade_next(&fade)==0,"stream reset returns exact silence");
    synth_fade_to(&fade,1,0);
    check(synth_fade_next(&fade)==1,"explicit zero-duration change has defined behavior");
    printf("{\"suite\":\"pcm-transition\",\"checks\":%u,\"failures\":%u,\"physical_usb\":\"NOT-RUN\"}\n",checks,failures);
    return failures?1:0;
}
