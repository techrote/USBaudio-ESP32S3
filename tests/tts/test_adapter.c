/* Exercise the production firmware adapter with deterministic host USB/RTOS
 * doubles. This is callback/ownership evidence, not a physical USB test. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define tts_transport_session tts_test_transport_session
#include "../../support/tts-uac-cdc/adapter.c"
#undef tts_transport_session
uint32_t tts_transport_session(const tts_transport_t *t);

static bool mock_active, rotate_on_start, rotate_on_render;
static bool suspend_on_session_snapshot;
static uint32_t mock_render_work_us=50u;
static const char *mock_name="mock";
static const char *rx;
static char tx[16384];
static size_t tx_used;
static uint32_t write_limit=3u;
static int16_t captured[TTS_AUDIO_PACKET_SAMPLES];
static unsigned flushes;

uint32_t tts_test_transport_session(const tts_transport_t *t){
    uint32_t session=atomic_load_explicit(&t->session,memory_order_acquire);
    if(suspend_on_session_snapshot){suspend_on_session_snapshot=false;tud_suspend_cb(false);}
    return session;
}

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
static void rotate_client_from_timer(void){replace_client();}
static void suspend_on_session_read_from_timer(void){suspend_on_session_snapshot=true;}
void tts_engine_binding_init(void){mock_active=false;}
bool tts_engine_binding_start(const tts_plan_t *p,const tts_control_settings_t *s){(void)s;assert(p->count);mock_active=true;if(rotate_on_start){rotate_on_start=false;replace_client();}return true;}
size_t tts_engine_binding_render(float *mono,size_t n){for(size_t i=0;i<n;++i)mono[i]=mock_active?0.25f:0.0f;tts_test_timer_us+=mock_render_work_us;if(rotate_on_render){rotate_on_render=false;replace_client();}return n;}
void tts_engine_binding_cancel(void){mock_active=false;}
bool tts_engine_binding_active(void){return mock_active;}
size_t tts_engine_binding_state_bytes(void){return 1;}
const char *tts_engine_binding_name(void){return mock_name;}
static void pump(void){for(unsigned i=0;i<1000;++i)usb_service();}
static void send(const char *s){assert(!rx||!*rx);rx=s;pump();assert(!rx||!*rx);}
static void receive(bool expect_audio){assert(tud_audio_tx_done_isr(0,0,0,0,1));for(unsigned i=0;i<TTS_AUDIO_PACKET_SAMPLES;++i)assert(expect_audio?captured[i]!=0:captured[i]==0);}
static void step(void){synth_step();pump();}
int main(void){
    app_main();tud_mount_cb();tud_cdc_line_state_cb(0,true,false);
    tusb_control_request_t alt={.wIndex=1,.wValue=1};assert(tud_audio_set_itf_cb(0,&alt));
    send("SAY hello\n");step();assert(strstr(tx,"ACK id=1 ADMITTED\r\n"));assert(strstr(tx,"OK id=1 SAY"));receive(true);
    assert(atomic_load(&render_calls)==1u);assert(atomic_load(&render_total_us)==51u);
    assert(atomic_load(&packet_build_calls)==1u);assert(atomic_load(&packet_build_total_us)==52u);
    assert(atomic_load(&packet_build_max_us)==52u);assert(atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls)==1u);
    assert(atomic_load(&say_phon_cmd_deq_to_first_app_enq_total_us)==53u);assert(!first_app_packet_pending);
    step();receive(true);assert(atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls)==1u);
    /* Rotate while an admitted old-session command is starting. The old
     * command must not relabel its audio with the new session's generation. */
    rotate_on_start=true;send("SAY old\n");step();receive(false);step();receive(false);assert(!mock_active);assert(!strstr(tx,"OK id=2"));
    rotate_on_start=true;send("PHON AA1\n");step();receive(false);assert(!mock_active);
    mock_render_work_us=2000u;send("PHON AA1\n");step();assert(mock_active);receive(true);
    assert(atomic_load(&packet_build_over_1ms)==1u);assert(atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls)==2u);
    mock_render_work_us=50u;
    uint32_t first_calls_before_inflight=atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls);
    send("SAY in-flight\n");tts_test_timer_hook=rotate_client_from_timer;tts_test_timer_hook_countdown=4u;
    step();assert(!first_app_packet_pending);
    assert(atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls)==first_calls_before_inflight);receive(false);
    uint32_t first_calls_before_epoch_window=atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls);
    send("SAY epoch-window\n");tts_test_timer_hook=suspend_on_session_read_from_timer;
    tts_test_timer_hook_countdown=4u;step();assert(!first_app_packet_pending);
    assert(atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls)==first_calls_before_epoch_window);
    assert(!atomic_load(&stream_active));receive(false);tud_resume_cb();
    rotate_on_render=true;step();receive(false);step();receive(false);assert(!mock_active);
    send("SAY newer\n");step();receive(true);
    /* Stream transitions pause without replacing the session or engine. */
    uint32_t session=tts_transport_session(&transport),gen=tts_transport_utterance(&transport);synth_step();tud_suspend_cb(false);receive(false);assert(mock_active);tud_resume_cb();step();receive(true);assert(session==tts_transport_session(&transport)&&gen==tts_transport_utterance(&transport));
    synth_step();assert(tud_audio_set_itf_close_ep_cb(0,&alt));receive(false);assert(tud_audio_set_itf_cb(0,&alt));step();receive(true);
    send("CANCEL\n");step();receive(false);assert(!mock_active);assert(strstr(tx,"app_queue_invalidated=1 usb_fifo_recall=0"));
    send("RATE 999\n");step();receive(false);assert(strstr(tx," RANGE\r\n"));
    /* Retained TX, malformed/pressure rejection and partial input isolation. */
    send("HELP\nHELP\nHELP\nHELP\nHELP\n");assert(strstr(tx," BUSY\r\n"));for(unsigned i=0;i<4;++i){step();receive(false);}send("SAY partial");replace_client();send("STATUS\n");step();receive(false);assert(strstr(tx," STATUS status_version=2 engine=mock"));
    assert(strstr(tx," app_queue_depth_approx=0 app_queue_high_water_bound="));assert(strstr(tx," packet_build_calls="));
    assert(strstr(tx," say_phon_first_packet_pending=0 heap_free="));assert(!strstr(tx,"SAY units="));
    for(unsigned i=0;i<100;++i){replace_client();send("SAY repeat\n");step();receive(true);replace_client();step();receive(false);}
    tud_umount_cb();step();receive(false);assert(!mock_active);tud_mount_cb();tud_cdc_line_state_cb(0,true,false);assert(tud_audio_set_itf_cb(0,&alt));send("SAY reconnect\n");step();receive(true);
    /* A valid command waits for queue room; CANCEL resets its first-packet
     * event before stale application packets are drained. */
    tts_audio_packet_t queued={0};queued.stream_epoch=atomic_load(&stream_epoch);
    queued.utterance_generation=tts_transport_utterance(&transport);
    for(unsigned i=0;i<TTS_AUDIO_QUEUE_PACKETS-2u;++i)assert(tts_audio_queue_push(&audio_queue,&queued));
    uint32_t first_calls=atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls);
    send("SAY pending\n");step();assert(first_app_packet_pending);
    assert(atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls)==first_calls);
    send("CANCEL\n");step();assert(!first_app_packet_pending);
    assert(atomic_load(&say_phon_cmd_deq_to_first_app_enq_calls)==first_calls);receive(false);

    /* The event is bound to the stream epoch: suspend invalidates it even
     * when the new queue packets carry the same utterance generation. */
    queued.stream_epoch=atomic_load(&stream_epoch);
    queued.utterance_generation=tts_transport_utterance(&transport);
    for(unsigned i=0;i<TTS_AUDIO_QUEUE_PACKETS-2u;++i)assert(tts_audio_queue_push(&audio_queue,&queued));
    send("SAY epoch\n");step();assert(first_app_packet_pending);
    uint32_t dropped=0;int16_t pcm[TTS_AUDIO_PACKET_SAMPLES];
    assert(!tts_audio_queue_pop(&audio_queue,atomic_load(&stream_epoch),
                                tts_transport_utterance(&transport),&dropped,pcm));
    assert(dropped==TTS_AUDIO_QUEUE_PACKETS-2u);
    queued.stream_epoch=atomic_load(&stream_epoch);
    queued.utterance_generation=tts_transport_utterance(&transport);
    for(unsigned i=0;i<TTS_AUDIO_QUEUE_PACKETS-2u;++i)assert(tts_audio_queue_push(&audio_queue,&queued));
    tud_suspend_cb(false);step();assert(!first_app_packet_pending);receive(false);

    assert(flushes>=400u);assert(!atomic_load(&completion_push_failures));assert(!atomic_load(&audio_push_failures));

    /* Worst-width counters verify the complete STATUS v2 record fits through
     * the adapter and transport without truncation. */
    const uint32_t max=UINT32_MAX;
    mock_name="TTS-02-lpc-speak";
    atomic_store(&transport.session,max);atomic_store(&transport.utterance_generation,max);
    transport.next_command_id=max;
    send("STATUS\n");
    atomic_store(&underflows,max);atomic_store(&packets,max);atomic_store(&stale_audio_packets,max);
    atomic_store(&parse_errors,max);atomic_store(&completion_push_failures,max);
    atomic_store(&audio_push_failures,max);atomic_store(&render_calls,max);
    atomic_store(&render_total_us,max);atomic_store(&render_max_us,max);atomic_store(&render_over_1ms,max);
    atomic_store(&render_le_100us,max);atomic_store(&render_le_250us,max);atomic_store(&render_le_500us,max);
    atomic_store(&render_le_750us,max);atomic_store(&render_le_1000us,max);
    atomic_store(&packet_build_calls,max);atomic_store(&packet_build_total_us,max);
    atomic_store(&packet_build_max_us,max);atomic_store(&packet_build_over_1ms,max);
    atomic_store(&clip_count,max);atomic_store(&fifo_short_writes,max);atomic_store(&cancel_count,max);
    atomic_store(&cancel_app_silence_max_packets,max);
    atomic_store(&say_phon_cmd_deq_to_first_app_enq_calls,max);
    atomic_store(&say_phon_cmd_deq_to_first_app_enq_total_us,max);
    atomic_store(&say_phon_cmd_deq_to_first_app_enq_max_us,max);
    atomic_store(&transport.busy_rejects,max);atomic_store(&transport.line_rejects,max);
    atomic_store(&transport.stale_commands,max);atomic_store(&transport.stale_completions,max);
    atomic_store(&transport.stale_tx,max);atomic_store(&transport.partial_writes,max);
    atomic_store(&transport.tx_blocks,max);
    settings.rate_percent=200;settings.pitch_cents=1200;settings.stress_percent=200;settings.voice=3;
    step();
    assert(!strstr(tx,"STATUS_TOO_LARGE"));
    const char *status=strstr(tx,"OK id=4294967295 STATUS status_version=2 engine=TTS-02-lpc-speak");
    assert(status);const char *line_end=strstr(status,"\r\n");assert(line_end);
    size_t status_bytes=(size_t)(line_end-status)+2u;
    assert(status_bytes+1u<=TTS_TRANSPORT_RESPONSE_BYTES);
    assert(strstr(status," state_bytes=1\r\n"));
    printf("STATUS v2 max-width line: %zu/%u bytes\n",status_bytes,TTS_TRANSPORT_RESPONSE_BYTES);
    puts("adapter callbacks PASS");return 0;
}
