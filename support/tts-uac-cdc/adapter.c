#include <math.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "audio_queue.h"
#include "engine_binding.h"
#include "transport_core.h"
#include "tts_frontend.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_private/usb_phy.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "tusb.h"

static _Atomic uint32_t stream_epoch;
static _Atomic bool stream_active;
static _Atomic bool resume_stream;
static _Atomic bool cdc_dtr;

static _Atomic uint32_t underflows;
static _Atomic uint32_t packets;
static _Atomic uint32_t stale_audio_packets;
static _Atomic uint32_t parse_errors;
static _Atomic uint32_t completion_push_failures;
static _Atomic uint32_t audio_push_failures;
static _Atomic uint32_t render_calls;
static _Atomic uint32_t render_total_us;
static _Atomic uint32_t render_over_1ms;
static _Atomic uint32_t render_max_us;
static _Atomic uint32_t render_le_100us;
static _Atomic uint32_t render_le_250us;
static _Atomic uint32_t render_le_500us;
static _Atomic uint32_t render_le_750us;
static _Atomic uint32_t render_le_1000us;
static _Atomic uint32_t packet_build_calls;
static _Atomic uint32_t packet_build_total_us;
static _Atomic uint32_t packet_build_max_us;
static _Atomic uint32_t packet_build_over_1ms;
static _Atomic uint32_t say_phon_cmd_deq_to_first_app_enq_calls;
static _Atomic uint32_t say_phon_cmd_deq_to_first_app_enq_total_us;
static _Atomic uint32_t say_phon_cmd_deq_to_first_app_enq_max_us;
static _Atomic uint32_t clip_count;
static _Atomic uint32_t fifo_short_writes;
static _Atomic uint32_t cancel_count;
static _Atomic uint32_t cancel_generation;
static _Atomic uint32_t cancel_start_packet;
static _Atomic bool cancel_silence_pending;
static _Atomic uint32_t cancel_app_silence_max_packets;
static _Atomic int volume_db256;
static _Atomic unsigned master_mute;

static tts_audio_queue_t audio_queue;
static tts_transport_t transport;
static tts_control_settings_t settings = {100, 0, 100, 1};
/* These tags belong to the synth task, not the USB callback context. */
static uint32_t engine_session, engine_generation;
/* First-packet timing is armed and completed only by the synth task. */
static bool first_app_packet_pending;
static uint32_t first_app_packet_session, first_app_packet_generation;
static uint32_t first_app_packet_stream_epoch;
static int64_t first_app_packet_command_dequeue_us;
static TaskHandle_t synth_task_handle;
static TaskHandle_t usb_task_handle;

/* STATUS v2 is bounded by 1,261 characters including CRLF with 32-bit
 * decimal counters and the longest built-in engine name (16 characters). */
/* `first_app_packet_enq` ends at audio_queue push, before TinyUSB/UAC or host. */
#define TTS_STATUS_V2_WORST_CASE_BYTES 1262u
_Static_assert(TTS_TRANSPORT_RESPONSE_BYTES >= TTS_STATUS_V2_WORST_CASE_BYTES,
               "transport response buffer must fit STATUS v2");

static void update_max(_Atomic uint32_t *counter, uint32_t value) {
    uint32_t old = atomic_load_explicit(counter, memory_order_relaxed);
    while (value > old &&
           !atomic_compare_exchange_weak_explicit(counter, &old, value,
                                                  memory_order_relaxed,
                                                  memory_order_relaxed)) {
    }
}

static void reset_first_app_packet_event(void) {
    first_app_packet_pending = false;
    first_app_packet_session = 0u;
    first_app_packet_generation = 0u;
    first_app_packet_stream_epoch = 0u;
    first_app_packet_command_dequeue_us = 0;
}

static void arm_first_app_packet_event(const tts_transport_command_t *cmd,
                                       uint32_t generation,
                                       uint32_t stream_epoch_at_dequeue,
                                       int64_t command_dequeue_us) {
    first_app_packet_pending = true;
    first_app_packet_session = cmd->session;
    first_app_packet_generation = generation;
    first_app_packet_stream_epoch = stream_epoch_at_dequeue;
    first_app_packet_command_dequeue_us = command_dequeue_us;
}

