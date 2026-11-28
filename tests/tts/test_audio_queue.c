#include "audio_queue.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static tts_audio_packet_t packet(uint32_t epoch, int16_t seed) {
    tts_audio_packet_t p;
    p.epoch = epoch;
    for (unsigned i = 0; i < TTS_AUDIO_PACKET_SAMPLES; ++i)
        p.pcm[i] = (int16_t)(seed + (int16_t)i);
    return p;
}

int main(void) {
    tts_audio_queue_t q;
    tts_audio_queue_init(&q);
    assert(tts_audio_queue_count(&q) == 0);

    for (unsigned i = 0; i < TTS_AUDIO_QUEUE_PACKETS; ++i) {
        tts_audio_packet_t p = packet(7u, (int16_t)(1000 + i * 100));
        assert(tts_audio_queue_push(&q, &p));
    }
    tts_audio_packet_t extra = packet(7u, 9000);
    assert(!tts_audio_queue_push(&q, &extra));
    assert(tts_audio_queue_count(&q) == TTS_AUDIO_QUEUE_PACKETS);

    int16_t out[TTS_AUDIO_PACKET_SAMPLES];
    memset(out, 0, sizeof(out));
    assert(tts_audio_queue_pop(&q, 7u, out));
    assert(out[0] == 1000 && out[TTS_AUDIO_PACKET_SAMPLES - 1] == 1000 + TTS_AUDIO_PACKET_SAMPLES - 1);
    assert(tts_audio_queue_count(&q) == TTS_AUDIO_QUEUE_PACKETS - 1);

    /* Old-epoch packets are consumed and cannot escape into a new stream. */
    while (tts_audio_queue_count(&q)) {
        memset(out, 0x55, sizeof(out));
        assert(!tts_audio_queue_pop(&q, 8u, out));
        for (unsigned i = 0; i < TTS_AUDIO_PACKET_SAMPLES; ++i) assert(out[i] == 0);
    }
    assert(tts_audio_queue_count(&q) == 0);

    /* Exercise monotonic indices through many wraps. */
    for (unsigned cycle = 0; cycle < 1000; ++cycle) {
        tts_audio_packet_t p = packet(9u, (int16_t)cycle);
        assert(tts_audio_queue_push(&q, &p));
        memset(out, 0, sizeof(out));
        assert(tts_audio_queue_pop(&q, 9u, out));
        assert(out[0] == (int16_t)cycle);
    }
    assert(tts_audio_queue_count(&q) == 0);
    puts("audio_queue PASS");
    return 0;
}
