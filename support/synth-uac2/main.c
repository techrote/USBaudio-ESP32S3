/* Optional USB/PCM adapter only: each firmware links exactly one independent
 * synthesis engine. No common voice, oscillator, modulation or preset state. */
#include <math.h>
#include <stdatomic.h>
#include <stdint.h>
#include <string.h>
#include "esp_err.h"
#include "esp_log.h"
#include "esp_private/usb_phy.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "tusb.h"
#include "synth.h"
#include "audio_queue.h"
#include "control.h"

#define EVENT_CAPACITY 64u
#define FADE_FRAMES 192u
#define PRESET_FRAMES (24u*48000u)
typedef struct { uint32_t epoch; synth_event_t event; } queued_event_t;
static queued_event_t events[EVENT_CAPACITY];
static _Atomic uint32_t event_head, event_tail, panic_serial;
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
} synth_transport_stats;

static void next_stream(bool enabled) {
    atomic_store_explicit(&active,false,memory_order_release);
    atomic_fetch_add_explicit(&epoch,1u,memory_order_acq_rel);
    atomic_store_explicit(&active,enabled,memory_order_release);
}
void tud_mount_cb(void) { next_stream(false); }
void tud_umount_cb(void) { next_stream(false); }
void tud_suspend_cb(bool remote_wakeup_en) {
    (void)remote_wakeup_en; resume_stream=atomic_load(&active); next_stream(false);
}
void tud_resume_cb(void) { next_stream(resume_stream); }

