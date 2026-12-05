#include "audio_queue.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static tts_audio_packet_t packet(uint32_t epoch, uint32_t generation, int16_t seed) {
    tts_audio_packet_t p;
    p.stream_epoch = epoch;
    p.utterance_generation = generation;
    for (unsigned i = 0; i < TTS_AUDIO_PACKET_SAMPLES; ++i)
        p.pcm[i] = (int16_t)(seed + (int16_t)i);
    return p;
}

int main(void) {
    tts_audio_queue_t q;
    tts_audio_queue_init(&q);
    assert(tts_audio_queue_count(&q) == 0);
    assert(tts_audio_queue_high_water_bound(&q) == 0);

    /* Cross-atomic snapshots can observe head and tail from adjacent queue
     * states. The reported approximate depth must remain within queue bounds. */
    tts_audio_queue_t snapshot = {0};
    tts_audio_queue_init(&snapshot);
    atomic_store(&snapshot.head, TTS_AUDIO_QUEUE_PACKETS + 1u);
    atomic_store(&snapshot.tail, 0u);
    assert(tts_audio_queue_count(&snapshot) == TTS_AUDIO_QUEUE_PACKETS);

    for (unsigned i = 0; i < TTS_AUDIO_QUEUE_PACKETS; ++i) {
        tts_audio_packet_t p = packet(7u, 11u, (int16_t)(1000 + i * 100));
        assert(tts_audio_queue_push(&q, &p));
    }
    tts_audio_packet_t extra = packet(7u, 11u, 9000);
    assert(!tts_audio_queue_push(&q, &extra));
    assert(tts_audio_queue_count(&q) == TTS_AUDIO_QUEUE_PACKETS);
    assert(tts_audio_queue_count(&q) <= TTS_AUDIO_QUEUE_PACKETS);
    assert(tts_audio_queue_high_water_bound(&q) == TTS_AUDIO_QUEUE_PACKETS);

    int16_t out[TTS_AUDIO_PACKET_SAMPLES];
    uint32_t discarded = 0;
    memset(out, 0, sizeof(out));
    assert(tts_audio_queue_pop(&q, 7u, 11u, &discarded, out));
    assert(discarded == 0u);
    assert(out[0] == 1000 && out[TTS_AUDIO_PACKET_SAMPLES - 1] == 1000 + TTS_AUDIO_PACKET_SAMPLES - 1);
    assert(tts_audio_queue_count(&q) == TTS_AUDIO_QUEUE_PACKETS - 1);
    assert(tts_audio_queue_high_water_bound(&q) == TTS_AUDIO_QUEUE_PACKETS);

    /* A new utterance generation invalidates queued application PCM without
     * mutating the consumer index from the producer context. */
    memset(out, 0x55, sizeof(out));
    assert(!tts_audio_queue_pop(&q, 7u, 12u, &discarded, out));
    assert(discarded == TTS_AUDIO_QUEUE_PACKETS - 1u);
    for (unsigned i = 0; i < TTS_AUDIO_PACKET_SAMPLES; ++i) assert(out[i] == 0);
    assert(tts_audio_queue_count(&q) == 0);
    assert(tts_audio_queue_high_water_bound(&q) == TTS_AUDIO_QUEUE_PACKETS);

    /* Stream epoch and utterance generation are independent invalidators. */
    tts_audio_packet_t old_stream = packet(7u, 12u, 2000);
    tts_audio_packet_t current = packet(8u, 12u, 3000);
    assert(tts_audio_queue_push(&q, &old_stream));
    assert(tts_audio_queue_push(&q, &current));
    assert(tts_audio_queue_pop(&q, 8u, 12u, &discarded, out));
    assert(discarded == 1u && out[0] == 3000);

    /* Exercise monotonic indices through many wraps. */
    for (unsigned cycle = 0; cycle < 1000; ++cycle) {
        tts_audio_packet_t p = packet(9u, 13u, (int16_t)cycle);
        assert(tts_audio_queue_push(&q, &p));
        memset(out, 0, sizeof(out));
        assert(tts_audio_queue_pop(&q, 9u, 13u, &discarded, out));
        assert(discarded == 0u && out[0] == (int16_t)cycle);
    }
    assert(tts_audio_queue_count(&q) == 0);
    puts("audio_queue PASS");
    return 0;
}
