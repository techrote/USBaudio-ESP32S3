#include "audio_queue.h"
#include <string.h>
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "USB ISR requires lock-free 32-bit counters");
void audio_queue_init(audio_queue_t *q) {
    atomic_init(&q->head, 0); atomic_init(&q->tail, 0);
}
uint32_t audio_queue_count(const audio_queue_t *q) {
    uint32_t tail = atomic_load_explicit(&q->tail, memory_order_acquire);
    uint32_t head = atomic_load_explicit(&q->head, memory_order_acquire);
    return head - tail;
}
bool audio_queue_push(audio_queue_t *q, const audio_packet_t *p) {
    uint32_t head = atomic_load_explicit(&q->head, memory_order_relaxed);
    uint32_t tail = atomic_load_explicit(&q->tail, memory_order_acquire);
    if (head - tail >= AUDIO_QUEUE_PACKETS) return false;
    q->packets[head % AUDIO_QUEUE_PACKETS] = *p;
    atomic_store_explicit(&q->head, head + 1u, memory_order_release);
    return true;
}
bool audio_queue_pop(audio_queue_t *q, uint32_t epoch, int16_t pcm[AUDIO_PACKET_SAMPLES]) {
    for (unsigned i = 0; i < AUDIO_QUEUE_PACKETS; ++i) {
        uint32_t tail = atomic_load_explicit(&q->tail, memory_order_relaxed);
        uint32_t head = atomic_load_explicit(&q->head, memory_order_acquire);
        if (tail == head) break;
        audio_packet_t *p = &q->packets[tail % AUDIO_QUEUE_PACKETS];
        bool valid = p->epoch == epoch;
        if (valid) memcpy(pcm, p->pcm, sizeof(p->pcm));
        atomic_store_explicit(&q->tail, tail + 1u, memory_order_release);
        if (valid) return true;
    }
    memset(pcm, 0, sizeof(int16_t) * AUDIO_PACKET_SAMPLES);
    return false;
}