static void record_first_app_packet_event(uint32_t stream_epoch, uint32_t session,
                                          uint32_t generation,
                                          int64_t enqueue_us) {
    if (!first_app_packet_pending) return;
    if (stream_epoch != first_app_packet_stream_epoch ||
        session != first_app_packet_session ||
        generation != first_app_packet_generation) {
        reset_first_app_packet_event();
        return;
    }

    uint32_t elapsed = (uint32_t)(enqueue_us - first_app_packet_command_dequeue_us);
    atomic_fetch_add_explicit(&say_phon_cmd_deq_to_first_app_enq_calls, 1u,
                              memory_order_relaxed);
    atomic_fetch_add_explicit(&say_phon_cmd_deq_to_first_app_enq_total_us, elapsed,
                              memory_order_relaxed);
    update_max(&say_phon_cmd_deq_to_first_app_enq_max_us, elapsed);
    reset_first_app_packet_event();
}

static void stream_set(bool enabled) {
    atomic_store_explicit(&stream_active, false, memory_order_release);
    atomic_fetch_add_explicit(&stream_epoch, 1u, memory_order_acq_rel);
    atomic_store_explicit(&stream_active, enabled, memory_order_release);
}

static void terminate_control_session(void) {
    (void)tts_transport_rotate_session(&transport);
}

void tud_mount_cb(void) {
    atomic_store_explicit(&resume_stream, false, memory_order_release);
    stream_set(false);
    terminate_control_session();
}

void tud_umount_cb(void) {
    atomic_store_explicit(&cdc_dtr, false, memory_order_release);
    atomic_store_explicit(&resume_stream, false, memory_order_release);
    stream_set(false);
    terminate_control_session();
}

void tud_suspend_cb(bool remote_wakeup_en) {
    (void)remote_wakeup_en;
    atomic_store_explicit(&resume_stream,
                          atomic_load_explicit(&stream_active, memory_order_acquire),
                          memory_order_release);
    /* Suspend deliberately pauses the active utterance; it does not end the
     * control session or cancel the synthesis engine. Stream epoch invalidation
     * prevents pre-suspend packets from leaking after resume. */
    stream_set(false);
}

void tud_resume_cb(void) {
    stream_set(atomic_load_explicit(&resume_stream, memory_order_acquire));
}

void tud_cdc_line_state_cb(uint8_t itf, bool dtr, bool rts) {
    (void)itf;
    (void)rts;
    bool previous = atomic_exchange_explicit(&cdc_dtr, dtr, memory_order_acq_rel);
    if (previous == dtr) return;

    /* A CDC open/close transition is a control-session boundary. TinyUSB does
     * not make queued application acknowledgements belong to a future serial
     * client, so discard its software FIFOs and rotate the application session. */
    tud_cdc_read_flush();
    (void)tud_cdc_write_clear();
    terminate_control_session();
}

bool tud_audio_set_itf_close_ep_cb(uint8_t rhport,
                                   tusb_control_request_t const *request) {
    (void)rhport;
    (void)request;
    atomic_store_explicit(&resume_stream, false, memory_order_release);
    /* Alternate-setting closure pauses, rather than cancels, the utterance. */
    stream_set(false);
    return true;
}

bool tud_audio_set_itf_cb(uint8_t rhport, tusb_control_request_t const *request) {
    (void)rhport;
    unsigned itf = tu_le16toh(request->wIndex);
    unsigned alt = tu_le16toh(request->wValue);
    if (itf != 1u || alt > 1u) return false;
    atomic_store_explicit(&resume_stream, alt == 1u, memory_order_release);
    stream_set(alt == 1u);
    return true;
}

bool tud_audio_tx_done_isr(uint8_t rhport, uint16_t n_bytes,
                           uint8_t func_id, uint8_t ep_in, uint8_t cur_alt_setting) {
    (void)rhport;
    (void)n_bytes;
    (void)func_id;
    (void)ep_in;
    (void)cur_alt_setting;

    int16_t pcm[TTS_AUDIO_PACKET_SAMPLES];
    uint32_t e = atomic_load_explicit(&stream_epoch, memory_order_acquire);
    uint32_t session = tts_transport_session(&transport);
    uint32_t u = tts_transport_utterance(&transport);
    bool running = atomic_load_explicit(&stream_active, memory_order_acquire);
    uint32_t discarded = 0u;
    bool have = tts_audio_queue_pop(&audio_queue, e, u, &discarded, pcm);
    if (discarded)
        atomic_fetch_add_explicit(&stale_audio_packets, discarded, memory_order_relaxed);

    if (!running || e != atomic_load_explicit(&stream_epoch, memory_order_acquire) ||
        session != tts_transport_session(&transport) ||
        u != tts_transport_utterance(&transport)) {
        memset(pcm, 0, sizeof(pcm));
        have = false;
    }
    if (running && !have)
        atomic_fetch_add_explicit(&underflows, 1u, memory_order_relaxed);

    if (running && atomic_load_explicit(&cancel_silence_pending, memory_order_acquire) &&
        u == atomic_load_explicit(&cancel_generation, memory_order_acquire)) {
        uint32_t now_packet = atomic_load_explicit(&packets, memory_order_relaxed);
        uint32_t start_packet = atomic_load_explicit(&cancel_start_packet, memory_order_relaxed);
        update_max(&cancel_app_silence_max_packets, now_packet - start_packet + 1u);
        atomic_store_explicit(&cancel_silence_pending, false, memory_order_release);
    }

    if (tud_audio_write(pcm, sizeof(pcm)) != sizeof(pcm))
        atomic_fetch_add_explicit(&fifo_short_writes, 1u, memory_order_relaxed);
    atomic_fetch_add_explicit(&packets, 1u, memory_order_relaxed);
    return true;
}

