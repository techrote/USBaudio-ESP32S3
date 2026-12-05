/* Execute the actual producer and MIDI task control flow. Fake external APIs
 * make scheduling deterministic; this does not emulate the ESP32 USB controller. */
#define _POSIX_C_SOURCE 200809L
#define SYNTH_ADAPTER_TEST 1
#include "../main.c"
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
#include <time.h>

static unsigned checks,failures,step,midi_ticks,delay_calls;
static int64_t fake_clock;
static unsigned selected_preset,reset_count,note_on_count,note_off_count,panic_count;
static unsigned demo_render_count,live_render_count,last_on_preset;
static unsigned event_log[256],log_count;
static bool note_active[128],engine_demo;
static uint32_t note_event_cost=250;
static bool inspect_panic_midpoint,inspect_same_serial_midpoint,midpoint_demo,midpoint_switch_pending;
static bool check_deferred_producer;
static uint32_t midpoint_generation,midpoint_seen,midpoint_seen_after;
static uint32_t midpoint_panic_count_before;
static unsigned deferred_render_count,deferred_panic_count;
static uint32_t deferred_event_head,deferred_event_tail,deferred_panic_sequence;
static panic_status_t midpoint_status;
static pending_mode_t midpoint_pending_mode;
static synth_fade_t midpoint_fade;
static uint8_t midi_input[256][4];
static unsigned midi_read,midi_write;
static int16_t last_usb_packet[AUDIO_PACKET_SAMPLES];
static unsigned usb_writes;
static unsigned renders_before_full;
static bool inject_restart,inject_defer_during_event_drain;
static bool inject_restart_panic;
static bool inject_panic_during_drain;
static unsigned panic_test_note_count;
static unsigned panic_test_panic_count;
static unsigned reopen_reset_count;
static unsigned reopen_panic_count;
static pthread_mutex_t concurrent_panic_mutex=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t concurrent_panic_cond=PTHREAD_COND_INITIALIZER;
static bool concurrent_panic_test,concurrent_panic_paused,concurrent_consumer_done;

