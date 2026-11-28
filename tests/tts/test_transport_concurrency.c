#include "transport_core.h"
#include <assert.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>

#define ITERATIONS 20000u
static tts_transport_t t;
static _Atomic uint32_t completed;

static void pump_usb(void){
    tts_transport_completion_t c;
    while(tts_transport_tx_space(&t) && tts_transport_completion_pop(&t,&c)){
        assert(tts_transport_tx_enqueue(&t,c.session,c.text));
    }
    const uint8_t *p; size_t n;
    while(tts_transport_tx_peek(&t,&p,&n)){
        (void)p;
        size_t take=n>5u?5u:n;
        tts_transport_tx_consume(&t,take);
    }
}

static void *usb_thread(void *arg){
    (void)arg;
    const char *line="HELP\n";
    for(uint32_t i=0;i<ITERATIONS;++i){
        while(i >= atomic_load_explicit(&completed,memory_order_acquire) + 3u){pump_usb();sched_yield();}
        for(const char *p=line;*p;++p){
            while(!tts_transport_can_accept_rx(&t)){pump_usb();sched_yield();}
            assert(tts_transport_rx_byte(&t,(uint8_t)*p));
            pump_usb();
        }
    }
    while(atomic_load_explicit(&completed,memory_order_acquire)<ITERATIONS){pump_usb();sched_yield();}
    for(unsigned i=0;i<100u;++i)pump_usb();
    return NULL;
}

static void *synth_thread(void *arg){
    (void)arg;
    uint32_t expected=1u;
    while(expected<=ITERATIONS){
        if(!tts_transport_completion_space(&t)){sched_yield();continue;}
        tts_transport_command_t c;
        if(!tts_transport_command_pop(&t,&c)){sched_yield();continue;}
        assert(c.id==expected);
        assert(!strcmp(c.text,"HELP"));
        char response[96];
        snprintf(response,sizeof(response),"OK id=%u HELP\r\n",(unsigned)c.id);
        while(!tts_transport_completion_push(&t,c.session,c.id,response))sched_yield();
        atomic_store_explicit(&completed,expected,memory_order_release);
        ++expected;
    }
    return NULL;
}

int main(void){
    tts_transport_init(&t); atomic_init(&completed,0u);
    pthread_t a,b; assert(!pthread_create(&a,NULL,usb_thread,NULL)); assert(!pthread_create(&b,NULL,synth_thread,NULL));
    assert(!pthread_join(a,NULL)); assert(!pthread_join(b,NULL));
    assert(atomic_load(&completed)==ITERATIONS);
    assert(tts_transport_busy_rejects(&t)==0u);
    assert(tts_transport_line_rejects(&t)==0u);
    assert(tts_transport_stale_commands(&t)==0u);
    assert(tts_transport_stale_completions(&t)==0u);
    puts("transport_concurrency PASS");
    return 0;
}
