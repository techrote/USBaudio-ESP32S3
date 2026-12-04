/* Deliberate white-box safety test: inspect actual hidden mode/tail state so
 * the output limiter cannot hide unstable or subnormal internal values.
 * Compile this translation unit alone; it includes the real engine. */
#include "../synth.c"
#include <stdio.h>
static unsigned checks,failures;
static void check(int ok,const char *label) {
    ++checks;if(!ok){++failures;fprintf(stderr,"FAIL: %s\n",label);}
}
int main(void) {
    float output[1024];unsigned subnormal_observations=0;
    synth_init(7);synth_set_preset(0);synth_note_on(36,127);
    for(unsigned block=0;block<1000;++block) {
        synth_render(output,512);
        for(unsigned v=0;v<MODAL_GLASS_VOICES;++v)
            for(unsigned m=0;m<MODAL_GLASS_MODES;++m)
                subnormal_observations+=(fpclassify(glass.object[v].x[m])==FP_SUBNORMAL)
                    +(fpclassify(glass.object[v].y[m])==FP_SUBNORMAL);
    }
    check(subnormal_observations==0,"individual high modes retire before subnormal tails while low modes ring");
    check(synth_active_voices()==0,"held resonant object reaches exact natural silence");
    synth_init(1);synth_set_preset(4);synth_note_on(36,127);synth_render(output,512);
    int bounded=1;
    for(unsigned n=0;n<100000;++n) {
        synth_note_on((uint8_t)(36+n%13),127);synth_render(output,1+n%7);
        for(unsigned v=0;v<MODAL_GLASS_VOICES;++v) {
            Object *o=&glass.object[v];
            double amplitude=0;
            for(unsigned m=0;m<o->count;++m)amplitude+=hypot(o->x[m],o->y[m]);
            if(!isfinite(amplitude)||amplitude>.1801 || !isfinite(o->steal_l)
               || !isfinite(o->steal_r) || fabsf(o->steal_l)>.1801f
               || fabsf(o->steal_r)>.1801f)bounded=0;
        }
    }
    check(bounded,"100000 retriggers preserve mode and stored-tail bounds before final limiter");
    printf("{\"specimen\":\"SYN-03A\",\"suite\":\"hidden-state-safety\",\"checks\":%u,\"failures\":%u,\"subnormal_observations\":%u,\"physical_usb\":\"NOT-RUN\"}\n",checks,failures,subnormal_observations);
    return failures?1:0;
}
