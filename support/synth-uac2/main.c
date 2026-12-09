/* Optional USB/PCM adapter only: each firmware links exactly one independent
 * synthesis engine. No common voice, oscillator, modulation or preset state. */
#include <math.h>
#include <stdatomic.h>
#include <stdint.h>
#include <string.h>
#ifdef SYNTH_ADAPTER_TEST
#include "adapter_native_stubs.h"
#else
#include "esp_err.h"
#include "esp_log.h"
#include "esp_private/usb_phy.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "tusb.h"
#include "synth.h"
#endif
#include "audio_queue.h"
#include "control.h"
#include "transition.h"

#define EVENT_CAPACITY 64u
#define FADE_FRAMES 192u
#define PRESET_FRAMES (24u*48000u)
typedef struct { uint32_t epoch, panic_serial; synth_event_t event; } queued_event_t;
typedef enum { MODE_UNCHANGED, MODE_LIVE, MODE_DEMO } pending_mode_t;
static queued_event_t events[EVENT_CAPACITY];
static _Atomic uint32_t event_head, event_tail, panic_serial;
/* One MIDI-task writer publishes a coherent (generation, serial) pair through
 * a small seqlock. The fast barrier path confirms the aligned serial under a
 * stable version; the pair is read only after a change or before event admission. */
static _Atomic uint32_t panic_version, panic_generation;
static _Atomic uint32_t epoch;
static _Atomic bool active;
static bool resume_stream;
static _Atomic int volume_db256;
static _Atomic unsigned master_mute;
static audio_queue_t audio_queue;

/* Inspectable counters, never presented as a physical measurement until read
 * from a particular running board. ISR owns packets/underflows; DSP owns rest. */
struct {
    _Atomic uint32_t packets, underflows, stale_streams, invalid_samples;
    _Atomic uint32_t midi_invalid, midi_overflow, render_max_us, render_over_1ms;
    _Atomic uint32_t fifo_short_writes;
    /* Separate scopes: never equate an isolated render to a producer deadline. */
    _Atomic uint32_t event_max_us, transition_max_us, lifecycle_max_us;
    _Atomic uint32_t producer_max_us, producer_over_1ms;
} synth_transport_stats;

static void update_max(_Atomic uint32_t *counter,uint32_t value) {
    /* Every timing counter has the DSP task as its sole writer. */
    if(value>atomic_load_explicit(counter,memory_order_relaxed))
        atomic_store_explicit(counter,value,memory_order_relaxed);
}

static void next_stream(bool enabled) {
    atomic_store_explicit(&active,false,memory_order_release);
    atomic_fetch_add_explicit(&epoch,1u,memory_order_acq_rel);
    atomic_store_explicit(&active,enabled,memory_order_release);
}
typedef struct { uint32_t generation, sequence; } panic_snapshot_t;
typedef enum { PANIC_READY, PANIC_DEFER } panic_status_t;
/* The serial and stream generation are modulo-32-bit counters. Correctness
 * assumes a DSP pass cannot miss 2^32 panic publications and a task cannot lag
 * by 2^31 lifecycle changes; both bounds exceed any practical stream session. */

/* A bounded reader never waits for the MIDI publisher. Under sustained
 * publication contention, DSP leaves the queue untouched and retries on its
 * next producer pass instead of observing a mixed pair. */
static bool read_panic_snapshot(panic_snapshot_t *snapshot) {
    for(unsigned attempt=0;attempt<4;++attempt) {
        uint32_t before=atomic_load_explicit(&panic_version,memory_order_seq_cst);
        if(before&1u) continue;
        uint32_t generation=atomic_load_explicit(&panic_generation,memory_order_seq_cst);
        uint32_t sequence=atomic_load_explicit(&panic_serial,memory_order_seq_cst);
        uint32_t after=atomic_load_explicit(&panic_version,memory_order_seq_cst);
        if(before==after && !(after&1u)) {
            snapshot->generation=generation;
            snapshot->sequence=sequence;
            return true;
        }
    }
    return false;
}