bool tud_audio_set_itf_close_ep_cb(uint8_t rhport,tusb_control_request_t const *r) {
    (void)rhport; (void)r; next_stream(false); return true;
}
bool tud_audio_set_itf_cb(uint8_t rhport,tusb_control_request_t const *r) {
    (void)rhport;
    unsigned itf=tu_le16toh(r->wIndex), alt=tu_le16toh(r->wValue);
    if(itf!=1 || alt>1) return false;
    next_stream(alt==1);
    if(alt==1) {
        /* A known startup packet before the independent producer can run. */
        static const int16_t zero[AUDIO_PACKET_SAMPLES]={0};
        (void)tud_audio_write(zero,sizeof(zero));
    }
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
        uint8_t packet[4];
        for(unsigned k=0;k<16 && tud_midi_packet_read(packet);++k) {
            synth_event_t event;
            if(!synth_midi_decode(packet,&event)) {
                atomic_fetch_add(&synth_transport_stats.midi_invalid,1); continue;
            }
            uint32_t head=atomic_load_explicit(&event_head,memory_order_relaxed);
            uint32_t tail=atomic_load_explicit(&event_tail,memory_order_acquire);
            if(head-tail>=EVENT_CAPACITY) {
                /* A dropped note-off must not leave a sustained/stuck voice. */
                atomic_fetch_add(&synth_transport_stats.midi_overflow,1);
                atomic_fetch_add(&panic_serial,1); continue;
            }
            events[head%EVENT_CAPACITY]=(queued_event_t){atomic_load(&epoch),event};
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
    bool demo=true, cycle=true, switch_pending=false;
    unsigned fade_in=FADE_FRAMES, fade_out=0, pending_preset=preset;
    float gain=0.0f, target_gain=1.0f;
    int previous_volume=INT32_MAX;
    float stereo[AUDIO_PACKET_SAMPLES];
    audio_packet_t output;
    for(;;) {
        uint32_t generation=atomic_load_explicit(&epoch,memory_order_acquire);
        if(generation!=seen_epoch) {
            synth_set_preset(preset); synth_demo_reset(CONFIG_SYNTH_DEMO_SEED);
            frame=0; fade_in=FADE_FRAMES; fade_out=0; gain=0.0f; switch_pending=false;
            seen_epoch=generation;
            atomic_fetch_add(&synth_transport_stats.stale_streams,1);
        }
        if(!atomic_load_explicit(&active,memory_order_acquire)) {
            synth_panic(); vTaskDelay(pdMS_TO_TICKS(1)); continue;
        }
        uint32_t panic=atomic_load_explicit(&panic_serial,memory_order_acquire);
        if(panic!=seen_panic) {
            seen_panic=panic; synth_panic(); demo=false;
            /* Discard queued commands after overflow, including older note-ons. */
            atomic_store(&event_tail,atomic_load(&event_head));
        }
        if(audio_queue_count(&audio_queue)>=AUDIO_QUEUE_PACKETS) {
            vTaskDelay(pdMS_TO_TICKS(1)); continue;
        }
        for(unsigned k=0;k<EVENT_CAPACITY;++k) {
            uint32_t tail=atomic_load_explicit(&event_tail,memory_order_relaxed);
            uint32_t head=atomic_load_explicit(&event_head,memory_order_acquire);
            if(tail==head) break;
            queued_event_t item=events[tail%EVENT_CAPACITY];
            atomic_store_explicit(&event_tail,tail+1,memory_order_release);
            if(item.epoch!=generation) continue;
            synth_event_t e=item.event;
            switch(e.kind) {
            case EVENT_NOTE_ON:
                if(demo) { synth_panic(); demo=false; }
                synth_note_on(e.a,e.b); break;
            case EVENT_NOTE_OFF: synth_note_off(e.a); break;
            case EVENT_CONTROL: synth_control(e.a,e.b); break;
            case EVENT_PANIC: synth_panic(); demo=false; break;
            case EVENT_PRESET:
                pending_preset=e.a%synth_preset_count(); fade_out=FADE_FRAMES; cycle=false; switch_pending=true; break;
            case EVENT_DEMO:
                demo=true; cycle=e.b!=0; synth_demo_reset(CONFIG_SYNTH_DEMO_SEED); frame=0; fade_in=FADE_FRAMES; break;
            default: break;
            }
        }
        int v=atomic_load(&volume_db256);
        if(v!=previous_volume) { target_gain=powf(10.0f,(float)v/(256.0f*20.0f)); previous_volume=v; }
        float requested_gain=atomic_load(&master_mute) ? 0.0f : target_gain;
        int64_t start=esp_timer_get_time();
        if(demo) synth_demo_render(stereo,AUDIO_PACKET_FRAMES); else synth_render(stereo,AUDIO_PACKET_FRAMES);
        uint32_t elapsed=(uint32_t)(esp_timer_get_time()-start);
        if(elapsed>atomic_load(&synth_transport_stats.render_max_us)) atomic_store(&synth_transport_stats.render_max_us,elapsed);
        if(elapsed>1000) atomic_fetch_add(&synth_transport_stats.render_over_1ms,1);
        output.epoch=generation;
        for(unsigned i=0;i<AUDIO_PACKET_FRAMES;++i) {
            gain += 0.004f*(requested_gain-gain);
            float fade=1.0f;
            if(fade_out) { fade=(float)fade_out/(float)FADE_FRAMES; --fade_out; }
            else if(fade_in) { fade=1.0f-(float)fade_in/(float)FADE_FRAMES; --fade_in; }
            for(unsigned c=0;c<2;++c) {
                float x=stereo[2*i+c];
                if(!isfinite(x)) { x=0; atomic_fetch_add(&synth_transport_stats.invalid_samples,1); }
                if(x>0.8f)x=0.8f;
                if(x< -0.8f)x=-0.8f;
                output.pcm[2*i+c]=(int16_t)lrintf(x*gain*fade*32767.0f);
            }
        }
        (void)audio_queue_push(&audio_queue,&output);
        frame+=AUDIO_PACKET_FRAMES;
        if(demo && cycle && frame==PRESET_FRAMES-FADE_FRAMES) {
            pending_preset=(preset+1)%synth_preset_count(); fade_out=FADE_FRAMES; switch_pending=true;
        }
        if(fade_out==0 && switch_pending) {
            switch_pending=false;
            preset=pending_preset; synth_set_preset(preset);
            if(demo)synth_demo_reset(CONFIG_SYNTH_DEMO_SEED);
            frame=0; fade_in=FADE_FRAMES;
        }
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
