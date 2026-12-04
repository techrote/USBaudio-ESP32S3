#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include "audio_queue.h"
#include "control.h"
static audio_queue_t q;
static void *producer(void *unused) {
    (void)unused;
    for(unsigned n=0;n<100000;++n) {
        audio_packet_t p={.epoch=1};
        for(unsigned i=0;i<AUDIO_PACKET_SAMPLES;++i)p.pcm[i]=(int16_t)(n%30000);
        while(!audio_queue_push(&q,&p)) { }
    }
    return NULL;
}
int main(void) {
    unsigned checks=0;
#define CHECK(x) do {assert(x);++checks;} while(0)
    audio_queue_init(&q); int16_t pcm[AUDIO_PACKET_SAMPLES];
    CHECK(!audio_queue_pop(&q,1,pcm));
    for(unsigned i=0;i<AUDIO_PACKET_SAMPLES;++i)CHECK(pcm[i]==0);
    audio_packet_t p={.epoch=1};
    for(unsigned i=0;i<AUDIO_QUEUE_PACKETS;++i)CHECK(audio_queue_push(&q,&p));
    CHECK(!audio_queue_push(&q,&p));
    CHECK(!audio_queue_pop(&q,2,pcm)); /* bounded rejection of all stale packets */
    CHECK(audio_queue_count(&q)==0);
    atomic_store(&q.head,UINT32_MAX-3);atomic_store(&q.tail,UINT32_MAX-3);
    for(unsigned i=0;i<20;++i) { CHECK(audio_queue_push(&q,&p));CHECK(audio_queue_pop(&q,1,pcm)); }
    audio_queue_init(&q);pthread_t thread; CHECK(pthread_create(&thread,NULL,producer,NULL)==0);
    for(unsigned n=0;n<100000;++n) {
        while(!audio_queue_pop(&q,1,pcm)) { }
        for(unsigned i=0;i<AUDIO_PACKET_SAMPLES;++i)CHECK(pcm[i]==(int16_t)(n%30000));
    }
    CHECK(pthread_join(thread,NULL)==0);
    synth_event_t e={0};uint8_t midi[4]={9,0x90,60,100};
    CHECK(synth_midi_decode(midi,&e) && e.kind==EVENT_NOTE_ON && e.a==60 && e.b==100);
    midi[3]=0; CHECK(synth_midi_decode(midi,&e) && e.kind==EVENT_NOTE_OFF);
    midi[0]=0x19; CHECK(!synth_midi_decode(midi,&e));
    midi[0]=9;midi[1]=0x91; CHECK(!synth_midi_decode(midi,&e));
    midi[1]=0x90;midi[2]=255; CHECK(!synth_midi_decode(midi,&e));
    for(unsigned cin=0;cin<16;++cin)for(unsigned status=0;status<256;++status) {
        uint8_t packet[4]={(uint8_t)cin,(uint8_t)status,60,64};
        bool okay=synth_midi_decode(packet,&e);
        if(okay) CHECK((status==0x80||status==0x90||status==0xb0) && cin==(status>>4));
        else ++checks;
    }
    uint8_t response[14],mute=0;int16_t volume=0;
    CHECK(synth_uac_get(4,1,0,1,4,mute,volume,response)==4);
    CHECK(response[0]==0x80 && response[1]==0xbb && response[2]==0 && response[3]==0);
    CHECK(synth_uac_get(4,1,0,2,14,mute,volume,response)==14);
    CHECK(response[0]==1 && response[1]==0 && response[2]==0x80 && response[6]==0x80);
    CHECK(synth_uac_get(4,1,0,2,2,mute,volume,response)==2);
    CHECK(synth_uac_get(2,2,0,2,8,mute,volume,response)==8);
    CHECK(response[2]==0 && response[3]==0xc4 && response[6]==0 && response[7]==1);
    uint8_t goodvol[2]={0,0xf4};
    CHECK(synth_uac_set(2,2,0,1,goodvol,2,&mute,&volume) && volume==-12*256);
    for(unsigned ch=1;ch<256;++ch) {
        CHECK(!synth_uac_set(2,2,(uint8_t)ch,1,goodvol,2,&mute,&volume));
        CHECK(synth_uac_get(2,2,(uint8_t)ch,1,2,mute,volume,response)==0);
    }
    uint8_t rate[4]={0x80,0xbb,0,0}; CHECK(!synth_uac_set(4,1,0,1,rate,4,&mute,&volume));
    uint8_t bad[2]={0xff,0xff};CHECK(!synth_uac_set(2,2,0,1,bad,2,&mute,&volume));
    bad[0]=0;bad[1]=0x80;CHECK(!synth_uac_set(2,2,0,1,bad,2,&mute,&volume));
    bad[0]=1;CHECK(synth_uac_set(2,1,0,1,bad,1,&mute,&volume) && mute==1);
    bad[0]=2;CHECK(!synth_uac_set(2,1,0,1,bad,1,&mute,&volume));
    printf("{\"status\":\"PASS\",\"assertions\":%u,\"concurrent_packets\":100000,\"midi_cases\":4096}\n",checks);
    return 0;
}
