#ifndef TTS_AUDIO_QUEUE_H
#define TTS_AUDIO_QUEUE_H
#include <stdbool.h>
#include <stdint.h>
#include <stdatomic.h>
#define TTS_AUDIO_PACKET_FRAMES 48u
#define TTS_AUDIO_PACKET_SAMPLES (2u*TTS_AUDIO_PACKET_FRAMES)
#define TTS_AUDIO_QUEUE_PACKETS 8u
typedef struct { uint32_t stream_epoch; uint32_t utterance_generation; int16_t pcm[TTS_AUDIO_PACKET_SAMPLES]; } tts_audio_packet_t;
typedef struct { _Atomic uint32_t head,tail,high_water_bound; tts_audio_packet_t packet[TTS_AUDIO_QUEUE_PACKETS]; } tts_audio_queue_t;
void tts_audio_queue_init(tts_audio_queue_t *q);
/* Bounded approximate snapshot, clamped to the queue capacity under churn. */
uint32_t tts_audio_queue_count(const tts_audio_queue_t *q);
/* Producer-side occupancy bound; may overstate if the consumer drains during packet copy. */
uint32_t tts_audio_queue_high_water_bound(const tts_audio_queue_t *q);
bool tts_audio_queue_push(tts_audio_queue_t *q,const tts_audio_packet_t *p);
bool tts_audio_queue_pop(tts_audio_queue_t *q,uint32_t stream_epoch,uint32_t utterance_generation,uint32_t *discarded,int16_t pcm[TTS_AUDIO_PACKET_SAMPLES]);
#endif
