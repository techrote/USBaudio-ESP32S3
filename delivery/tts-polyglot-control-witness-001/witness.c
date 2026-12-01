/* Actual production adapter, transport, frontend, POLYGLOT binding and core.
 * Host USB/RTOS doubles only. A successful exit means the known defect was
 * reproduced, NOT that the firmware or its physical USB behavior passed. */
#define TTS_ENGINE_CONTROL 1
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../../support/tts-uac-cdc/adapter.c"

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
int32_t tud_cdc_read_char(void){return rx&&*rx?(unsigned char)*rx++:-1;}
uint16_t tud_audio_write(const void *p,uint16_t n){
    assert(n==sizeof captured);memcpy(captured,p,n);return n;
}
static void pump(void){for(unsigned i=0;i<100;++i)usb_service();}
static void step(void){synth_step();pump();}
static void send(const char *s){
    assert(!rx||!*rx);used=0;tx[0]=0;rx=s;pump();assert(!rx||!*rx);step();
    assert(strstr(tx,"ACK id="));printf("command=%sresponse=%s",s,tx);
}
static unsigned receive(void){
    assert(tud_audio_tx_done_isr(0,0,0,0,1));
    unsigned count=0;
    for(unsigned i=0;i<TTS_AUDIO_PACKET_SAMPLES;++i)count+=captured[i]!=0;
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
    send(command);
    assert(strstr(tx,"OK id=")&&strstr(tx,name));
    unsigned n=audio_window();
    printf("WITNESS scenario=%s generation_before=%u generation_after=%u session=%u engine_session=%u engine_generation=%u active=%u nonzero=%u\n",
           scenario,(unsigned)before,(unsigned)tts_transport_utterance(&transport),
           (unsigned)tts_transport_session(&transport),(unsigned)engine_session,
           (unsigned)engine_generation,(unsigned)tts_engine_binding_active(),n);
    assert(tts_transport_utterance(&transport)==before);
    assert(!tts_engine_binding_active()&&n==0);
}
int main(int argc,char **argv){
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
    /* A separate direct production-binding control confirms that the exact
     * custom command can synthesize nonzero samples without the adapter. */
    char direct[128];float mono[768];unsigned n=0;
    assert(tts_engine_binding_control(phon?"PGPHON AA1":"PGSAY hello",direct,sizeof direct));
    assert(!strncmp(direct,"OK ",3));
    assert(tts_engine_binding_render(mono,768)==768);
    for(unsigned i=0;i<768;++i)n+=mono[i]!=0.f;
    assert(n>0);tts_engine_binding_cancel();
    printf("direct-binding nonzero=%u; DEFECT REPRODUCED (host callback witness only)\n",n);
    return 0;
}
