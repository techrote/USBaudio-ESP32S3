#include "audio_queue.h"
#include <string.h>
_Static_assert(ATOMIC_INT_LOCK_FREE==2,"ESP32-S3 transport requires lock-free 32-bit atomics");
void tts_audio_queue_init(tts_audio_queue_t*q){atomic_init(&q->head,0);atomic_init(&q->tail,0);atomic_init(&q->high_water_bound,0);}
static uint32_t clamp_depth(uint32_t head, uint32_t tail) {
    uint32_t depth = head - tail;
    return depth > TTS_AUDIO_QUEUE_PACKETS ? TTS_AUDIO_QUEUE_PACKETS : depth;
}

uint32_t tts_audio_queue_count(const tts_audio_queue_t *q) {
    for (unsigned attempt = 0; attempt < 2u; ++attempt) {
        uint32_t tail_before = atomic_load_explicit(&q->tail, memory_order_acquire);
        uint32_t head = atomic_load_explicit(&q->head, memory_order_acquire);
        uint32_t tail_after = atomic_load_explicit(&q->tail, memory_order_acquire);
        if (tail_before == tail_after) return clamp_depth(head, tail_after);
    }

    /* If the consumer keeps moving, return a clamped approximate snapshot. */
    uint32_t tail = atomic_load_explicit(&q->tail, memory_order_acquire);
    uint32_t head = atomic_load_explicit(&q->head, memory_order_acquire);
    return clamp_depth(head, tail);
}
uint32_t tts_audio_queue_high_water_bound(const tts_audio_queue_t*q){return atomic_load_explicit(&q->high_water_bound,memory_order_relaxed);}
bool tts_audio_queue_push(tts_audio_queue_t *q, const tts_audio_packet_t *p) {
    uint32_t head = atomic_load_explicit(&q->head, memory_order_relaxed);
    uint32_t tail = atomic_load_explicit(&q->tail, memory_order_acquire);
    if (head - tail >= TTS_AUDIO_QUEUE_PACKETS) return false;

    q->packet[head % TTS_AUDIO_QUEUE_PACKETS] = *p;
    uint32_t depth_bound = head + 1u - tail;
    atomic_store_explicit(&q->head, head + 1u, memory_order_release);
    uint32_t high = atomic_load_explicit(&q->high_water_bound, memory_order_relaxed);
    if (depth_bound > high)
        atomic_store_explicit(&q->high_water_bound, depth_bound, memory_order_relaxed);
    return true;
}
bool tts_audio_queue_pop(tts_audio_queue_t*q,uint32_t stream_epoch,uint32_t utterance_generation,uint32_t*discarded,int16_t pcm[TTS_AUDIO_PACKET_SAMPLES]){uint32_t dropped=0;for(unsigned i=0;i<TTS_AUDIO_QUEUE_PACKETS;++i){uint32_t t=atomic_load_explicit(&q->tail,memory_order_relaxed),h=atomic_load_explicit(&q->head,memory_order_acquire);if(t==h)break;tts_audio_packet_t*p=&q->packet[t%TTS_AUDIO_QUEUE_PACKETS];bool ok=p->stream_epoch==stream_epoch&&p->utterance_generation==utterance_generation;if(ok)memcpy(pcm,p->pcm,sizeof(p->pcm));else++dropped;atomic_store_explicit(&q->tail,t+1,memory_order_release);if(ok){if(discarded)*discarded=dropped;return true;}}memset(pcm,0,sizeof(int16_t)*TTS_AUDIO_PACKET_SAMPLES);if(discarded)*discarded=dropped;return false;}