static void check(int ok,const char *message) {
    ++checks;
    if(!ok){++failures;fprintf(stderr,"FAIL step %u: %s\n",step,message);}
}
void synth_adapter_test_panic_publication_midpoint(void) {
    if(concurrent_panic_test) {
        pthread_mutex_lock(&concurrent_panic_mutex);
        concurrent_panic_paused=true;
        pthread_cond_broadcast(&concurrent_panic_cond);
        while(!concurrent_consumer_done)
            pthread_cond_wait(&concurrent_panic_cond,&concurrent_panic_mutex);
        pthread_mutex_unlock(&concurrent_panic_mutex);
        return;
    }
    if(inspect_same_serial_midpoint) {
        inspect_same_serial_midpoint=false;
        midpoint_seen_after=midpoint_seen;
        check(atomic_load(&panic_serial)==midpoint_seen,
              "first panic publication midpoint has not advanced the serial");
        check(atomic_load(&panic_version)&1u,
              "first panic publication midpoint exposes an odd seqlock version");
        midpoint_status=apply_panic_barrier(midpoint_generation,&midpoint_seen_after,
            &midpoint_demo,&midpoint_switch_pending,&midpoint_pending_mode,&midpoint_fade);
        check(midpoint_status==PANIC_DEFER,
              "consumer defers when the first same-generation publication is odd and serial is unchanged");
        check(midpoint_seen_after==midpoint_seen&&midpoint_demo&&
              panic_count==midpoint_panic_count_before,
              "unchanged-serial in-progress publication cannot alter barrier or synth state");
        check(!panic_barrier_quiet(midpoint_seen),
              "event admission is closed while first panic publication is incomplete");
        return;
    }
    if(!inspect_panic_midpoint) return;
    inspect_panic_midpoint=false;
    midpoint_seen_after=midpoint_seen;
    midpoint_status=apply_panic_barrier(midpoint_generation,&midpoint_seen_after,
        &midpoint_demo,&midpoint_switch_pending,&midpoint_pending_mode,&midpoint_fade);
    check(midpoint_status==PANIC_DEFER,
          "consumer defers while a second same-generation panic publication is incomplete");
    check(midpoint_seen_after==midpoint_seen&&midpoint_demo&&
          panic_count==midpoint_panic_count_before,
          "incomplete publication cannot consume the prior committed barrier or alter synth state");
    check(!panic_barrier_quiet(midpoint_seen),
          "event admission is closed throughout an in-progress panic publication");
}
void synth_adapter_test_panic_deferred(void) {
    if(!check_deferred_producer) return;
    check_deferred_producer=false;
    check(demo_render_count+live_render_count==deferred_render_count,
          "deferred panic skips another synthesis render");
    check(audio_queue_count(&audio_queue)==0&&
          atomic_load(&event_tail)==deferred_event_tail&&
          atomic_load(&event_head)==deferred_event_head,
          "deferred panic neither enqueues audio nor consumes queued events");
    check(panic_count==deferred_panic_count,
          "deferred producer waits without applying a mixed panic snapshot");
    /* Complete the test publication so the bounded producer can exit on its
     * next deterministic tick. */
    check(atomic_load(&panic_serial)==deferred_panic_sequence,
          "producer defers while the panic serial still equals its seen value");
    atomic_store_explicit(&panic_serial,deferred_panic_sequence+1u,memory_order_seq_cst);
    atomic_store_explicit(&panic_version,2u,memory_order_seq_cst);
}
static unsigned sounding(void) {
    unsigned count=0;for(unsigned i=0;i<128;++i)count+=note_active[i];return count;
}
static void input(uint8_t cin,uint8_t status,uint8_t a,uint8_t b) {
    if(midi_write>=256)abort();
    midi_input[midi_write][0]=cin;midi_input[midi_write][1]=status;
    midi_input[midi_write][2]=a;midi_input[midi_write][3]=b;++midi_write;
}
static void run_midi(unsigned ticks) {midi_ticks=ticks;midi_task(NULL);}
void synth_adapter_test_before_events(uint32_t generation) {
    if(inject_defer_during_event_drain) {
        inject_defer_during_event_drain=false;
        atomic_store_explicit(&panic_version,1u,memory_order_seq_cst);
        atomic_store_explicit(&panic_generation,generation,memory_order_seq_cst);
        atomic_store_explicit(&panic_serial,1u,memory_order_seq_cst);
        deferred_panic_sequence=atomic_load(&panic_serial);
        deferred_render_count=demo_render_count+live_render_count;
        deferred_panic_count=panic_count;
        deferred_event_head=atomic_load(&event_head);
        deferred_event_tail=atomic_load(&event_tail);
        check_deferred_producer=true;
        return;
    }
    if(inject_restart_panic) {
        inject_restart_panic=false;
        next_stream(false);next_stream(true);
        input(11,0xb0,120,0);input(9,0x90,82,100);run_midi(1);
        check(generation!=atomic_load(&epoch),"new-generation panic is injected after stale DSP snapshot");
        return;
    }
    if(!inject_restart)return;
    inject_restart=false;
    next_stream(false);next_stream(true);
    input(9,0x90,72,100);run_midi(1);
    check(generation!=atomic_load(&epoch),"fixture injects an actual epoch change after the DSP snapshot");
}
bool synth_adapter_test_midi_tick(void) {
    if(!midi_ticks)return false;
    --midi_ticks;return true;
}
bool tud_midi_packet_read(uint8_t packet[4]) {
    if(midi_read==midi_write)return false;
    memcpy(packet,midi_input[midi_read++],4);return true;
}
int64_t esp_timer_get_time(void) {fake_clock+=10;return fake_clock;}
void vTaskDelay(uint32_t ticks) {++delay_calls;fake_clock+=1000*ticks;}
uint16_t tud_audio_write(const void *data,uint16_t len) {
    if(len!=sizeof(last_usb_packet))abort();
    memcpy(last_usb_packet,data,len);++usb_writes;return len;
}
bool tud_audio_buffer_and_schedule_control_xfer(uint8_t p,const tusb_control_request_t *r,const void *b,uint16_t n) {
    (void)p;(void)r;(void)b;(void)n;return true;
}
void tud_task(void) {}
int usb_new_phy(const usb_phy_config_t *c,usb_phy_handle_t *p) {(void)c;*p=NULL;return 0;}
bool tusb_init(unsigned p,const tusb_rhport_init_t *c) {(void)p;(void)c;return true;}
int xTaskCreatePinnedToCore(void (*e)(void *),const char *n,unsigned s,void *a,unsigned p,void *h,unsigned c) {
    (void)e;(void)n;(void)s;(void)a;(void)p;(void)h;(void)c;return pdPASS;
}
unsigned synth_preset_count(void) {return 6;}
void synth_init(uint32_t seed) {(void)seed;memset(note_active,0,sizeof(note_active));engine_demo=false;}
void synth_set_preset(unsigned p) {selected_preset=p;memset(note_active,0,sizeof(note_active));}
void synth_demo_reset(uint32_t seed) {
    (void)seed;++reset_count;engine_demo=true;memset(note_active,0,sizeof(note_active));fake_clock+=400;
}
void synth_panic(void) {++panic_count;engine_demo=false;memset(note_active,0,sizeof(note_active));}
void synth_note_on(uint8_t note,uint8_t velocity) {
    (void)velocity;note_active[note]=true;++note_on_count;last_on_preset=selected_preset;
    event_log[log_count++]=0x100u+note;fake_clock+=note_event_cost;
    if(inject_panic_during_drain && note==77) {
        inject_panic_during_drain=false;
        input(11,0xb0,120,0);input(9,0x90,78,100);run_midi(1);
    }
}
void synth_note_off(uint8_t note) {
    note_active[note]=false;++note_off_count;event_log[log_count++]=0x200u+note;
}
void synth_control(uint8_t cc,uint8_t value) {(void)cc;(void)value;}
void synth_render(float *out,size_t frames) {
    ++live_render_count;fake_clock+=200;
    for(size_t i=0;i<2*frames;++i)out[i]=sounding()?.25f:0;
}
void synth_demo_render(float *out,size_t frames) {
    ++demo_render_count;fake_clock+=200;
    for(size_t i=0;i<2*frames;++i)out[i]=engine_demo?.5f:0;
}
size_t synth_state_bytes(void) {return sizeof(note_active);}

