#define _POSIX_C_SOURCE 200809L
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
/* Independent matched recurrence experiment. Both layouts implement the same
 * 64 complex modes and accumulation order. Neither is S3 SIMD evidence. */
#define MODES 64
typedef struct { float x,y,a,b,pan; } Mode;
typedef struct { float x[MODES],y[MODES],a[MODES],b[MODES],pan[MODES]; } Bank;
static volatile float sink;
static double now(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t);
    return (double)t.tv_sec+1e-9*t.tv_nsec;
}
static void initialize(Mode *aos,Bank *soa) {
    for(unsigned i=0;i<MODES;++i) {
        double w=6.2831853071795864769*(110+19*i)/48000;
        aos[i]=(Mode){.x=0,.y=-.01f,.a=(float)(.9999*cos(w)),.b=(float)(.9999*sin(w)),.pan=.5f+(float)i/128};
        soa->x[i]=aos[i].x;soa->y[i]=aos[i].y;soa->a[i]=aos[i].a;soa->b[i]=aos[i].b;soa->pan[i]=aos[i].pan;
    }
}
static float aos_step(Mode *m) {
    float out=0;
    for(unsigned i=0;i<MODES;++i) {
        out+=m[i].x*m[i].pan;
        float nx=m[i].a*m[i].x-m[i].b*m[i].y;
        m[i].y=m[i].b*m[i].x+m[i].a*m[i].y;m[i].x=nx;
    }
    return out;
}
static float soa_step(Bank *m) {
    float out=0;
    for(unsigned i=0;i<MODES;++i) {
        out+=m->x[i]*m->pan[i];
        float nx=m->a[i]*m->x[i]-m->b[i]*m->y[i];
        m->y[i]=m->b[i]*m->x[i]+m->a[i]*m->y[i];m->x[i]=nx;
    }
    return out;
}
int main(void) {
    Mode aos[MODES];Bank soa;initialize(aos,&soa);
    double error=0;
    for(unsigned i=0;i<48000;++i) {
        double e=fabs(aos_step(aos)-soa_step(&soa));if(e>error)error=e;
    }
    if(error!=0)return 1;
    printf("{\"specimen\":\"SYN-03A\",\"scope\":\"native_x86_not_S3\",\"modes\":64,\"frames_per_repeat\":48000,\"max_output_difference\":%.9g,\"layout_bytes_each\":%zu,\"repeats\":[",error,sizeof(soa));
    /* Short equal-energy trials avoid measuring an artificial denormal tail.
     * Alternate execution order to expose rather than bake in order bias. */
    for(unsigned r=0;r<9;++r) {
        double ta,tb;float sa=0,sb=0;initialize(aos,&soa);
        if(r&1u) {
            double start=now();for(unsigned n=0;n<48000;++n)sb+=soa_step(&soa);tb=now()-start;sink=sb;
            start=now();for(unsigned n=0;n<48000;++n)sa+=aos_step(aos);ta=now()-start;sink=sa;
        }else {
            double start=now();for(unsigned n=0;n<48000;++n)sa+=aos_step(aos);ta=now()-start;sink=sa;
            start=now();for(unsigned n=0;n<48000;++n)sb+=soa_step(&soa);tb=now()-start;sink=sb;
        }
        printf("%s{\"aos_seconds\":%.9f,\"soa_seconds\":%.9f,\"checksum_equal\":%s}",r?",":"",ta,tb,sa==sb?"true":"false");
        if(sa!=sb)return 1;
    }
    printf("],\"target_timing\":\"NOT-RUN\"}\n");return 0;
}