static void le16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
}

static void le32(uint8_t *p, uint32_t v) {
    le16(p, (uint16_t)v);
    le16(p + 2, (uint16_t)(v >> 16));
}

bool tud_audio_get_req_entity_cb(uint8_t rhport,
                                 tusb_control_request_t const *request) {
    uint16_t index = tu_le16toh(request->wIndex);
    uint16_t value = tu_le16toh(request->wValue);
    if ((index & 255u) != 0u) return false;
    uint8_t out[14] = {0};
    uint8_t entity = (uint8_t)(index >> 8);
    uint8_t selector = (uint8_t)(value >> 8);
    uint8_t channel = (uint8_t)value;
    uint8_t req = request->bRequest;
    uint16_t want = tu_le16toh(request->wLength);
    size_t size = 0u;
    if (channel != 0u) return false;
    if (entity == 4u && selector == 1u && req == AUDIO_CS_REQ_CUR) {
        le32(out, 48000u);
        size = 4u;
    } else if (entity == 4u && selector == 1u && req == AUDIO_CS_REQ_RANGE) {
        le16(out, 1u);
        le32(out + 2, 48000u);
        le32(out + 6, 48000u);
        le32(out + 10, 0u);
        size = 14u;
    } else if (entity == 4u && selector == 2u && req == AUDIO_CS_REQ_CUR) {
        out[0] = 1u;
        size = 1u;
    } else if (entity == 2u && selector == 1u && req == AUDIO_CS_REQ_CUR) {
        out[0] = (uint8_t)atomic_load_explicit(&master_mute, memory_order_relaxed);
        size = 1u;
    } else if (entity == 2u && selector == 2u && req == AUDIO_CS_REQ_CUR) {
        le16(out, (uint16_t)(int16_t)atomic_load_explicit(&volume_db256, memory_order_relaxed));
        size = 2u;
    } else if (entity == 2u && selector == 2u && req == AUDIO_CS_REQ_RANGE) {
        le16(out, 1u);
        le16(out + 2, (uint16_t)(int16_t)(-60 * 256));
        le16(out + 4, 0u);
        le16(out + 6, 256u);
        size = 8u;
    }
    if (!size || !want) return false;
    if (size > want) size = want;
    return tud_audio_buffer_and_schedule_control_xfer(rhport, request, out, (uint16_t)size);
}

bool tud_audio_set_req_entity_cb(uint8_t rhport,
                                 tusb_control_request_t const *request,
                                 uint8_t *data) {
    (void)rhport;
    uint16_t index = tu_le16toh(request->wIndex);
    uint16_t value = tu_le16toh(request->wValue);
    if ((index & 255u) != 0u) return false;
    uint8_t entity = (uint8_t)(index >> 8);
    uint8_t selector = (uint8_t)(value >> 8);
    uint8_t channel = (uint8_t)value;
    if (entity != 2u || channel != 0u || request->bRequest != AUDIO_CS_REQ_CUR)
        return false;
    uint16_t n = tu_le16toh(request->wLength);
    if (selector == 1u && n == 1u && data[0] <= 1u) {
        atomic_store_explicit(&master_mute, data[0], memory_order_relaxed);
        return true;
    }
    if (selector == 2u && n == 2u) {
        int32_t v = (int32_t)((uint32_t)data[0] | ((uint32_t)data[1] << 8));
        if (v >= 32768) v -= 65536;
        if (v < -60 * 256 || v > 0 || v % 256) return false;
        atomic_store_explicit(&volume_db256, v, memory_order_relaxed);
        return true;
    }
    return false;
}

