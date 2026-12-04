#include "../synth.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned checks, failures;
static float block[512*2];
static void check(int ok,const char *name) {
    ++checks; if(!ok) { ++failures; fprintf(stderr,"FAIL: %s\n",name); }
}
static double energy(const float *p,size_t n) {
    double sum=0; for(size_t i=0;i<n;++i)sum+=(double)p[i]*p[i]; return sum;
}
static int valid(const float *p,size_t n) {
    for(size_t i=0;i<n;++i)if(!isfinite(p[i]) || fabsf(p[i])>.800001f)return 0;
    return 1;
}
static void render_seconds(unsigned seconds) {
    for(unsigned s=0;s<seconds;++s) {
        for(unsigned k=0;k<93;++k)synth_render(block,512);
        synth_render(block,384);
    }
}
int main(void) {
    const double pi=3.14159265358979323846;
    synth_init(17);
    check(synth_state_bytes()<4096,"64 mode persistent state fits 4 KiB");
    check(synth_preset_count()==6,"six original material configurations");
    double worst_error=0,worst_decay_error=0;
    const float frequency[4]={27.5f,440,7931,17999};
    for(unsigned f=0;f<4;++f) {
        float a,b; modal_glass_coefficients(frequency[f],2,&a,&b);
        check(hypot(a,b)<1,"all admitted complex poles strictly inside unit circle");
        float x=0,y=-1;
        double local_error=0;
        for(unsigned n=0;n<96000;++n) {
            float actual=modal_glass_tick(&x,&y,a,b);
            double reference=exp(-6.907755278982137*n/96000.0)*sin(2*pi*frequency[f]*n/48000);
            double error=fabs(actual-reference);
            if(error>local_error)local_error=error;
        }
        if(local_error>worst_error)worst_error=local_error;
        check(local_error<.00025,"full recurrence vs independent analytic damped sine");
        double measured=hypot(x,y), db=20*log10(measured);
        if(fabs(db+60)>worst_decay_error)worst_decay_error=fabs(db+60);
        check(fabs(db+60)<.04,"2 second T60 amplitude accuracy within 0.04 dB");
    }
    float aa,bb; modal_glass_coefficients(NAN,2,&aa,&bb);
    check(aa==0&&bb==0,"nonfinite frequency fails silent");
    modal_glass_coefficients(23000,2,&aa,&bb);
    check(aa==0&&bb==0,"out-of-band mode rejected");
    modal_glass_coefficients(440,INFINITY,&aa,&bb);
    check(aa==0&&bb==0,"nonfinite decay fails silent");
    modal_glass_coefficients(440,1e10f,&aa,&bb);
    check(hypot(aa,bb)<1,"excessive decay is clamped below unstable radius");
    synth_set_preset(5); synth_note_on(69,127);
    unsigned crossings=0; float last=0;
    for(unsigned k=0;k<100;++k) {
        synth_render(block,480);
        for(unsigned j=0;j<480;++j) { float x=block[2*j]; if(last<=0&&x>0)++crossings; last=x; }
    }
    check(crossings==440,"complete engine A4 single-mode frequency is 440 Hz");
    synth_note_off(69); render_seconds(2);
    check(synth_active_voices()==0&&energy(block,768)==0,"hand damping retires voice to exact silence");
    synth_note_on(255,127); synth_note_on(60,255);
    check(synth_active_voices()==0,"invalid note and velocity rejected");
    synth_note_on(60,127); synth_note_on(60,0); render_seconds(2);
    check(synth_active_voices()==0,"velocity zero releases every repeated same-note object");
    synth_set_preset(1); synth_control(64,127); synth_note_on(60,127); synth_note_off(60);
    render_seconds(1);
    check(synth_active_voices()>0&&energy(block,768)>1e-6,"pedal leaves natural resonator decay audible");
    synth_control(64,0); render_seconds(2);
    check(synth_active_voices()==0,"pedal-up damps unheld objects");
    for(unsigned n=20;n<80;++n) { synth_note_on((uint8_t)n,127); synth_render(block,32); }
    check(synth_active_voices()==MODAL_GLASS_VOICES,"energy-based stealing limits population to four objects");
    synth_control(123,0); render_seconds(2);
    check(synth_active_voices()==0,"all-notes-off releases every object");
    synth_note_on(60,127); synth_render(block,512); synth_panic(); synth_render(block,512);
    check(energy(block,1024)==0&&synth_active_voices()==0,"panic clears all states immediately");
    synth_demo_reset(17);synth_demo_render(block,512);synth_panic();
    int panic_demo_silent=1;
    for(unsigned k=0;k<120;++k) {
        synth_demo_render(block,512);
        if(energy(block,1024)!=0 || synth_active_voices()!=0)panic_demo_silent=0;
    }
    check(panic_demo_silent,"panic prevents demonstration restart across four event steps until demo_reset");
    synth_demo_reset(17);synth_demo_render(block,512);
    check(energy(block,1024)>0,"demo_reset explicitly rearms demonstration after panic");
    synth_init(8);synth_set_preset(5);synth_note_on(69,127);synth_render(block,512);
    int retrigger_bounded=1;
    for(unsigned n=0;n<100000;++n) {
        synth_note_on(69,127);synth_render(block,1u+n%7u);
        for(unsigned j=0;j<2u*(1u+n%7u);++j)
            if(!isfinite(block[j]) || fabsf(block[j])>.58f)retrigger_bounded=0;
    }
    check(retrigger_bounded,"100000 dense retriggers stay below four-object energy bound before limiter");
    int preset_bounded=1;
    for(unsigned n=0;n<10000;++n) {
        synth_set_preset(n%6u);synth_render(block,1);
        if(!isfinite(block[0]) || fabsf(block[0])>.58f)preset_bounded=0;
    }
    check(preset_bounded,"10000 per-sample material changes cannot accumulate old tails");
    synth_render(NULL,512);

    size_t frames=48000;
    float *a=malloc(frames*2*sizeof(float)),*b=malloc(frames*2*sizeof(float));
    if(!a||!b)return 2;
    double patch_energy[6];
    for(unsigned p=0;p<6;++p) {
        synth_init(42); synth_set_preset(p); synth_demo_reset(42); synth_demo_render(a,frames);
        synth_demo_reset(42);
        for(size_t offset=0;offset<frames;) {
            size_t n=137; if(n>frames-offset)n=frames-offset;
            synth_demo_render(b+2*offset,n); offset+=n;
        }
        check(memcmp(a,b,frames*2*sizeof(float))==0,"demo is exactly invariant to block partition");
        check(valid(a,frames*2),"preset performance finite and bounded");
        patch_energy[p]=energy(a,frames*2);
        check(patch_energy[p]>.1,"preset has substantive audible energy");
        synth_set_preset((p+1)%6); synth_render(block,512);
        check(synth_active_voices()==0&&energy(block+128,896)==0,"preset switch clears modes after 64-frame fade");
    }
    unsigned distinct=0;
    for(unsigned p=1;p<6;++p)if(fabs(patch_energy[p]-patch_energy[0])>.1)++distinct;
    check(distinct==5,"different materials yield different performances");
    synth_set_preset(0); synth_demo_reset(1); synth_demo_render(a,frames);
    synth_demo_reset(2); synth_demo_render(b,frames);
    check(memcmp(a,b,frames*2*sizeof(float))!=0,"different seeds change modal stereo placement");
    free(a);free(b);

    int soak_ok=1;
    for(unsigned p=0;p<6;++p) {
        synth_init(123);synth_set_preset(p);
        for(unsigned n=0;n<6000;++n) {
            if(n%101==0)synth_note_on((uint8_t)((n/101)*17%128),(uint8_t)(n%127+1));
            if(n%173==0)synth_note_off((uint8_t)((n/101)*17%128));
            if(n%257==0) { synth_control(70,(uint8_t)(n%128)); synth_control(72,(uint8_t)(n%128)); }
            synth_render(block,256);if(!valid(block,512))soak_ok=0;
        }
        synth_control(123,0);render_seconds(2);
        check(synth_active_voices()==0,"every material damps to silence after release");
    }
    check(soak_ok,"192 seconds aggregate note/mode/decay boundary soak stays finite and bounded");
    printf("{\"specimen\":\"SYN-03A\",\"checks\":%u,\"failures\":%u,\"mode_max_absolute_error\":%.9g,\"t60_worst_error_db\":%.9g,\"state_bytes\":%zu,\"physical_usb\":\"NOT-RUN\"}\n",
           checks,failures,worst_error,worst_decay_error,synth_state_bytes());
    return failures?1:0;
}