bool synth_adapter_test_tick(void) {
    /* One host-service opportunity between producer iterations. Real queue and
     * callback execute; bus packet scheduling is deliberately not emulated. */
    if((step<37 || step>=47) && audio_queue_count(&audio_queue))
        (void)tud_audio_tx_done_isr(0,192,0,0x81,1);
    switch(step++) {
    case 0:
        next_stream(false);
        check(!atomic_load(&active),"new inactive epoch awaits stream activation");break;
    case 1:
        check(demo_render_count==0&&reset_count==0,"inactive transient cannot initialize then disarm demo");
        next_stream(true);break;
    case 2:
        check(demo_render_count==1&&engine_demo,"first active epoch starts demo");
        input(9,0x90,60,100);input(8,0x80,60,0);run_midi(1);break;
    case 3:
        check(note_on_count==0&&atomic_load(&event_tail)==0,"demo handover leaves first note queued");break;
    case 6:
        check(note_on_count==0&&note_off_count==0&&!engine_demo,"engine resets only after four fade packets");break;
    case 7:
        check(note_on_count==1&&note_off_count==1&&sounding()==0,"handover preserves note-on/note-off pair");
        check(log_count==2&&event_log[0]==0x13cu&&event_log[1]==0x23cu,"musical events retain their exact order");
        input(12,0xc0,2,0);input(9,0x90,67,100);run_midi(1);break;
    case 8:
        check(note_on_count==1,"note following program change waits for preset replacement");break;
    case 11:
        check(selected_preset==2&&note_on_count==1,"preset applied before deferred note");break;
    case 12:
        check(note_on_count==2&&last_on_preset==2&&note_active[67],"program-change note survives in requested preset");
        input(11,0xb0,119,0);run_midi(1);break;
    case 16:
        check(engine_demo&&reset_count==2&&sounding()==0,"live-to-demo handover resets only at mute");
        input(9,0x90,64,100);run_midi(1);break;
    case 17:
        check(note_on_count==2,"new demo-to-live note still waiting during fade");
        input(11,0xb0,120,0);run_midi(1);break;
    case 18:
        check(!engine_demo&&sounding()==0&&note_on_count==2,"out-of-band panic prevents queued note restart");
        check(atomic_load(&event_tail)==atomic_load(&event_head),"panic discards queued note-ons");
        for(unsigned i=0;i<70;++i)input(9,0x90,(uint8_t)(30+i),100);
        run_midi(5);break;
    case 19:
        check(atomic_load(&synth_transport_stats.midi_overflow)==6,"70-message burst records six queue overflows");
        check(note_on_count==2&&sounding()==0,"overflow panic prevents sustained notes from a dropped note-off");
        tud_umount_cb();break;
    case 20:
        tud_resume_cb();
        check(!atomic_load(&active),"late resume after unmount cannot revive stale stream selection");break;
    case 21: {
        tud_mount_cb();tusb_control_request_t request={.wIndex=1,.wValue=1};
        check(tud_audio_set_itf_cb(0,&request),"capture alternate one is accepted");break;
    }
    case 22:
        check(reset_count==3&&sounding()==0&&engine_demo,"reopen restarts selected deterministic demo");
        input(9,0x90,65,100);run_midi(1);break;
    case 23:
        check(!note_active[65]&&engine_demo,"reopen demo uses normal handover for first live note");break;
    case 27:
        check(note_active[65],"reopened capture remains playable after bounded handover");
        tud_suspend_cb(false);break;
    case 28:
        check(!atomic_load(&active)&&sounding()==0,"suspend clears synthesis state");
        tud_resume_cb();break;
    case 29:
        check(atomic_load(&active)&&reset_count==4&&sounding()==0&&engine_demo,"resume restarts audible deterministic demo");
        note_event_cost=1400;input(9,0x90,66,100);run_midi(1);break;
    case 34:
        check(atomic_load(&synth_transport_stats.event_max_us)>=1400,"event-cost scope includes note-on work");
        check(atomic_load(&synth_transport_stats.producer_over_1ms)>=1,"producer budget includes expensive note event");
        check(atomic_load(&synth_transport_stats.render_max_us)<1000,"isolated render scope remains distinct");
        note_event_cost=250;input(0x19,0x90,70,100);run_midi(1);break;
    case 35: {
        check(atomic_load(&synth_transport_stats.midi_invalid)==1,"malformed cable is rejected by actual MIDI task");
        input(9,0x90,80,100);run_midi(1);
        tusb_control_request_t stop={.wIndex=1,.wValue=0},start={.wIndex=1,.wValue=1};
        (void)tud_audio_set_itf_cb(0,&stop);(void)tud_audio_set_itf_cb(0,&start);break;
    }
    case 36: {
        check(!note_active[80]&&note_on_count==4,"events from previous generation cannot cross reopen");
        check(atomic_load(&synth_transport_stats.lifecycle_max_us)>=400,"stream initialization has a separate measured scope");
        check(atomic_load(&synth_transport_stats.transition_max_us)>=400,"preset/demo reset cost has a separate scope");
        check(usb_writes>20&&delay_calls>0,"fixture exercised actual producer, consumer and inactive paths");
        tusb_control_request_t invalid={.wIndex=2,.wValue=1};
        check(!tud_audio_set_itf_cb(0,&invalid)&&atomic_load(&active),"invalid interface cannot disturb active stream");
        break;
    }
    case 44:
        renders_before_full=live_render_count+demo_render_count;break;
    case 45:
        check(audio_queue_count(&audio_queue)==AUDIO_QUEUE_PACKETS,"producer queue is bounded at eight complete packets");
        check(live_render_count+demo_render_count==renders_before_full,"full queue pauses synthesis time without dropping rendered frames");break;
    case 48:
        check(live_render_count+demo_render_count==renders_before_full+1,"consumer service resumes exactly one producer block");
        inject_restart=true;break;
    case 49:
        check(atomic_load(&event_head)-atomic_load(&event_tail)==1,"fresh note arriving across restart remains queued");
        check(note_on_count==4,"old-generation producer must not consume fresh note");break;
    case 54:
        check(note_active[72],"fresh-generation note survives reset and is delivered exactly once");
        panic_test_note_count=note_on_count;
        panic_test_panic_count=panic_count;
        input(9,0x90,73,100);input(11,0xb0,120,0);input(9,0x90,74,100);run_midi(1);break;
    case 55:
        check(!note_active[73]&&note_active[74]&&note_on_count==panic_test_note_count+1&&
              panic_count==panic_test_panic_count+1,
              "CC120 drops queued pre-panic note and delivers same-batch post-panic note");
        panic_test_note_count=note_on_count;
        panic_test_panic_count=panic_count;
        input(9,0x90,75,100);input(11,0xb0,123,0);input(9,0x90,76,100);run_midi(1);break;
    case 56:
        check(!note_active[75]&&note_active[76]&&note_on_count==panic_test_note_count+1&&
              panic_count==panic_test_panic_count+1,
              "CC123 drops queued pre-panic note and delivers same-batch post-panic note");
        panic_test_note_count=note_on_count;
        panic_test_panic_count=panic_count;
        inject_panic_during_drain=true;
        input(9,0x90,77,100);input(9,0x90,79,100);run_midi(1);break;
    case 57:
        check(!note_active[77]&&!note_active[79]&&note_active[78]&&
              note_on_count==panic_test_note_count+2&&
              panic_count==panic_test_panic_count+1&&
              event_log[log_count-2]==0x14du&&event_log[log_count-1]==0x14eu,
              "panic during event draining drops older queued note and preserves later note");
        reopen_reset_count=reset_count;reopen_panic_count=panic_count;
        { tusb_control_request_t stop={.wIndex=1,.wValue=0},start={.wIndex=1,.wValue=1};
          (void)tud_audio_set_itf_cb(0,&stop);input(11,0xb0,120,0);run_midi(1);
          (void)tud_audio_set_itf_cb(0,&start); }
        break;
    case 58:
        check(engine_demo&&reset_count==reopen_reset_count+1&&panic_count==reopen_panic_count,
              "pending CC120 from stopped epoch cannot suppress the reopened demo");
        reopen_reset_count=reset_count;reopen_panic_count=panic_count;
        { tusb_control_request_t stop={.wIndex=1,.wValue=0},start={.wIndex=1,.wValue=1};
          (void)tud_audio_set_itf_cb(0,&stop);input(11,0xb0,123,0);run_midi(1);
          (void)tud_audio_set_itf_cb(0,&start); }
        break;
    case 59:
        check(engine_demo&&reset_count==reopen_reset_count+1&&panic_count==reopen_panic_count,
              "pending CC123 from stopped epoch cannot suppress the reopened demo");
        reopen_panic_count=panic_count;input(11,0xb0,120,0);run_midi(1);break;
    case 60:
        check(!engine_demo&&panic_count==reopen_panic_count+1,
              "current-generation CC120 still applies before the next DSP block");
        reopen_reset_count=reset_count;reopen_panic_count=panic_count;
        { tusb_control_request_t stop={.wIndex=1,.wValue=0},start={.wIndex=1,.wValue=1};
          (void)tud_audio_set_itf_cb(0,&stop);(void)tud_audio_set_itf_cb(0,&start);
          input(11,0xb0,123,0);run_midi(1); }
        break;
    case 61:
        check(!engine_demo&&reset_count==reopen_reset_count+1&&panic_count==reopen_panic_count+1,
              "current-generation CC123 before first DSP block applies after restart");
        panic_test_panic_count=panic_count;panic_test_note_count=note_on_count;
        inject_restart_panic=true;break;
    case 62:
        check(panic_count==panic_test_panic_count,
              "stale DSP generation does not consume a future-generation panic");break;
    case 63:
        check(!engine_demo&&panic_count==panic_test_panic_count+1&&note_active[82]&&
              note_on_count==panic_test_note_count+1,
              "future-generation panic and following note survive the stale DSP iteration");
        return false;
    case 64:
        atomic_store_explicit(&panic_version,1u,memory_order_seq_cst);
        atomic_store_explicit(&panic_generation,atomic_load(&epoch),memory_order_seq_cst);
        deferred_panic_sequence=atomic_load(&panic_serial);
        deferred_render_count=demo_render_count+live_render_count;
        deferred_panic_count=panic_count;
        deferred_event_head=atomic_load(&event_head);
        deferred_event_tail=atomic_load(&event_tail);
        check_deferred_producer=true;
        break;
    case 65:
        break;
    case 66:
        check(panic_count==deferred_panic_count+1u&&!engine_demo,
              "producer resumes after publication and applies the completed panic");
        return false;
    case 67:
        break;
    case 68:
        return false;
    default:break;
    }
    return true;
}