static bool parse_int_range(const char *s, int lo, int hi, int *out) {
    if (!s || !*s) return false;
    char *end = NULL;
    long v = strtol(s, &end, 10);
    if (end == s || *end || v < lo || v > hi) return false;
    *out = (int)v;
    return true;
}

static void complete(const tts_transport_command_t *cmd, const char *response) {
    if (!tts_transport_completion_push(&transport, cmd->session, cmd->id, response))
        atomic_fetch_add_explicit(&completion_push_failures, 1u, memory_order_relaxed);
}

/* Never let an in-flight command claim the replacement session's generation.
 * The USB task can rotate the session while the synth task parses or starts. */
static bool adopt_started_utterance(const tts_transport_command_t *cmd,
                                    uint32_t *generation) {
    if (cmd->session != tts_transport_session(&transport)) {
        tts_engine_binding_cancel();
        return false;
    }
    *generation = tts_transport_advance_utterance(&transport);
    engine_session = cmd->session;
    engine_generation = *generation;
    if (engine_session != tts_transport_session(&transport) ||
        engine_generation != tts_transport_utterance(&transport)) {
        tts_engine_binding_cancel();
        return false;
    }
    return true;
}

static bool start_owned_utterance(const tts_transport_command_t *cmd,
                                  const tts_plan_t *plan, uint32_t *generation) {
    if (cmd->session != tts_transport_session(&transport) ||
        !tts_engine_binding_start(plan, &settings)) return false;
    return adopt_started_utterance(cmd, generation);
}

