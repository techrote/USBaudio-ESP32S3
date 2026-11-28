#include "../synth.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned checks, failures;
static float block[512 * 2];
static void check(int ok, const char *name) {
    ++checks;
    if (!ok) { ++failures; fprintf(stderr, "FAIL: %s\n", name); }
}
static double energy(const float *p, size_t n) {
    double sum = 0;
    for (size_t i = 0; i < n; ++i) sum += (double)p[i] * p[i];
    return sum;
}
static int valid(const float *p, size_t n) {
    for (size_t i = 0; i < n; ++i) if (!isfinite(p[i]) || fabsf(p[i]) > .800001f) return 0;
    return 1;
}
static void render_seconds(unsigned seconds) {
    for (unsigned s = 0; s < seconds; ++s) {
        for (unsigned k = 0; k < 93; ++k) synth_render(block, 512);
        synth_render(block, 384);
    }
}
static double bessel(unsigned k, double x) {
    double term = 1;
    for (unsigned j = 1; j <= k; ++j) term *= (x / 2) / j;
    double sum = term;
    for (unsigned j = 1; j < 40; ++j) {
        term *= -(x*x/4) / ((double)j * (j + k));
        sum += term;
    }
    return sum;
}
int main(void) {
    const double pi = 3.14159265358979323846;
    synth_init(17);
    check(synth_state_bytes() < 8192, "persistent engine including sine table below 8 KiB");
    check(synth_preset_count() == 6, "six original patches including reference");
    double max_error = 0, sum_error = 0;
    for (unsigned i = 0; i < 100003; ++i) {
        float cycles = -3.0f + 6.0f * (float)i / 100002.0f;
        double error = fabs(phase_garden_sine_cycles(cycles) - sin(2*pi*cycles));
        if (error > max_error) max_error = error;
        sum_error += error * error;
    }
    check(max_error < 5.1e-6, "1024-entry linear sine vs independent double analytic sine");
    check(phase_garden_sine_cycles(NAN) == 0 && phase_garden_sine_cycles(INFINITY) == 0,
          "nonfinite kernel input fails silent");
    check(isfinite(phase_garden_sine_cycles(1e30f)), "large finite kernel input is safely reduced");
    double s0=0,c0=0,s1=0,c1=0;
    for (unsigned n=0; n<48000; ++n) {
        float mod = phase_garden_sine_cycles((float)(n%480u)/480.0f);
        float sample = phase_garden_sine_cycles((float)(n%48u)/48.0f + (float)(1.5/(2*pi))*mod);
        double a0=2*pi*1000*n/48000, a1=2*pi*1100*n/48000;
        s0 += sample*sin(a0); c0 += sample*cos(a0);
        s1 += sample*sin(a1); c1 += sample*cos(a1);
    }
    double carrier=2*hypot(s0,c0)/48000, sideband=2*hypot(s1,c1)/48000;
    check(fabs(carrier-bessel(0,1.5)) < 1.5e-5, "controlled two-operator PM carrier agrees with Bessel J0");
    check(fabs(sideband-bessel(1,1.5)) < 1.5e-5, "controlled two-operator PM sideband agrees with Bessel J1");

    synth_set_preset(5); synth_note_on(69,127); synth_render(block,128);
    double amp47=hypot(block[94],block[95])/fabs(sin(2*pi*440*47/48000));
    double amp95=hypot(block[190],block[191])/fabs(sin(2*pi*440*95/48000));
    check(fabs(amp47/amp95-.5)<2e-5, "2 ms linear amplitude attack independently reconstructed");
    synth_render(NULL,999);
    render_seconds(1);
    unsigned crossings=0; float last=block[766];
    for(unsigned n=0;n<48000;n+=480) {
        synth_render(block,480);
        for(unsigned j=0;j<480;++j) {
            float x=block[2*j]; if(last<=0 && x>0) ++crossings; last=x;
        }
    }
    check(crossings==440, "complete engine A4 tuning: 440 positive crossings in one second");
    synth_note_off(69); render_seconds(2);
    check(synth_active_voices()==0 && energy(block,768)==0, "release retires and reaches exact silence");
    synth_note_on(60,127); synth_note_on(60,80);
    check(synth_active_voices()==1, "same-note retrigger does not leak voice");
    synth_note_on(60,0); render_seconds(2);
    check(synth_active_voices()==0, "velocity zero behaves as note off");
    synth_note_on(255,127); synth_note_on(60,255);
    check(synth_active_voices()==0, "malformed note and velocity rejected");
    synth_note_on(60,127); synth_control(64,127); synth_note_off(60); render_seconds(1);
    check(synth_active_voices()==1 && energy(block,768)>1e-4, "sustain holds released key");
    synth_control(64,0); render_seconds(2);
    check(synth_active_voices()==0, "pedal release clears sustained note");
    for(unsigned n=30;n<80;++n) { synth_note_on((uint8_t)n,100); synth_render(block,32); }
    check(synth_active_voices()==PHASE_GARDEN_VOICES, "voice stealing bounded at six voices");
    synth_control(123,0); render_seconds(2);
    check(synth_active_voices()==0, "all-notes-off releases stolen and surviving voices");
    synth_note_on(60,127); synth_render(block,512); synth_panic(); synth_render(block,512);
    check(energy(block,1024)==0 && synth_active_voices()==0, "panic immediately clears all audio and state");
    synth_demo_reset(17); synth_demo_render(block,512); synth_panic();
    int panic_demo_silent=1;
    for(unsigned k=0;k<100;++k) {
        synth_demo_render(block,512);
        if(energy(block,1024)!=0 || synth_active_voices()!=0)panic_demo_silent=0;
    }
    check(panic_demo_silent,"panic prevents demo rescheduling across four event steps until demo_reset");
    synth_demo_reset(17);synth_demo_render(block,512);
    check(energy(block,1024)>0,"demo_reset explicitly rearms demonstration after panic");
    synth_init(8);synth_set_preset(5);synth_note_on(69,127);synth_render(block,512);
    int retrigger_bounded=1;
    for(unsigned n=0;n<100000;++n) {
        synth_note_on(69,127);synth_render(block,1u+n%7u);
        for(unsigned j=0;j<2u*(1u+n%7u);++j)
            if(!isfinite(block[j]) || fabsf(block[j])>.131f)retrigger_bounded=0;
    }
    check(retrigger_bounded,"100000 dense retriggers stay within one voice bound before output limiter");
    int preset_bounded=1;
    for(unsigned n=0;n<10000;++n) {
        synth_set_preset(n%6u);synth_render(block,1);
        if(!isfinite(block[0]) || fabsf(block[0])>.131f)preset_bounded=0;
    }
    check(preset_bounded,"10000 per-sample preset replacements cannot accumulate held tails");

    const size_t nframes=48000;
    float *a=malloc(nframes*2*sizeof(float)), *b=malloc(nframes*2*sizeof(float));
    if(!a || !b) return 2;
    double patch_energy[6];
    for(unsigned p=0;p<synth_preset_count();++p) {
        synth_init(42); synth_set_preset(p); synth_demo_reset(42); synth_demo_render(a,nframes);
        synth_demo_reset(42);
        size_t offset=0;
        while(offset<nframes) { size_t n=137; if(n>nframes-offset)n=nframes-offset;
            synth_demo_render(b+2*offset,n); offset+=n; }
        check(memcmp(a,b,nframes*2*sizeof(float))==0,"sample-accurate demo invariant to block partition");
        check(valid(a,2*nframes),"preset demo output finite and bounded");
        patch_energy[p]=energy(a,2*nframes);
        check(patch_energy[p]>1,"preset demo has substantive energy");
        synth_set_preset((p+1)%6); synth_render(block,512);
        check(synth_active_voices()==0 && energy(block+128,896)==0,"preset change retires previous state after 64-frame ramp");
    }
    unsigned different=0;
    for(unsigned p=1;p<6;++p) if(fabs(patch_energy[p]-patch_energy[0])>.1) ++different;
    check(different==5,"presets produce distinct numerical performances");
    synth_set_preset(0); synth_demo_reset(1); synth_demo_render(a,nframes);
    synth_demo_reset(2); synth_demo_render(b,nframes);
    check(memcmp(a,b,nframes*2*sizeof(float))!=0,"seed changes reproducible stereo placement");
    free(a); free(b);

    int soak_ok=1;
    for(unsigned p=0;p<6;++p) {
        synth_init(123); synth_set_preset(p);
        for(unsigned n=0;n<6000;++n) {
            if(n%101==0) synth_note_on((uint8_t)((n/101)*17%128),(uint8_t)(n%127+1));
            if(n%173==0) synth_note_off((uint8_t)((n/101)*17%128));
            if(n%257==0) synth_control(1,(uint8_t)(n%128));
            synth_render(block,256);
            if(!valid(block,512)) soak_ok=0;
        }
        synth_control(123,0); render_seconds(16);
        check(synth_active_voices()==0,"every patch retires after full release tail");
    }
    check(soak_ok,"192 seconds aggregate extreme-note/control soak remains finite and bounded");
    printf("{\"specimen\":\"SYN-02A\",\"checks\":%u,\"failures\":%u,\"sine_max_error\":%.9g,\"sine_rms_error\":%.9g,\"pm_carrier_amplitude\":%.9g,\"pm_upper_sideband_amplitude\":%.9g,\"state_bytes\":%zu,\"physical_usb\":\"NOT-RUN\"}\n",
           checks,failures,max_error,sqrt(sum_error/100003),carrier,sideband,synth_state_bytes());
    return failures ? 1 : 0;
}