#ifdef SYNTH_ADAPTER_TEST
void synth_adapter_test_panic_publication_midpoint(void);
void synth_adapter_test_panic_deferred(void);
#endif
static void publish_panic(uint32_t generation) {
    /* midi_task is the sole writer. An odd version covers both data stores, so
     * readers cannot pair a prior committed serial with a later generation. */
    uint32_t version=atomic_load_explicit(&panic_version,memory_order_seq_cst);
    atomic_store_explicit(&panic_version,version+1u,memory_order_seq_cst);
    atomic_store_explicit(&panic_generation,generation,memory_order_seq_cst);
#ifdef SYNTH_ADAPTER_TEST
    synth_adapter_test_panic_publication_midpoint();
#endif
    uint32_t sequence=atomic_load_explicit(&panic_serial,memory_order_relaxed)+1u;
    atomic_store_explicit(&panic_serial,sequence,memory_order_seq_cst);
    atomic_store_explicit(&panic_version,version+2u,memory_order_seq_cst);
}
static panic_status_t apply_panic_barrier(uint32_t generation,uint32_t *seen_panic, bool *demo,
                                          bool *switch_pending, pending_mode_t *pending_mode,
                                          synth_fade_t *fade) {
    /* The writer marks the pair odd before advancing panic_serial. An unchanged
     * serial by itself is therefore insufficient: confirm it across a stable
     * even version so an in-progress first publication defers this producer pass. */
    uint32_t before=atomic_load_explicit(&panic_version,memory_order_seq_cst);
    if(before&1u) return PANIC_DEFER;
    uint32_t fast=atomic_load_explicit(&panic_serial,memory_order_seq_cst);
    if(fast==*seen_panic) {
        uint32_t after=atomic_load_explicit(&panic_version,memory_order_seq_cst);
        if(before!=after) return PANIC_DEFER;
        return PANIC_READY;
    }
    panic_snapshot_t snapshot;
    if(!read_panic_snapshot(&snapshot) || snapshot.sequence!=fast) return PANIC_DEFER;
    if(snapshot.generation!=generation) {
        /* Epochs are modular counters. Do not let a stale task consume a panic
         * stamped for a future stream; that task must see it on its own pass. */
        uint32_t forward=snapshot.generation-generation;
        if(forward!=0 && forward<0x80000000u) return PANIC_DEFER;
        *seen_panic=snapshot.sequence;
        return PANIC_READY;
    }
    *seen_panic=snapshot.sequence; synth_panic(); *demo=false;
    *switch_pending=false; *pending_mode=MODE_UNCHANGED;
    synth_fade_reset(fade,0); synth_fade_to(fade,1,FADE_FRAMES);
    return PANIC_READY;
}
static bool panic_barrier_quiet(uint32_t sequence) {
    panic_snapshot_t snapshot;
    return read_panic_snapshot(&snapshot) && snapshot.sequence==sequence;
}
void tud_mount_cb(void) { resume_stream=false; next_stream(false); }
void tud_umount_cb(void) { resume_stream=false; next_stream(false); }
void tud_suspend_cb(bool remote_wakeup_en) {
    (void)remote_wakeup_en; resume_stream=atomic_load(&active); next_stream(false);
}
void tud_resume_cb(void) { next_stream(resume_stream); }