static void process_command(const tts_transport_command_t *cmd,
                            uint32_t stream_epoch_at_dequeue,
                            int64_t command_dequeue_us) {
    if (cmd->session != tts_transport_session(&transport)) return;

    char response[TTS_TRANSPORT_RESPONSE_BYTES];
    tts_plan_t plan;
    tts_parse_result_t parsed;
    uint32_t generation;

    if (!strncmp(cmd->text, "SAY ", 4)) {
        parsed = tts_plan_text(&plan, cmd->text + 4);
        if (parsed == TTS_PARSE_OK && start_owned_utterance(cmd, &plan, &generation)) {
            atomic_store_explicit(&cancel_silence_pending, false, memory_order_release);
            arm_first_app_packet_event(cmd, generation, stream_epoch_at_dequeue,
                                       command_dequeue_us);
            snprintf(response, sizeof(response), "OK id=%u SAY units=%u generation=%u\r\n",
                     (unsigned)cmd->id, plan.count, (unsigned)generation);
        } else {
            if (cmd->session != tts_transport_session(&transport)) return;
            if (parsed == TTS_PARSE_OK) {
                snprintf(response, sizeof(response), "ERR id=%u BUSY\r\n", (unsigned)cmd->id);
            } else {
                atomic_fetch_add_explicit(&parse_errors, 1u, memory_order_relaxed);
                snprintf(response, sizeof(response), "ERR id=%u SAY parse=%d\r\n",
                         (unsigned)cmd->id, parsed);
            }
        }
        complete(cmd, response);
        return;
    }

    if (!strncmp(cmd->text, "PHON ", 5)) {
        parsed = tts_plan_phonemes(&plan, cmd->text + 5);
        if (parsed == TTS_PARSE_OK && start_owned_utterance(cmd, &plan, &generation)) {
            atomic_store_explicit(&cancel_silence_pending, false, memory_order_release);
            arm_first_app_packet_event(cmd, generation, stream_epoch_at_dequeue,
                                       command_dequeue_us);
            snprintf(response, sizeof(response), "OK id=%u PHON units=%u generation=%u\r\n",
                     (unsigned)cmd->id, plan.count, (unsigned)generation);
        } else {
            if (cmd->session != tts_transport_session(&transport)) return;
            if (parsed == TTS_PARSE_OK) {
                snprintf(response, sizeof(response), "ERR id=%u BUSY\r\n", (unsigned)cmd->id);
            } else {
                atomic_fetch_add_explicit(&parse_errors, 1u, memory_order_relaxed);
                snprintf(response, sizeof(response), "ERR id=%u PHON parse=%d\r\n",
                         (unsigned)cmd->id, parsed);
            }
        }
        complete(cmd, response);
        return;
    }

#ifdef TTS_ENGINE_CONTROL
    {
        char engine_response[TTS_TRANSPORT_RESPONSE_BYTES - 32u];
        tts_engine_control_result_t control =
            tts_engine_binding_control(cmd->text, engine_response, sizeof(engine_response));
        if (control != TTS_CONTROL_UNHANDLED) {
            if (control == TTS_CONTROL_STARTED) {
                if (!adopt_started_utterance(cmd, &generation)) {
                    if (cmd->session != tts_transport_session(&transport)) return;
                    snprintf(response, sizeof(response), "ERR id=%u PROFILE_START\r\n",
                             (unsigned)cmd->id);
                    complete(cmd, response);
                    return;
                }
                atomic_store_explicit(&cancel_silence_pending, false, memory_order_release);
            }
            snprintf(response, sizeof(response), "%s id=%u %s\r\n",
                     !strncmp(engine_response, "OK ", 3) ? "OK" : "ERR",
                     (unsigned)cmd->id,
                     !strncmp(engine_response, "OK ", 3) ? engine_response + 3 :
                     !strncmp(engine_response, "ERR ", 4) ? engine_response + 4 : engine_response);
            complete(cmd, response);
            return;
        }
    }
#endif

    struct option {
        const char *name;
        int *target;
        int lo;
        int hi;
    } options[] = {
        {"RATE ", &settings.rate_percent, 50, 200},
        {"PITCH ", &settings.pitch_cents, -1200, 1200},
        {"STRESS ", &settings.stress_percent, 50, 200},
        {"VOICE ", &settings.voice, 0, 3},
    };
    for (unsigned i = 0; i < sizeof(options) / sizeof(options[0]); ++i) {
        size_t n = strlen(options[i].name);
        if (!strncmp(cmd->text, options[i].name, n)) {
            int v;
            if (parse_int_range(cmd->text + n, options[i].lo, options[i].hi, &v)) {
                *options[i].target = v;
                snprintf(response, sizeof(response), "OK id=%u %.*s%d\r\n",
                         (unsigned)cmd->id, (int)(n - 1u), options[i].name, v);
            } else {
                snprintf(response, sizeof(response), "ERR id=%u RANGE\r\n", (unsigned)cmd->id);
            }
            complete(cmd, response);
            return;
        }
    }

    if (!strcmp(cmd->text, "CANCEL")) {
        /* Engine state is owned exclusively by this task. The generation bump
         * makes every already-queued application packet stale before the final
         * command acknowledgement is published. Bytes already admitted to the
         * TinyUSB/USB endpoint or delivered to the host are not recalled. */
        tts_engine_binding_cancel();
        generation = tts_transport_advance_utterance(&transport);
        reset_first_app_packet_event();
        atomic_fetch_add_explicit(&cancel_count, 1u, memory_order_relaxed);
        atomic_store_explicit(&cancel_generation, generation, memory_order_release);
        atomic_store_explicit(&cancel_start_packet,
                              atomic_load_explicit(&packets, memory_order_relaxed),
                              memory_order_release);
        atomic_store_explicit(&cancel_silence_pending,
                              atomic_load_explicit(&stream_active, memory_order_acquire),
                              memory_order_release);
        snprintf(response, sizeof(response),
                 "OK id=%u CANCEL generation=%u app_queue_invalidated=1 usb_fifo_recall=0\r\n",
                 (unsigned)cmd->id, (unsigned)generation);
        complete(cmd, response);
        return;
    }

    if (!strcmp(cmd->text, "STATUS")) {
        uint32_t heap_free = (uint32_t)heap_caps_get_free_size(MALLOC_CAP_8BIT);
        uint32_t heap_largest = (uint32_t)heap_caps_get_largest_free_block(MALLOC_CAP_8BIT);
        unsigned synth_stack = synth_task_handle ? (unsigned)uxTaskGetStackHighWaterMark(synth_task_handle) : 0u;
        unsigned usb_stack = usb_task_handle ? (unsigned)uxTaskGetStackHighWaterMark(usb_task_handle) : 0u;
        int status_len = snprintf(
            response, sizeof(response),
            "OK id=%u STATUS status_version=2 engine=%s session=%u generation=%u active=%u rate=%d pitch=%d stress=%d voice=%d packets=%u underflows=%u stale_audio=%u app_queue_depth_approx=%u app_queue_high_water_bound=%u busy=%u line_long=%u stale_cmd=%u stale_resp=%u stale_tx=%u tx_partial=%u tx_block=%u parse_err=%u completion_fail=%u audio_push_fail=%u render_calls=%u render_total_us=%u render_max_us=%u render_over_1ms=%u r100=%u r250=%u r500=%u r750=%u r1000=%u packet_build_calls=%u packet_build_total_us=%u packet_build_max_us=%u packet_build_over_1ms=%u clips=%u fifo_short=%u cancel=%u cancel_app_max_packets=%u say_phon_cmd_deq_to_first_app_packet_enq_calls=%u say_phon_cmd_deq_to_first_app_packet_enq_total_us=%u say_phon_cmd_deq_to_first_app_packet_enq_max_us=%u say_phon_first_packet_pending=%u heap_free=%u heap_largest=%u stack_synth=%u stack_usb=%u state_bytes=%u\r\n",
            (unsigned)cmd->id, tts_engine_binding_name(),
            (unsigned)tts_transport_session(&transport),
            (unsigned)tts_transport_utterance(&transport),
            tts_engine_binding_active() ? 1u : 0u,
            settings.rate_percent, settings.pitch_cents, settings.stress_percent, settings.voice,
            (unsigned)atomic_load_explicit(&packets, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&underflows, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&stale_audio_packets, memory_order_relaxed),
            (unsigned)tts_audio_queue_count(&audio_queue),
            (unsigned)tts_audio_queue_high_water_bound(&audio_queue),
            (unsigned)tts_transport_busy_rejects(&transport),
            (unsigned)tts_transport_line_rejects(&transport),
            (unsigned)tts_transport_stale_commands(&transport),
            (unsigned)tts_transport_stale_completions(&transport),
            (unsigned)tts_transport_stale_tx(&transport),
            (unsigned)tts_transport_partial_writes(&transport),
            (unsigned)tts_transport_tx_blocks(&transport),
            (unsigned)atomic_load_explicit(&parse_errors, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&completion_push_failures, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&audio_push_failures, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&render_calls, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&render_total_us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&render_max_us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&render_over_1ms, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&render_le_100us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&render_le_250us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&render_le_500us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&render_le_750us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&render_le_1000us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&packet_build_calls, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&packet_build_total_us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&packet_build_max_us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&packet_build_over_1ms, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&clip_count, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&fifo_short_writes, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&cancel_count, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&cancel_app_silence_max_packets, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&say_phon_cmd_deq_to_first_app_enq_calls, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&say_phon_cmd_deq_to_first_app_enq_total_us, memory_order_relaxed),
            (unsigned)atomic_load_explicit(&say_phon_cmd_deq_to_first_app_enq_max_us, memory_order_relaxed),
            first_app_packet_pending ? 1u : 0u,
            (unsigned)heap_free, (unsigned)heap_largest, synth_stack, usb_stack,
            (unsigned)tts_engine_binding_state_bytes());
        if (status_len < 0 || (size_t)status_len >= sizeof(response))
            snprintf(response, sizeof(response), "ERR id=%u STATUS_TOO_LARGE\r\n",
                     (unsigned)cmd->id);
        complete(cmd, response);
        return;
    }

    if (!strcmp(cmd->text, "HELP")) {
        snprintf(response, sizeof(response),
                 "OK id=%u HELP SAY <text> | PHON <phones> | RATE 50..200 | PITCH -1200..1200 | STRESS 50..200 | VOICE 0..3 | CANCEL | STATUS\r\n",
                 (unsigned)cmd->id);
        complete(cmd, response);
        return;
    }

    snprintf(response, sizeof(response), "ERR id=%u COMMAND\r\n", (unsigned)cmd->id);
    complete(cmd, response);
}