static void *concurrent_midi_writer(void *context) {
    (void)context;
    midi_task(NULL);
    return NULL;
}
static bool wait_for_concurrent_panic_midpoint(void) {
    struct timespec deadline;
    if(timespec_get(&deadline,TIME_UTC)!=TIME_UTC) return false;
    deadline.tv_sec+=5;
    pthread_mutex_lock(&concurrent_panic_mutex);
    int wait_result=0;
    while(!concurrent_panic_paused&&wait_result==0)
        wait_result=pthread_cond_timedwait(&concurrent_panic_cond,
            &concurrent_panic_mutex,&deadline);
    bool paused=concurrent_panic_paused;
    pthread_mutex_unlock(&concurrent_panic_mutex);
    return paused;
}
static void test_concurrent_panic_publication(void) {
    const uint32_t generation=atomic_load(&epoch)+16u;
    step=69;
    atomic_store_explicit(&epoch,generation,memory_order_seq_cst);
    atomic_store_explicit(&active,true,memory_order_seq_cst);
    atomic_store_explicit(&panic_version,0u,memory_order_seq_cst);
    atomic_store_explicit(&panic_generation,0u,memory_order_seq_cst);
    atomic_store_explicit(&panic_serial,0u,memory_order_seq_cst);
    midi_read=0u;
    midi_write=0u;
    midi_ticks=0u;
    uint32_t seen=0u;
    bool demo=true,switch_pending=true;
    pending_mode_t pending_mode=MODE_LIVE;
    synth_fade_t fade;
    synth_fade_reset(&fade,0);
    const unsigned panic_count_before=panic_count;

    /* Pause the real publisher at its production midpoint. The main thread is
     * the consumer: it observes the writer's incomplete atomic publication
     * while that separate pthread is blocked in the test-only hook. */
    concurrent_panic_test=true;
    for(uint32_t publication=1u;publication<=2u;++publication) {
        pthread_t writer;
        pthread_mutex_lock(&concurrent_panic_mutex);
        concurrent_panic_paused=false;
        concurrent_consumer_done=false;
        pthread_mutex_unlock(&concurrent_panic_mutex);

        input(11,0xb0,120,0);
        midi_ticks=1u;
        int create_result=pthread_create(&writer,NULL,concurrent_midi_writer,NULL);
        check(create_result==0,"production MIDI task thread starts");
        if(create_result!=0) {
            concurrent_panic_test=false;
            return;
        }

        bool paused=wait_for_concurrent_panic_midpoint();
        check(paused,"production MIDI task reaches the panic publication midpoint");
        if(!paused) {
            pthread_mutex_lock(&concurrent_panic_mutex);
            concurrent_consumer_done=true;
            pthread_cond_broadcast(&concurrent_panic_cond);
            pthread_mutex_unlock(&concurrent_panic_mutex);
            int join_result=pthread_join(writer,NULL);
            check(join_result==0,"production MIDI task thread joins after midpoint timeout");
            concurrent_panic_test=false;
            return;
        }

        check(atomic_load_explicit(&panic_version,memory_order_seq_cst)==2u*publication-1u&&
              atomic_load_explicit(&panic_generation,memory_order_seq_cst)==generation&&
              atomic_load_explicit(&panic_serial,memory_order_seq_cst)==publication-1u,
              "concurrent reader sees the real publisher paused between generation and serial stores");
        const uint32_t seen_before=seen;
        panic_status_t status=apply_panic_barrier(generation,&seen,&demo,
            &switch_pending,&pending_mode,&fade);
        check(status==PANIC_DEFER,
              "consumer defers while the production publisher is paused mid-publication");
        check(seen==seen_before&&demo&&switch_pending&&pending_mode==MODE_LIVE&&
              panic_count==panic_count_before,
              "concurrent deferral preserves the pending barrier and synth state");
        check(!panic_barrier_quiet(seen),
              "concurrent event-admission check rejects the incomplete publication");

        pthread_mutex_lock(&concurrent_panic_mutex);
        concurrent_consumer_done=true;
        pthread_cond_broadcast(&concurrent_panic_cond);
        pthread_mutex_unlock(&concurrent_panic_mutex);
        int join_result=pthread_join(writer,NULL);
        check(join_result==0,"concurrent panic publisher thread joins");
        check(atomic_load_explicit(&panic_version,memory_order_seq_cst)==2u*publication&&
              atomic_load_explicit(&panic_serial,memory_order_seq_cst)==publication&&
              atomic_load_explicit(&panic_generation,memory_order_seq_cst)==generation,
              "production publisher commits a coherent generation and serial pair");
    }
    concurrent_panic_test=false;

    panic_status_t status=apply_panic_barrier(generation,&seen,&demo,
        &switch_pending,&pending_mode,&fade);
    check(status==PANIC_READY&&seen==2u,
          "consumer applies the newest coherent barrier after both publications commit");
    check(!demo&&!switch_pending&&pending_mode==MODE_UNCHANGED&&
          panic_count==panic_count_before+1u,
          "coalesced concurrent publications apply one current-generation panic");
}
int main(void) {
    audio_queue_init(&audio_queue);synth_init(1);synth_task(NULL);
    midpoint_generation=atomic_load(&epoch);
    midpoint_seen=atomic_load(&panic_serial);
    midpoint_panic_count_before=panic_count;
    midpoint_demo=true;midpoint_switch_pending=false;
    midpoint_pending_mode=MODE_UNCHANGED;
    synth_fade_reset(&midpoint_fade,0);
    inspect_same_serial_midpoint=true;
    publish_panic(midpoint_generation); /* callback runs before the first serial increment */
    check(atomic_load(&panic_serial)==midpoint_seen+1u,
          "first panic publication advances the serial only after its midpoint check");
    midpoint_status=apply_panic_barrier(midpoint_generation,&midpoint_seen_after,
        &midpoint_demo,&midpoint_switch_pending,&midpoint_pending_mode,&midpoint_fade);
    check(midpoint_status==PANIC_READY&&midpoint_seen_after==midpoint_seen+1u&&
          !midpoint_demo&&panic_count==midpoint_panic_count_before+1u,
          "consumer applies the first coherent barrier after publication completes");
    midpoint_generation=atomic_load(&epoch);
    midpoint_seen=atomic_load(&panic_serial);
    midpoint_panic_count_before=panic_count;
    midpoint_demo=true;midpoint_switch_pending=false;
    midpoint_pending_mode=MODE_UNCHANGED;
    synth_fade_reset(&midpoint_fade,0);
    publish_panic(midpoint_generation); /* committed, not yet consumed */
    inspect_panic_midpoint=true;
    publish_panic(midpoint_generation); /* callback reads between pair stores */
    check(atomic_load(&panic_serial)==midpoint_seen+2u,
          "both panic publications commit distinct ordered serials");
    midpoint_status=apply_panic_barrier(midpoint_generation,&midpoint_seen_after,
        &midpoint_demo,&midpoint_switch_pending,&midpoint_pending_mode,&midpoint_fade);
    check(midpoint_status==PANIC_READY&&midpoint_seen_after==midpoint_seen+2u&&
          !midpoint_demo&&panic_count==midpoint_panic_count_before+1u,
          "consumer applies the latest coherent barrier after publication completes");
    test_concurrent_panic_publication();
    audio_queue_init(&audio_queue);
    atomic_store(&event_head,0);atomic_store(&event_tail,0);
    atomic_store(&panic_version,0);atomic_store(&panic_generation,0);atomic_store(&panic_serial,0);
    atomic_store(&epoch,1);atomic_store(&active,true);
    step=64;
    synth_task(NULL);
    audio_queue_init(&audio_queue);
    atomic_store(&event_head,0);atomic_store(&event_tail,0);
    atomic_store(&panic_version,0);atomic_store(&panic_generation,0);atomic_store(&panic_serial,0);
    atomic_store(&epoch,2);atomic_store(&active,true);
    input(9,0x90,84,100);run_midi(1);
    check(atomic_load(&event_head)-atomic_load(&event_tail)==1u,
          "event-drain defer case starts with a pending Note On");
    inject_defer_during_event_drain=true;
    step=67;
    synth_task(NULL);
    printf("{\"suite\":\"actual-adapter-control-flow\",\"checks\":%u,\"failures\":%u,\"producer_iterations\":%u,\"external_apis\":\"native deterministic stubs\",\"timing\":\"synthetic scope assertions, not hardware measurements\",\"physical_usb\":\"NOT-RUN\"}\n",checks,failures,step);
    return failures?1:0;
}
