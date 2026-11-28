/* Original USB-SYNTH-POPULATION-001 transport adapter.
 * No repository-wide license is asserted. */
#ifndef SYNTH_AUDIO_QUEUE_H
#define SYNTH_AUDIO_QUEUE_H
#include <stdbool.h>
#include <stdint.h>
#include <stdatomic.h>

/* Complete stereo packets only. One producer task and one USB ISR consumer.
 * Epoch tags reject packets from an earlier stream without racing a reset. */
#define AUDIO_PACKET_FRAMES 48u
#define AUDIO_PACKET_SAMPLES (2u * AUDIO_PACKET_FRAMES)
#define AUDIO_QUEUE_PACKETS 8u
typedef struct {
    uint32_t epoch;
    int16_t pcm[AUDIO_PACKET_SAMPLES];
} audio_packet_t;
typedef struct {
    _Atomic uint32_t head, tail;
    audio_packet_t packets[AUDIO_QUEUE_PACKETS];
} audio_queue_t;
void audio_queue_init(audio_queue_t *queue);
uint32_t audio_queue_count(const audio_queue_t *queue);
bool audio_queue_push(audio_queue_t *queue, const audio_packet_t *packet);
/* Bounded scan of at most AUDIO_QUEUE_PACKETS stale packets; zero on empty. */
bool audio_queue_pop(audio_queue_t *queue, uint32_t epoch,
                     int16_t pcm[AUDIO_PACKET_SAMPLES]);
#endif