static void synth_step(void) {
    float mono[TTS_AUDIO_PACKET_FRAMES];
    tts_audio_packet_t packet;

    uint32_t cancel_request = tts_transport_take_engine_cancel(&transport);
    if (cancel_request && cancel_request == tts_transport_utterance(&transport))
        tts_engine_binding_cancel();

    if (first_app_packet_pending &&
        (first_app_packet_stream_epoch !=
             atomic_load_explicit(&stream_epoch, memory_order_acquire) ||
         first_app_packet_session != tts_transport_session(&transport) ||
         first_app_packet_generation != tts_transport_utterance(&transport)))
        reset_first_app_packet_event();

    if (tts_transport_completion_space(&transport)) {
        tts_transport_command_t command;
        if (tts_transport_command_pop(&transport, &command)) {
            uint32_t command_stream_epoch =
                atomic_load_explicit(&stream_epoch, memory_order_acquire);
            int64_t command_dequeue_us = 0;
            if (!strncmp(command.text, "SAY ", 4) || !strncmp(command.text, "PHON ", 5))
                command_dequeue_us = esp_timer_get_time();
            process_command(&command, command_stream_epoch, command_dequeue_us);
        }
    }

    if (!atomic_load_explicit(&stream_active, memory_order_acquire)) {
        vTaskDelay(pdMS_TO_TICKS(1));
        return;
    }
    if (tts_audio_queue_count(&audio_queue) >= TTS_AUDIO_QUEUE_PACKETS - 2u) {
        vTaskDelay(pdMS_TO_TICKS(1));
        return;
    }

    uint32_t e = atomic_load_explicit(&stream_epoch, memory_order_acquire);
    uint32_t session = tts_transport_session(&transport);
    uint32_t u = tts_transport_utterance(&transport);
    /* A session can rotate after the mailbox check above but before render.
     * Never relabel samples from the previous engine owner with a new token. */
    if (tts_engine_binding_active() &&
        (engine_session != session || engine_generation != u))
        tts_engine_binding_cancel();
    int64_t packet_build_start_us = esp_timer_get_time();
    (void)tts_engine_binding_render(mono, TTS_AUDIO_PACKET_FRAMES);
    int64_t render_end_us = esp_timer_get_time();
    uint32_t elapsed = (uint32_t)(render_end_us - packet_build_start_us);

    atomic_fetch_add_explicit(&render_calls, 1u, memory_order_relaxed);
    atomic_fetch_add_explicit(&render_total_us, elapsed, memory_order_relaxed);
    update_max(&render_max_us, elapsed);
    if (elapsed <= 100u) atomic_fetch_add_explicit(&render_le_100us, 1u, memory_order_relaxed);
    else if (elapsed <= 250u) atomic_fetch_add_explicit(&render_le_250us, 1u, memory_order_relaxed);
    else if (elapsed <= 500u) atomic_fetch_add_explicit(&render_le_500us, 1u, memory_order_relaxed);
    else if (elapsed <= 750u) atomic_fetch_add_explicit(&render_le_750us, 1u, memory_order_relaxed);
    else if (elapsed <= 1000u) atomic_fetch_add_explicit(&render_le_1000us, 1u, memory_order_relaxed);
    else atomic_fetch_add_explicit(&render_over_1ms, 1u, memory_order_relaxed);

    /* A lifecycle/cancel generation change during rendering invalidates the
     * rendered packet. Engine cancellation itself remains synth-task-owned. */
    if (!atomic_load_explicit(&stream_active, memory_order_acquire) ||
        e != atomic_load_explicit(&stream_epoch, memory_order_acquire) ||
        session != tts_transport_session(&transport) ||
        u != tts_transport_utterance(&transport)) {
        return;
    }

    float gain = atomic_load_explicit(&master_mute, memory_order_relaxed)
                     ? 0.0f
                     : powf(10.0f,
                            (float)atomic_load_explicit(&volume_db256, memory_order_relaxed) /
                                (256.0f * 20.0f));
    packet.stream_epoch = e;
    packet.utterance_generation = u;
    for (unsigned i = 0; i < TTS_AUDIO_PACKET_FRAMES; ++i) {
        float x = mono[i];
        if (!isfinite(x)) x = 0.0f;
        if (x > 0.8f) {
            x = 0.8f;
            atomic_fetch_add_explicit(&clip_count, 1u, memory_order_relaxed);
        }
        if (x < -0.8f) {
            x = -0.8f;
            atomic_fetch_add_explicit(&clip_count, 1u, memory_order_relaxed);
        }
        int16_t q = (int16_t)lrintf(x * gain * 32767.0f);
        packet.pcm[2u * i] = q;
        packet.pcm[2u * i + 1u] = q;
    }
    bool enqueued = tts_audio_queue_push(&audio_queue, &packet);
    int64_t packet_build_end_us = esp_timer_get_time();
    uint32_t packet_build_elapsed_us =
        (uint32_t)(packet_build_end_us - packet_build_start_us);
    atomic_fetch_add_explicit(&packet_build_calls, 1u, memory_order_relaxed);
    atomic_fetch_add_explicit(&packet_build_total_us, packet_build_elapsed_us,
                              memory_order_relaxed);
    update_max(&packet_build_max_us, packet_build_elapsed_us);
    if (packet_build_elapsed_us > 1000u)
        atomic_fetch_add_explicit(&packet_build_over_1ms, 1u, memory_order_relaxed);

    if (!enqueued)
        atomic_fetch_add_explicit(&audio_push_failures, 1u, memory_order_relaxed);
    if (first_app_packet_pending) {
        uint32_t live_epoch_before =
            atomic_load_explicit(&stream_epoch, memory_order_acquire);
        uint32_t live_session = tts_transport_session(&transport);
        uint32_t live_generation = tts_transport_utterance(&transport);
        bool stream_running = atomic_load_explicit(&stream_active, memory_order_acquire);
        uint32_t live_epoch_after =
            atomic_load_explicit(&stream_epoch, memory_order_acquire);
        if (!stream_running || live_epoch_before != e || live_epoch_after != e ||
            live_epoch_before != first_app_packet_stream_epoch ||
            live_epoch_after != first_app_packet_stream_epoch ||
            live_session != session || live_session != first_app_packet_session ||
            live_generation != u || live_generation != first_app_packet_generation) {
            reset_first_app_packet_event();
        } else if (enqueued) {
            record_first_app_packet_event(live_epoch_after, live_session, live_generation,
                                          packet_build_end_us);
        }
    }
}