bool tud_audio_set_itf_close_ep_cb(uint8_t rhport,tusb_control_request_t const *r) {
    (void)rhport; (void)r; resume_stream=false; next_stream(false); return true;
}
bool tud_audio_set_itf_cb(uint8_t rhport,tusb_control_request_t const *r) {
    (void)rhport;
    unsigned itf=tu_le16toh(r->wIndex), alt=tu_le16toh(r->wValue);
    if(itf!=1 || alt>1) return false;
    resume_stream=alt==1;
    next_stream(alt==1);
    /* TinyUSB schedules its initial zero-length IN transfer before this
     * callback. Do not write its FIFO here: the TX-complete ISR is the sole
     * FIFO writer, so startup cannot interleave task and ISR writes. Initial
     * ZLP acceptance and startup packet timing still require physical capture. */
    return true;
}
bool tud_audio_tx_done_isr(uint8_t rhport,uint16_t n,uint8_t func,uint8_t ep,uint8_t alt) {
    (void)rhport;(void)n;(void)func;(void)ep;(void)alt;
    int16_t pcm[AUDIO_PACKET_SAMPLES];
    uint32_t generation=atomic_load_explicit(&epoch,memory_order_acquire);
    bool running=atomic_load_explicit(&active,memory_order_acquire);
    bool have=audio_queue_pop(&audio_queue,generation,pcm);
    if(!running || generation!=atomic_load_explicit(&epoch,memory_order_acquire)) {
        memset(pcm,0,sizeof(pcm)); have=false;
    }
    if(running && !have) atomic_fetch_add_explicit(&synth_transport_stats.underflows,1,memory_order_relaxed);
    /* Only 192-byte writes: channel pairs and complete sample frames stay intact. */
    if(tud_audio_write(pcm,sizeof(pcm))!=sizeof(pcm))
        atomic_fetch_add_explicit(&synth_transport_stats.fifo_short_writes,1,memory_order_relaxed);
    atomic_fetch_add_explicit(&synth_transport_stats.packets,1,memory_order_relaxed);
    return true;
}

bool tud_audio_get_req_entity_cb(uint8_t rhport,tusb_control_request_t const *r) {
    uint16_t index=tu_le16toh(r->wIndex), value=tu_le16toh(r->wValue);
    if((index&255)!=0) return false;
    uint8_t response[14];
    size_t n=synth_uac_get((uint8_t)(index>>8),(uint8_t)(value>>8),(uint8_t)value,
        r->bRequest,tu_le16toh(r->wLength),(uint8_t)atomic_load(&master_mute),
        (int16_t)atomic_load(&volume_db256),response);
    return n && tud_audio_buffer_and_schedule_control_xfer(rhport,r,response,(uint16_t)n);
}
bool tud_audio_set_req_entity_cb(uint8_t rhport,tusb_control_request_t const *r,uint8_t *data) {
    (void)rhport;
    uint16_t index=tu_le16toh(r->wIndex), value=tu_le16toh(r->wValue);
    if((index&255)!=0) return false;
    uint8_t mute=(uint8_t)atomic_load(&master_mute);
    int16_t volume=(int16_t)atomic_load(&volume_db256);
    if(!synth_uac_set((uint8_t)(index>>8),(uint8_t)(value>>8),(uint8_t)value,
        r->bRequest,data,tu_le16toh(r->wLength),&mute,&volume)) return false;
    atomic_store(&master_mute,mute); atomic_store(&volume_db256,volume); return true;
}

#if CFG_TUD_MIDI
static void midi_task(void *arg) {
    (void)arg;
    for(;;) {
#ifdef SYNTH_ADAPTER_TEST
        if(!synth_adapter_test_midi_tick()) return;
#endif
        uint8_t packet[4];
        for(unsigned k=0;k<16;++k) {
            /* Tag before reading: a class reset must not re-label an old packet
             * with a later stream's generation after task preemption. */
            uint32_t generation=atomic_load_explicit(&epoch,memory_order_acquire);
            if(!tud_midi_packet_read(packet)) break;
            if(generation!=atomic_load_explicit(&epoch,memory_order_acquire)) continue;
            synth_event_t event;
            if(!synth_midi_decode(packet,&event)) {
                atomic_fetch_add(&synth_transport_stats.midi_invalid,1); continue;
            }
            if(event.kind==EVENT_PANIC) {
                /* Panic must not wait behind a demo handover or a full queue. */
                publish_panic(generation);
                continue;
            }
            uint32_t head=atomic_load_explicit(&event_head,memory_order_relaxed);
            uint32_t tail=atomic_load_explicit(&event_tail,memory_order_acquire);
            if(head-tail>=EVENT_CAPACITY) {
                /* A dropped note-off must not leave a sustained/stuck voice. */
                atomic_fetch_add(&synth_transport_stats.midi_overflow,1);
                publish_panic(generation); continue;
            }
            uint32_t barrier=atomic_load_explicit(&panic_serial,memory_order_acquire);
            events[head%EVENT_CAPACITY]=(queued_event_t){generation,barrier,event};
            atomic_store_explicit(&event_head,head+1,memory_order_release);
        }
        vTaskDelay(pdMS_TO_TICKS(1));
    }
}
#endif

