/* Production-path regression, informed by the isolated callback witness at
 * 546d5d22de8e587c2816649efba49607ab5aeec2. Actual C adapter, transport,
 * binding and engine; host USB/RTOS doubles only, not physical acceptance. */
#define TTS_ENGINE_CONTROL 1
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../../../support/tts-uac-cdc/adapter.c"
#include "pg_default.h"

static const char *rx;
static char tx[32768];
static size_t used;
static int16_t captured[TTS_AUDIO_PACKET_SAMPLES];
void tud_cdc_read_flush(void){rx=NULL;}
bool tud_cdc_write_clear(void){used=0;tx[0]=0;return true;}
bool tud_cdc_connected(void){return atomic_load(&cdc_dtr);}
uint32_t tud_cdc_write_available(void){return 128;}
uint32_t tud_cdc_write(const void *p,uint32_t n){
    assert(used+n<sizeof tx);memcpy(tx+used,p,n);used+=n;tx[used]=0;return n;
}
uint32_t tud_cdc_write_flush(void){return 0;}
uint32_t tud_cdc_available(void){return rx&&*rx;}
int32_t tud_cdc_read_char(void){
    if(!rx||!*rx)return -1;
    int32_t byte=(unsigned char)*rx++;
    if(!*rx)rx=NULL; /* release borrowed command buffer at complete consumption */
    return byte;
}
uint16_t tud_audio_write(const void *p,uint16_t n){
    assert(n==sizeof captured);memcpy(captured,p,n);return n;
}
static void pump(void){for(unsigned i=0;i<100;++i)usb_service();}
static void step(void){synth_step();pump();}
static void send(const char *s){
    assert(!rx);assert(s&&*s);used=0;tx[0]=0;rx=s;
    if(!strncmp(s,"PGDATA ",7))
        printf("sending=PGDATA decoded_bytes=%u\n",(unsigned)(strcspn(s+7,"\r\n")/2u));
    else printf("sending=%s",s);
    pump();assert(!rx);step();
    assert(strstr(tx,"ACK id="));printf("response=%s",tx);
}
static unsigned receive(void){
    assert(tud_audio_tx_done_isr(0,0,0,0,1));
    unsigned count=0, sentinel=0;
    for(unsigned i=0;i<TTS_AUDIO_PACKET_SAMPLES;++i){
        count+=captured[i]!=0; sentinel+=captured[i]==12345;
    }
    assert(sentinel==0);
    return count;
}
static unsigned audio_window(void){
    unsigned n=receive();
    for(unsigned i=1;i<16;++i){step();n+=receive();}
    return n;
}
static void open_stream(void){
    tusb_control_request_t alt={.wIndex=1,.wValue=1};
    assert(tud_audio_set_itf_cb(0,&alt));
}
static void positive_shared(void){
    uint32_t before=tts_transport_utterance(&transport);
    send("PHON AA1\n");assert(strstr(tx," PHON units="));
    unsigned n=audio_window();
    printf("shared generation_before=%u generation_after=%u nonzero=%u\n",
           (unsigned)before,(unsigned)tts_transport_utterance(&transport),n);
    assert(tts_transport_utterance(&transport)!=before);
    assert(tts_engine_binding_active()&&n>0);
}
static void custom(const char *command,const char *name,const char *scenario){
    uint32_t before=tts_transport_utterance(&transport);
    uint32_t stale_before=atomic_load(&stale_audio_packets);
    tts_audio_packet_t old={.stream_epoch=atomic_load(&stream_epoch),
                            .utterance_generation=before};
    for(unsigned i=0;i<TTS_AUDIO_PACKET_SAMPLES;++i)old.pcm[i]=12345;
    assert(tts_audio_queue_push(&audio_queue,&old));
    atomic_store(&cancel_silence_pending,true);
    send(command);
    assert(strstr(tx,"OK id=")&&strstr(tx,name));
    unsigned n=audio_window();
    printf("WITNESS scenario=%s generation_before=%u generation_after=%u session=%u engine_session=%u engine_generation=%u active=%u nonzero=%u\n",
           scenario,(unsigned)before,(unsigned)tts_transport_utterance(&transport),
           (unsigned)tts_transport_session(&transport),(unsigned)engine_session,
           (unsigned)engine_generation,(unsigned)tts_engine_binding_active(),n);
    assert(tts_transport_utterance(&transport)!=before);
    assert(engine_session==tts_transport_session(&transport));
    assert(engine_generation==tts_transport_utterance(&transport));
    assert(tts_engine_binding_active()&&n>0);
    assert(atomic_load(&stale_audio_packets)>stale_before);
    assert(!atomic_load(&cancel_silence_pending));
}
static uint16_t compiled_phone_duration_ms(const char *symbol){
    for(unsigned i=0;i<pg_default[4];++i){
        const uint8_t *phone=pg_default+12u+16u*i;
        if(!strcmp((const char*)phone,symbol))
            return (uint16_t)(phone[6]|((uint16_t)phone[7]<<8));
    }
    return 0;
}
static void shared_replacement_does_not_resume_custom(void){
    custom("PGPHON AA1 AA1 AA1 AA1\n"," PGPHON units=",
           "long-custom-before-shared-replacement");
    uint32_t before=tts_transport_utterance(&transport);
    send("PHON AE1\n");assert(strstr(tx," PHON units=1"));
    assert(tts_transport_utterance(&transport)!=before);
    assert(audio_window()>0);
    const uint16_t duration_ms=compiled_phone_duration_ms("AE");
    assert(duration_ms>=16u);
    const uint32_t shared_frames=(uint32_t)duration_ms*TTS_AUDIO_PACKET_FRAMES;
    const unsigned shared_blocks=(unsigned)((shared_frames+TTS_AUDIO_PACKET_FRAMES-1u)/
                                            TTS_AUDIO_PACKET_FRAMES);
    assert(shared_blocks>=16u);
    /* send() plus audio_window() have rendered 16 blocks. Render through the
     * profile-derived end and one boundary block that advances the engine to
     * idle; a surviving long custom utterance must still be active here. */
    const unsigned finish_blocks=shared_blocks-16u+1u;
    for(unsigned i=0;i<finish_blocks;++i){step();(void)receive();}
    printf("replacement profile_duration_ms=%u boundary_blocks=%u active=%u\n",
           (unsigned)duration_ms,shared_blocks+1u,
           (unsigned)tts_engine_binding_active());
    assert(!tts_engine_binding_active());
    for(unsigned i=0;i<16u;++i){step();assert(receive()==0);}
}
static void control(const char *command,const char *expect){
    uint32_t generation=tts_transport_utterance(&transport);
    send(command);assert(strstr(tx,expect));
    assert(tts_transport_utterance(&transport)==generation);
    assert(receive()==0);
}
static void upload(bool corrupt){
    char command[384], expected[128];
    snprintf(command,sizeof command,"PGBEGIN %u\n",(unsigned)sizeof pg_default);
    snprintf(expected,sizeof expected," PGBEGIN bytes=%u",(unsigned)sizeof pg_default);
    control(command,expected);
    for(size_t start=0;start<sizeof pg_default;start+=160){
        size_t n=sizeof pg_default-start;if(n>160)n=160;
        memcpy(command,"PGDATA ",7);
        for(size_t i=0;i<n;i++){
            unsigned x=pg_default[start+i];
            if(corrupt&&start+i==sizeof pg_default-1)x^=1u;
            snprintf(command+7+2*i,3,"%02x",x);
        }
        command[7+2*n]='\n';command[8+2*n]='\0';
        snprintf(expected,sizeof expected," PGDATA received=%u remaining=%u",(unsigned)(start+n),(unsigned)(sizeof pg_default-start-n));
        control(command,expected);
    }
    if(corrupt)control("PGCOMMIT\n"," PROFILE_INVALID");
    else {
        snprintf(expected,sizeof expected," PGCOMMIT phones=%u rules=%u",(unsigned)pg_default[4],(unsigned)pg_default[5]);
        control("PGCOMMIT\n",expected);
    }
    snprintf(expected,sizeof expected," PGSTATUS phones=%u rules=%u staging=0 received=0 expected=0",(unsigned)pg_default[4],(unsigned)pg_default[5]);
    control("PGSTATUS\n",expected);
}
int main(int argc,char **argv){
    assert(setvbuf(stdout,NULL,_IONBF,0)==0);
    assert(argc==2);
    const bool phon=!strcmp(argv[1],"phon");
    assert(phon||!strcmp(argv[1],"text"));
    const char *command=phon?"PGPHON AA1\n":"PGSAY hello\n";
    const char *name=phon?" PGPHON units=":" PGSAY units=";
    app_main();tud_mount_cb();tud_cdc_line_state_cb(0,true,false);open_stream();
    custom(command,name,"first-mounted");
    positive_shared();
    send("PGBEGIN 12\n");assert(strstr(tx," BUSY\r\n"));(void)receive();
    send("CANCEL\n");assert(strstr(tx," CANCEL generation="));assert(receive()==0);
    send("PGBEGIN 4\n");assert(strstr(tx," PROFILE_SIZE\r\n"));assert(receive()==0);
    custom(command,name,"after-cancel");
    positive_shared();
    tud_umount_cb();tud_mount_cb();tud_cdc_line_state_cb(0,true,false);open_stream();
    custom(command,name,"after-reconnect");
    positive_shared();
    send("CANCEL\n");assert(receive()==0);
    control("PGBEGIN 12\n"," PGBEGIN bytes=12");
    control("PGDATA 50475031\n"," PGDATA received=4 remaining=8");
    send("CANCEL\n");assert(strstr(tx," CANCEL generation="));assert(receive()==0);
    control("PGSTATUS\n"," phones=40 rules=36 staging=0 received=0 expected=0");
    control("PGDATA 50475031\n"," PROFILE_STATE");
    control("PGBEGIN 12\n"," PGBEGIN bytes=12");
    control("PGCOMMIT\n"," PROFILE_INCOMPLETE");
    control("PGBEGIN 12\n"," PGBEGIN bytes=12");
    control("PGABORT\n"," PGABORT");
    upload(false);upload(true);
    custom(command,name,"after-upload-and-crc-rejection");
    send("CANCEL\n");assert(receive()==0);
    shared_replacement_does_not_resume_custom();
    /* Deterministic direct production-binding and stale-session controls. */
    char direct[128];float mono[768];unsigned n=0;
    assert(tts_engine_binding_control(phon?"PGPHON AA1":"PGSAY hello",direct,sizeof direct)==TTS_CONTROL_STARTED);
    assert(!strncmp(direct,"OK ",3));
    assert(tts_engine_binding_render(mono,768)==768);
    for(unsigned i=0;i<768;++i)n+=mono[i]!=0.f;
    assert(n>0);tts_engine_binding_cancel();
    tts_transport_command_t stale={.session=tts_transport_session(&transport)};
    assert(tts_engine_binding_control(phon?"PGPHON AA1":"PGSAY hello",direct,sizeof direct)==TTS_CONTROL_STARTED);
    terminate_control_session();
    uint32_t generation=tts_transport_utterance(&transport), ignored=0;
    assert(!adopt_started_utterance(&stale,&ignored));
    assert(tts_transport_utterance(&transport)==generation);
    assert(!tts_engine_binding_active());
    printf("direct-binding nonzero=%u; PROPOSED CORRECTION PASS (host callback witness only)\n",n);
    return 0;
}