static void synth_task(void *arg) {
    (void)arg;
    for (;;) synth_step();
}

static void usb_drain_completions(void) {
    tts_transport_completion_t completion;
    while (tts_transport_tx_space(&transport) &&
           tts_transport_completion_pop(&transport, &completion)) {
        if (!tts_transport_tx_enqueue(&transport, completion.session, completion.text))
            break;
    }
}

static void usb_tx_pump(void) {
    usb_drain_completions();
    if (!atomic_load_explicit(&cdc_dtr, memory_order_acquire) || !tud_cdc_connected())
        return;

    bool wrote_any = false;
    const uint8_t *data;
    size_t length;
    while (tts_transport_tx_peek(&transport, &data, &length)) {
        uint32_t available = tud_cdc_write_available();
        if (!available) {
            tts_transport_note_tx_blocked(&transport);
            break;
        }
        if (length > available) length = available;
        uint32_t written = tud_cdc_write(data, (uint32_t)length);
        if (!written) {
            tts_transport_note_tx_blocked(&transport);
            break;
        }
        tts_transport_tx_consume(&transport, written);
        wrote_any = true;
        if (written < length) break;
    }
    if (wrote_any) (void)tud_cdc_write_flush();
}

static void usb_service(void) {
    usb_tx_pump();
    if (!atomic_load_explicit(&cdc_dtr, memory_order_acquire)) return;

    while (tud_cdc_available() && tts_transport_can_accept_rx(&transport)) {
        int32_t c = tud_cdc_read_char();
        if (c < 0) break;
        /* can_accept_rx was checked before consuming the byte, so a newline can
         * always enqueue its ACK/rejection without dropping or reordering it. */
        if (!tts_transport_rx_byte(&transport, (uint8_t)c)) break;
    }
    usb_tx_pump();
}

