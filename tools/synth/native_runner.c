#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "synth.h"

static void put16(FILE *f,uint16_t x) { fputc(x&255,f);fputc(x>>8,f); }
static void put32(FILE *f,uint32_t x) { put16(f,(uint16_t)x);put16(f,(uint16_t)(x>>16)); }
static void json_string(const char *s) {
    putchar('"');for(;*s;++s) { if(*s=='"'||*s=='\\')putchar('\\');putchar(*s); }putchar('"');
}
static double clock_ns(void) {
    struct timespec t; if(clock_gettime(CLOCK_MONOTONIC,&t))abort();
    return (double)t.tv_sec*1e9+(double)t.tv_nsec;
}
static int compare_double(const void *a,const void *b) {
    double x=*(const double *)a,y=*(const double *)b; return (x>y)-(x<y);
}
static int calibration(void) {
    enum { PAIRS=10000, WARMUP=256, TRIALS=3 };
    double timing[PAIRS];
    struct timespec resolution;
    if(clock_getres(CLOCK_MONOTONIC,&resolution)){perror("clock_getres");return 1;}
    for(unsigned i=0;i<WARMUP;++i){double start=clock_ns();double end=clock_ns();if(end<start)return 1;}
    printf("{\"schema\":\"usb-synth-native-clock-calibration-v1\",\"status\":\"PASS\","
           "\"clock\":\"CLOCK_MONOTONIC\",\"clock_resolution_ns\":%.9g,"
           "\"warmup_pairs\":%u,\"pairs_per_trial\":%u,\"trials\":[",
           (double)resolution.tv_sec*1e9+(double)resolution.tv_nsec,(unsigned)WARMUP,(unsigned)PAIRS);
    for(unsigned trial=0;trial<TRIALS;++trial){
        double total=0;
        for(unsigned i=0;i<PAIRS;++i){
            double start=clock_ns();double elapsed=clock_ns()-start;
            if(!isfinite(elapsed)||elapsed<0){fprintf(stderr,"invalid clock calibration interval\n");return 1;}
            timing[i]=elapsed;total+=elapsed;
        }
        qsort(timing,PAIRS,sizeof(double),compare_double);
        if(trial)putchar(',');
        printf("{\"trial\":%u,\"min_pair_ns\":%.9g,\"mean_pair_ns\":%.9g,"
               "\"p50_pair_ns\":%.9g,\"p95_pair_ns\":%.9g,\"p99_pair_ns\":%.9g,\"max_pair_ns\":%.9g}",
               trial,timing[0],total/PAIRS,.5*(timing[PAIRS/2-1]+timing[PAIRS/2]),
               timing[9499],timing[9899],timing[PAIRS-1]);
    }
    puts("],\"subtracted_from_benchmarks\":false,"
         "\"scope\":\"Empty adjacent clock-call intervals; host timer and scheduling observer only."
         " Not the full render instrumentation cost or target timing. Median averages middle pair;"
         " p95/p99 use nearest rank. Raw benchmark wall times retain this overhead.\"}");
    return 0;
}
static unsigned integer(const char *s,unsigned limit) {
    char *end;errno=0;unsigned long x=strtoul(s,&end,10);
    if(errno||*end||end==s||x>limit) {fprintf(stderr,"invalid integer: %s\n",s);exit(2);}return (unsigned)x;
}
static int render(int argc,char **argv) {
    if(argc!=7) {fprintf(stderr,"demo PATH PRESET SECONDS SEED BLOCK_FRAMES\n");return 2;}
    unsigned preset=integer(argv[3],127),seconds=integer(argv[4],180),seed=integer(argv[5],2147483647),block=integer(argv[6],2048);
    if(!seconds||!block||preset>=synth_preset_count())return 2;
    uint32_t frames=seconds*SYNTH_SAMPLE_RATE;
    FILE *f=fopen(argv[2],"wb");if(!f){perror(argv[2]);return 2;}
    fwrite("RIFF",1,4,f);put32(f,36+frames*4);fwrite("WAVEfmt ",1,8,f);put32(f,16);
    put16(f,1);put16(f,2);put32(f,SYNTH_SAMPLE_RATE);put32(f,SYNTH_SAMPLE_RATE*4);
    put16(f,4);put16(f,16);fwrite("data",1,4,f);put32(f,frames*4);
    synth_init(seed);synth_set_preset(preset);synth_demo_reset(seed);
    float pcm[4096];double peak=0,energy=0,dc[2]={0,0},delta=0,prev[2]={0,0};
    uint32_t invalid=0,clipped=0,nonzero=0;
    for(uint32_t at=0;at<frames;) {
        unsigned n=frames-at<block ? frames-at : block;
        synth_demo_render(pcm,n);
        for(unsigned i=0;i<2*n;++i) {
            double x=pcm[i]; if(!isfinite(x)){++invalid;x=0;}
            if(fabs(x)>peak)peak=fabs(x);
            if(fabs(x-prev[i&1])>delta)delta=fabs(x-prev[i&1]);
            prev[i&1]=x;
            energy+=x*x;dc[i&1]+=x;
            if(x>0.999969 || x< -1.0)++clipped;
            if(x>0.999969)x=0.999969;
            if(x< -1.0)x=-1.0;
            int16_t sample=(int16_t)lrint(x*32767.0);if(sample)++nonzero;put16(f,(uint16_t)sample);
        }
        at+=n;
    }
    int okay=!ferror(f) && !invalid && !clipped && nonzero>frames && peak<=0.801;
    if(fclose(f))okay=0;
    printf("{\"status\":\"%s\",\"preset\":%u,\"name\":",okay?"PASS":"FAIL",preset);json_string(synth_preset_name(preset));
    printf(",\"sample_rate_hz\":48000,\"channels\":2,\"frames\":%u,\"seed\":%u,\"block_frames\":%u,\"peak_float\":%.12g,\"rms_float\":%.12g,\"dc_left\":%.12g,\"dc_right\":%.12g,\"max_sample_step\":%.12g,\"invalid\":%u,\"clipped\":%u,\"nonzero_samples\":%u,\"evidence_class\":\"NATIVE-OFFLINE-AUDIO\"}\n",frames,seed,block,peak,sqrt(energy/(2*frames)),dc[0]/frames,dc[1]/frames,delta,invalid,clipped,nonzero);
    return okay?0:1;
}
static int benchmark(void) {
    const unsigned blocks[]={48,96,128,256}, voices[]={1,2,4,8,16};
    float pcm[512];volatile float witness=0;
    puts("preset,block_frames,requested_notes,active_start,active_end,trial,blocks,ns_per_frame,p50_block_ns,p95_block_ns,p99_block_ns,max_block_ns,rendered_frames,audio_duration_seconds,max_abs_sample");
    for(unsigned p=0;p<synth_preset_count();++p)for(unsigned b=0;b<4;++b)for(unsigned v=0;v<5;++v)for(unsigned trial=0;trial<3;++trial) {
        synth_init(20261128);synth_set_preset(p);
        for(unsigned i=0;i<voices[v];++i)synth_note_on((uint8_t)(48+i*2),(uint8_t)(100-i));
        for(unsigned i=0;i<10;++i)synth_render(pcm,blocks[b]);
        unsigned initial=synth_active_voices();double timing[256],total=0,peak=0;
        for(unsigned i=0;i<256;++i) {
            double start=clock_ns();synth_render(pcm,blocks[b]);double elapsed=clock_ns()-start;
            if(!isfinite(elapsed)||elapsed<0){fprintf(stderr,"invalid benchmark clock interval\n");return 1;}
            timing[i]=elapsed;total+=elapsed;witness+=pcm[0]*0.000001f;
            /* Validate outside the timed interval; output inspection is not
             * claimed as part of the engine render-loop cost. */
            for(unsigned sample=0;sample<blocks[b]*2u;++sample){
                double value=fabs((double)pcm[sample]);
                if(!isfinite(value)||value>0.801){fprintf(stderr,"invalid benchmark PCM\n");return 1;}
                if(value>peak)peak=value;
            }
        }
        unsigned end=synth_active_voices();qsort(timing,256,sizeof(double),compare_double);
        printf("%u,%u,%u,%u,%u,%u,256,%.9g,%.9g,%.9g,%.9g,%.9g,%u,%.9g,%.9g\n",p,blocks[b],voices[v],initial,end,trial,total/(256*blocks[b]),.5*(timing[127]+timing[128]),timing[243],timing[253],timing[255],256u*blocks[b],(double)(256u*blocks[b])/SYNTH_SAMPLE_RATE,peak);
    }
    if(!isfinite(witness))return 1;
    return 0;
}
int main(int argc,char **argv) {
    if(argc<2)return 2;
    synth_init(20261128);
    if(!strcmp(argv[1],"info")) {
        printf("{\"sample_rate_hz\":48000,\"state_bytes\":%zu,\"presets\":[",synth_state_bytes());
        for(unsigned p=0;p<synth_preset_count();++p){if(p)putchar(',');json_string(synth_preset_name(p));}
        puts("]}");return 0;
    }
    if(!strcmp(argv[1],"demo"))return render(argc,argv);
    if(!strcmp(argv[1],"benchmark"))return benchmark();
    if(!strcmp(argv[1],"calibration"))return calibration();
    return 2;
}
