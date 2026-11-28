#include "audio_queue.h"
#include <string.h>
_Static_assert(ATOMIC_INT_LOCK_FREE==2,"ESP32-S3 transport requires lock-free 32-bit atomics");
void tts_audio_queue_init(tts_audio_queue_t*q){atomic_init(&q->head,0);atomic_init(&q->tail,0);}
void tts_audio_queue_reset(tts_audio_queue_t*q){uint32_t h=atomic_load_explicit(&q->head,memory_order_acquire);atomic_store_explicit(&q->tail,h,memory_order_release);}
uint32_t tts_audio_queue_count(const tts_audio_queue_t*q){uint32_t t=atomic_load_explicit(&q->tail,memory_order_acquire),h=atomic_load_explicit(&q->head,memory_order_acquire);return h-t;}
bool tts_audio_queue_push(tts_audio_queue_t*q,const tts_audio_packet_t*p){uint32_t h=atomic_load_explicit(&q->head,memory_order_relaxed),t=atomic_load_explicit(&q->tail,memory_order_acquire);if(h-t>=TTS_AUDIO_QUEUE_PACKETS)return false;q->packet[h%TTS_AUDIO_QUEUE_PACKETS]=*p;atomic_store_explicit(&q->head,h+1,memory_order_release);return true;}
bool tts_audio_queue_pop(tts_audio_queue_t*q,uint32_t epoch,int16_t pcm[TTS_AUDIO_PACKET_SAMPLES]){for(unsigned i=0;i<TTS_AUDIO_QUEUE_PACKETS;++i){uint32_t t=atomic_load_explicit(&q->tail,memory_order_relaxed),h=atomic_load_explicit(&q->head,memory_order_acquire);if(t==h)break;tts_audio_packet_t*p=&q->packet[t%TTS_AUDIO_QUEUE_PACKETS];bool ok=p->epoch==epoch;if(ok)memcpy(pcm,p->pcm,sizeof(p->pcm));atomic_store_explicit(&q->tail,t+1,memory_order_release);if(ok)return true;}memset(pcm,0,sizeof(int16_t)*TTS_AUDIO_PACKET_SAMPLES);return false;}