static void usb_task(void *arg) {
    (void)arg;
    for (;;) {
        tud_task();
        usb_service();
    }
}

void app_main(void) {
    tts_audio_queue_init(&audio_queue);
    tts_transport_init(&transport);
    tts_engine_binding_init();
    atomic_store_explicit(&volume_db256, 0, memory_order_relaxed);
    atomic_store_explicit(&master_mute, 0u, memory_order_relaxed);

    usb_phy_handle_t phy;
    usb_phy_config_t cfg = {
        .controller = USB_PHY_CTRL_OTG,
        .otg_mode = USB_OTG_MODE_DEVICE,
        .target = USB_PHY_TARGET_INT,
    };
    ESP_ERROR_CHECK(usb_new_phy(&cfg, &phy));
    const tusb_rhport_init_t init = {.role = TUSB_ROLE_DEVICE, .speed = TUSB_SPEED_FULL};
    ESP_ERROR_CHECK(tusb_init(0, &init) ? ESP_OK : ESP_FAIL);

    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(synth_task, "tts-dsp", 8192, NULL, 5,
                                            &synth_task_handle, 1) == pdPASS
                        ? ESP_OK
                        : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(usb_task, "tts-usb", 4096, NULL, 6,
                                            &usb_task_handle, 0) == pdPASS
                        ? ESP_OK
                        : ESP_ERR_NO_MEM);
    ESP_LOGI("tts",
             "UAC2 48k stereo capture + CDC control v2, engine=%s state=%u bytes, no PSRAM",
             tts_engine_binding_name(), (unsigned)tts_engine_binding_state_bytes());
}
