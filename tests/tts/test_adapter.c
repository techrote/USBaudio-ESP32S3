/* Exercise the production firmware adapter with deterministic host USB/RTOS
 * doubles. This is callback/ownership evidence, not a physical USB test. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../../support/tts-uac-cdc/adapter.c"

static bool mock_active, rotate_on_start, rotate_on_render;
static const char *rx;
static char tx[16384];
static size_t tx_used;
static uint32_t write_limit=3u;
static int16_t captured[TTS_AUDIO_PACKET_SAMPLES];
static unsigned flushes;

void tud_cdc_read_flush(void){rx=NULL;++flushes;}
bool tud_cdc_write_clear(void){tx_used=0;tx[0]=0;return true;}
bool tud_cdc_connected(void){return atomic_load(&cdc_dtr);}
uint32_t tud_cdc_write_available(void){return write_limit?64u:0u;}
uint32_t tud_cdc_write(const void *data,uint32_t size){if(size>write_limit)size=write_limit;assert(tx_used+size<sizeof(tx));memcpy(tx+tx_used,data,size);tx_used+=size;tx[tx_used]=0;return size;}
uint32_t tud_cdc_write_flush(void){return 0;}
uint32_t tud_cdc_available(void){return rx&&*rx?1u:0u;}
int32_t tud_cdc_read_char(void){return rx&&*rx?(unsigned char)*rx++:-1;}
uint16_t tud_audio_write(const void *data,uint16_t size){assert(size==sizeof(captured));memcpy(captured,data,size);return size;}
static void replace_client(void){tud_cdc_line_state_cb(0,false,false);tud_cdc_line_state_cb(0,true,false);}
void tts_engine_binding_init(void){mock_active=false;}
bool tts_engine_binding_start(const tts_plan_t *p,const tts_control_settings_t *s){(void)s;assert(p->count);mock_active=true;if(rotate_on_start){rotate_on_start=false;replace_client();}return true;}
size_t tts_engine_binding_render(float *mono,size_t n){for(size_t i=0;i<n;++i)mono[i]=mock_active?0.25f:0.0f;if(rotate_on_render){rotate_on_render=false;replace_client();}return n;}
void tts_engine_binding_cancel(void){mock_active=false;}
bool tts_engine_binding_active(void){return mock_active;}
size_t tts_engine_binding_state_bytes(void){return 1;}
const char *tts_engine_binding_name(void){return "mock";}
static void pump(void){for(unsigned i=0;i<400;++i)usb_service();}
static void send(const char *s){assert(!rx||!*rx);rx=s;pump();assert(!rx||!*rx);}
static void receive(bool expect_audio){assert(tud_audio_tx_done_isr(0,0,0,0,1));for(unsigned i=0;i<TTS_AUDIO_PACKET_SAMPLES;++i)assert(expect_audio?captured[i]!=0:captured[i]==0);}
static void step(void){synth_step();pump();}
int main(void){
    app_main();tud_mount_cb();tud_cdc_line_state_cb(0,true,false);
    tusb_control_request_t alt={.wIndex=1,.wValue=1};assert(tud_audio_set_itf_cb(0,&alt));
    send("SAY hello\n");step();assert(strstr(tx,"ACK id=1 ADMITTED\r\n"));assert(strstr(tx,"OK id=1 SAY"));receive(true);
    /* Rotate while an admitted old-session command is starting. The old
     * command must not relabel its audio with the new session's generation. */
    rotate_on_start=true;send("SAY old\n");step();receive(false);step();receive(false);assert(!mock_active);assert(!strstr(tx,"OK id=2"));
    rotate_on_start=true;send("PHON AA1\n");step();receive(false);assert(!mock_active);
    send("PHON AA1\n");step();assert(mock_active);receive(true);
    rotate_on_render=true;step();receive(false);step();receive(false);assert(!mock_active);
    send("SAY newer\n");step();receive(true);
    /* Stream transitions pause without replacing the session or engine. */
    uint32_t session=tts_transport_session(&transport),gen=tts_transport_utterance(&transport);synth_step();tud_suspend_cb(false);receive(false);assert(mock_active);tud_resume_cb();step();receive(true);assert(session==tts_transport_session(&transport)&&gen==tts_transport_utterance(&transport));
    synth_step();assert(tud_audio_set_itf_close_ep_cb(0,&alt));receive(false);assert(tud_audio_set_itf_cb(0,&alt));step();receive(true);
    send("CANCEL\n");step();receive(false);assert(!mock_active);assert(strstr(tx,"app_queue_invalidated=1 usb_fifo_recall=0"));
    send("RATE 999\n");step();receive(false);assert(strstr(tx," RANGE\r\n"));
    /* Retained TX, malformed/pressure rejection and partial input isolation. */
    send("HELP\nHELP\nHELP\nHELP\nHELP\n");assert(strstr(tx," BUSY\r\n"));for(unsigned i=0;i<4;++i){step();receive(false);}send("SAY partial");replace_client();send("STATUS\n");step();receive(false);assert(strstr(tx," STATUS engine=mock"));assert(!strstr(tx,"SAY units="));
    for(unsigned i=0;i<100;++i){replace_client();send("SAY repeat\n");step();receive(true);replace_client();step();receive(false);}
    tud_umount_cb();step();receive(false);assert(!mock_active);tud_mount_cb();tud_cdc_line_state_cb(0,true,false);assert(tud_audio_set_itf_cb(0,&alt));send("SAY reconnect\n");step();receive(true);
    assert(flushes>=400u);assert(!atomic_load(&completion_push_failures));assert(!atomic_load(&audio_push_failures));
    puts("adapter callbacks PASS");return 0;
}
