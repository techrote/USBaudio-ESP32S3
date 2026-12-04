#define _POSIX_C_SOURCE 200809L
#include "../synth.h"
#include <math.h>
#include <stdio.h>
#include <time.h>
#ifndef PG_TABLE_BITS
#define PG_TABLE_BITS 10u
#endif
#ifndef PG_USE_LIBM_SINE
#define PG_USE_LIBM_SINE 0
#endif
static volatile float sink;
static double now(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t);
    return (double)t.tv_sec+1e-9*t.tv_nsec;
}
int main(void) {
    synth_init(1);
    float phases[4096];
    for(unsigned i=0;i<4096;++i)phases[i]=(float)i/4096+.000173f;
    double max_error=0, square=0;
    for(unsigned i=0;i<100003;++i) {
        float p=(float)i/100003;
        double e=phase_garden_sine_cycles(p)-sin(6.2831853071795864769*p);
        if(fabs(e)>max_error)max_error=fabs(e);
        square+=e*e;
    }
    for(unsigned i=0;i<100000;++i)sink=phase_garden_sine_cycles(phases[i&4095]);
    printf("{\"specimen\":\"SYN-02A\",\"scope\":\"native_x86_not_S3\",\"libm\":%d,\"table_entries\":%u,\"persistent_bytes\":%zu,\"lookup_max_error\":%.9g,\"lookup_rms_error\":%.9g,\"calls_per_repeat\":1048576,\"warmup_calls\":100000,\"repeat_seconds\":[",
           PG_USE_LIBM_SINE, PG_USE_LIBM_SINE?0u:(1u<<PG_TABLE_BITS),synth_state_bytes(),max_error,sqrt(square/100003));
    for(unsigned rep=0;rep<9;++rep) {
        float sum=0; double start=now();
        for(unsigned i=0;i<1048576;++i)sum+=phase_garden_sine_cycles(phases[i&4095]);
        double elapsed=now()-start;sink=sum;
        printf("%s%.9f",rep?",":"",elapsed);
    }
    printf("],\"target_timing\":\"NOT-RUN\"}\n");return 0;
}