static void synth_task(void *arg) {
    (void)arg;
    uint32_t seen_epoch=UINT32_MAX, seen_panic=0, frame=0;
    unsigned preset=CONFIG_SYNTH_DEFAULT_PRESET%synth_preset_count();
    bool demo=true, cycle=true, switch_pending=false, pending_cycle=true, stream_ready=false;
    pending_mode_t pending_mode=MODE_UNCHANGED;
    unsigned pending_preset=preset;
    synth_fade_t fade;
    synth_fade_reset(&fade,0); synth_fade_to(&fade,1,FADE_FRAMES);
    float gain=0.0f, target_gain=1.0f;
    int previous_volume=INT32_MAX;
    float stereo[AUDIO_PACKET_SAMPLES];
    audio_packet_t output;
    for(;;) {
#ifdef SYNTH_ADAPTER_TEST
        if(!synth_adapter_test_tick()) return;
#endif
        uint32_t generation=atomic_load_explicit(&epoch,memory_order_acquire);
        if(!atomic_load_explicit(&active,memory_order_acquire)) {
            if(stream_ready) synth_panic();
            stream_ready=false;
            vTaskDelay(pdMS_TO_TICKS(1)); continue;
        }
        if(generation!=atomic_load_explicit(&epoch,memory_order_acquire)) continue;
        /* next_stream writes inactive, then epoch, then active. Initialize only
         * after active is observed: a transient inactive observation must not
         * panic/disarm the demo for the very generation about to start. */
        if(!stream_ready || generation!=seen_epoch) {
            int64_t lifecycle_start=esp_timer_get_time();
            synth_set_preset(preset); synth_demo_reset(CONFIG_SYNTH_DEMO_SEED);
            /* Every capture lifecycle starts a useful self-contained demo.
             * Panic/live selection lasts until CC119 or a stream restart. */
            demo=true; cycle=true; pending_cycle=true;
            frame=0; gain=0.0f; switch_pending=false; pending_mode=MODE_UNCHANGED;
            synth_fade_reset(&fade,0); synth_fade_to(&fade,1,FADE_FRAMES);
            seen_epoch=generation;
            stream_ready=true;
            atomic_fetch_add(&synth_transport_stats.stale_streams,1);
            update_max(&synth_transport_stats.lifecycle_max_us,
                (uint32_t)(esp_timer_get_time()-lifecycle_start));
        }
        panic_status_t panic_status=apply_panic_barrier(generation,&seen_panic,&demo,
            &switch_pending,&pending_mode,&fade);
        if(panic_status==PANIC_DEFER) {
#ifdef SYNTH_ADAPTER_TEST
            synth_adapter_test_panic_deferred();
#endif
            /* A committed panic may be waiting behind a newer in-progress
             * publication. Do not render or enqueue another pre-panic block. */
            vTaskDelay(pdMS_TO_TICKS(1));
            continue;
        }
        if(audio_queue_count(&audio_queue)>=AUDIO_QUEUE_PACKETS) {
            vTaskDelay(pdMS_TO_TICKS(1)); continue;
        }
        int64_t producer_start=esp_timer_get_time(), event_start=producer_start;
        bool defer_block=false;
#ifdef SYNTH_ADAPTER_TEST
        synth_adapter_test_before_events(generation);
#endif
        for(unsigned k=0;k<EVENT_CAPACITY && pending_mode==MODE_UNCHANGED && !switch_pending;++k) {
            /* Recheck before every event so a panic observed while draining a
             * block separates old queued events from later accepted events. */
            panic_status=apply_panic_barrier(generation,&seen_panic,&demo,
                &switch_pending,&pending_mode,&fade);
            if(panic_status!=PANIC_READY) { defer_block=true; break; }
            uint32_t tail=atomic_load_explicit(&event_tail,memory_order_relaxed);
            uint32_t head=atomic_load_explicit(&event_head,memory_order_acquire);
            if(tail==head) break;
            queued_event_t item=events[tail%EVENT_CAPACITY];
            if(item.epoch!=generation) {
                /* A restart may have happened after this producer iteration's
                 * snapshot. Preserve a fresh-generation event for the next
                 * iteration instead of discarding it as an old command. */
                if(generation!=atomic_load_explicit(&epoch,memory_order_acquire)) break;
                atomic_store_explicit(&event_tail,tail+1,memory_order_release); continue;
            }
            /* A panic publication may be between its generation and serial
             * stores. Defer this event unless the committed snapshot remains
             * coherent with the serial observed by the DSP task. */
            if(!panic_barrier_quiet(seen_panic)) { defer_block=true; break; }
            if(item.panic_serial!=seen_panic) {
                /* Events before the latest panic are stale; later events carry
                 * the new serial and remain queued for ordered delivery. */
                atomic_store_explicit(&event_tail,tail+1,memory_order_release); continue;
            }
            synth_event_t e=item.event;
            if(e.kind==EVENT_NOTE_ON && demo) {
                /* Keep the triggering event and following note-offs in order.
                 * Four milliseconds of old audio fade to zero before resetting
                 * the engine; new notes then begin under a separate fade-in. */
                pending_mode=MODE_LIVE;
                synth_fade_to(&fade,0,FADE_FRAMES);
                break;
            }
            atomic_store_explicit(&event_tail,tail+1,memory_order_release);
            switch(e.kind) {
            case EVENT_NOTE_ON:
                synth_note_on(e.a,e.b); break;
            case EVENT_NOTE_OFF: synth_note_off(e.a); break;
            case EVENT_CONTROL: synth_control(e.a,e.b); break;
            case EVENT_PANIC:
                synth_panic(); demo=false; pending_mode=MODE_UNCHANGED; switch_pending=false;
                synth_fade_reset(&fade,0); synth_fade_to(&fade,1,FADE_FRAMES); break;
            case EVENT_PRESET:
                pending_preset=e.a%synth_preset_count();
                synth_fade_to(&fade,0,FADE_FRAMES); cycle=false; switch_pending=true; break;
            case EVENT_DEMO:
                pending_mode=MODE_DEMO; pending_cycle=e.b!=0;
                synth_fade_to(&fade,0,FADE_FRAMES); break;
            default: break;
            }
        }
        if(defer_block) {
#ifdef SYNTH_ADAPTER_TEST
            synth_adapter_test_panic_deferred();
#endif
            /* Do not turn a mid-drain publication into one more pre-panic
             * render. Leave the current MIDI event queued for the next pass. */
            vTaskDelay(pdMS_TO_TICKS(1));
            continue;
        }
        update_max(&synth_transport_stats.event_max_us,
            (uint32_t)(esp_timer_get_time()-event_start));
        int v=atomic_load(&volume_db256);
        if(v!=previous_volume) { target_gain=powf(10.0f,(float)v/(256.0f*20.0f)); previous_volume=v; }
        float requested_gain=atomic_load(&master_mute) ? 0.0f : target_gain;
        int64_t start=esp_timer_get_time();
        if(demo) synth_demo_render(stereo,AUDIO_PACKET_FRAMES); else synth_render(stereo,AUDIO_PACKET_FRAMES);
        uint32_t elapsed=(uint32_t)(esp_timer_get_time()-start);
        update_max(&synth_transport_stats.render_max_us,elapsed);
        if(elapsed>1000) atomic_fetch_add(&synth_transport_stats.render_over_1ms,1);
        output.epoch=generation;
        for(unsigned i=0;i<AUDIO_PACKET_FRAMES;++i) {
            gain += 0.004f*(requested_gain-gain);
            float transition_gain=synth_fade_next(&fade);
            for(unsigned c=0;c<2;++c) {
                float x=stereo[2*i+c];
                if(!isfinite(x)) { x=0; atomic_fetch_add(&synth_transport_stats.invalid_samples,1); }
                if(x>0.8f)x=0.8f;
                if(x< -0.8f)x=-0.8f;
                output.pcm[2*i+c]=(int16_t)lrintf(x*gain*transition_gain*32767.0f);
            }
        }
        (void)audio_queue_push(&audio_queue,&output);
        frame+=AUDIO_PACKET_FRAMES;
        if(demo && cycle && pending_mode==MODE_UNCHANGED && frame==PRESET_FRAMES-FADE_FRAMES) {
            pending_preset=(preset+1)%synth_preset_count();
            synth_fade_to(&fade,0,FADE_FRAMES); switch_pending=true;
        }
        if(fade.remaining==0 && fade.target==0 && (switch_pending || pending_mode!=MODE_UNCHANGED)) {
            int64_t transition_start=esp_timer_get_time();
            if(switch_pending) { preset=pending_preset; synth_set_preset(preset); }
            if(pending_mode==MODE_LIVE) { synth_panic(); demo=false; }
            else if(pending_mode==MODE_DEMO) { demo=true; cycle=pending_cycle; }
            if(demo)synth_demo_reset(CONFIG_SYNTH_DEMO_SEED);
            switch_pending=false; pending_mode=MODE_UNCHANGED;
            frame=0; synth_fade_to(&fade,1,FADE_FRAMES);
            update_max(&synth_transport_stats.transition_max_us,
                (uint32_t)(esp_timer_get_time()-transition_start));
        }
        uint32_t producer_elapsed=(uint32_t)(esp_timer_get_time()-producer_start);
        update_max(&synth_transport_stats.producer_max_us,producer_elapsed);
        if(producer_elapsed>1000) atomic_fetch_add(&synth_transport_stats.producer_over_1ms,1);
    }
}
static void usb_task(void *arg) { (void)arg; for(;;)tud_task(); }
void app_main(void) {
    audio_queue_init(&audio_queue);
    synth_init(CONFIG_SYNTH_DEMO_SEED);
    usb_phy_handle_t phy;
    usb_phy_config_t phy_config={.controller=USB_PHY_CTRL_OTG,.otg_mode=USB_OTG_MODE_DEVICE,.target=USB_PHY_TARGET_INT};
    ESP_ERROR_CHECK(usb_new_phy(&phy_config,&phy));
    const tusb_rhport_init_t init={.role=TUSB_ROLE_DEVICE,.speed=TUSB_SPEED_FULL};
    ESP_ERROR_CHECK(tusb_init(0,&init) ? ESP_OK : ESP_FAIL);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(synth_task,"synth",8192,NULL,5,NULL,1)==pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(usb_task,"usb",4096,NULL,6,NULL,0)==pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
#if CFG_TUD_MIDI
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(midi_task,"midi",3072,NULL,4,NULL,0)==pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
#endif
    ESP_LOGI("usb-synth","capture-only UAC2 48k stereo PCM16, MIDI=%d, engine=%u bytes, no PSRAM",CFG_TUD_MIDI,(unsigned)synth_state_bytes());
}
