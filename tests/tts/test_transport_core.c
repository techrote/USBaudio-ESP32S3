#include "transport_core.h"
#include "audio_queue.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void feed(tts_transport_t *t,const char *s){for(;*s;++s){assert(tts_transport_can_accept_rx(t));assert(tts_transport_rx_byte(t,(uint8_t)*s));}}
static void drain_tx_chunked(tts_transport_t *t,char *out,size_t cap,size_t chunk){size_t used=0;const uint8_t*p;size_t n;while(tts_transport_tx_peek(t,&p,&n)){size_t take=n<chunk?n:chunk;assert(used+take+1<cap);memcpy(out+used,p,take);used+=take;tts_transport_tx_consume(t,take);}out[used]=0;}
static tts_audio_packet_t pkt(uint32_t e,uint32_t u,int16_t seed){tts_audio_packet_t p={0};p.stream_epoch=e;p.utterance_generation=u;for(unsigned i=0;i<TTS_AUDIO_PACKET_SAMPLES;++i)p.pcm[i]=(int16_t)(seed+i);return p;}

int main(void){
 tts_transport_t t; tts_transport_init(&t); char out[8192];
 feed(&t,"STATUS\n"); drain_tx_chunked(&t,out,sizeof(out),3); assert(!strcmp(out,"ACK id=1 ADMITTED\r\n")); assert(tts_transport_partial_writes(&t)>0);
 tts_transport_command_t c; assert(tts_transport_command_pop(&t,&c)); assert(c.id==1&&!strcmp(c.text,"STATUS"));
 assert(tts_transport_completion_push(&t,c.session,c.id,"OK id=1 STATUS demo=1\r\n")); tts_transport_completion_t done; assert(tts_transport_completion_pop(&t,&done)); assert(tts_transport_tx_enqueue(&t,done.session,done.text)); drain_tx_chunked(&t,out,sizeof(out),7); assert(!strcmp(out,"OK id=1 STATUS demo=1\r\n"));

 /* Queue pressure: exactly four admissions, then one ordered BUSY rejection. */
 feed(&t,"HELP\nHELP\nHELP\nHELP\nHELP\n"); drain_tx_chunked(&t,out,sizeof(out),11);
 assert(strstr(out,"ACK id=2 ADMITTED\r\n")); assert(strstr(out,"ACK id=5 ADMITTED\r\n")); assert(strstr(out,"ERR id=6 BUSY\r\n")); assert(tts_transport_busy_rejects(&t)==1);
 for(unsigned id=2;id<=5;++id){assert(tts_transport_command_pop(&t,&c));assert(c.id==id);}

 /* Overlong input is rejected and cannot create a command. */
 for(unsigned i=0;i<TTS_TRANSPORT_COMMAND_BYTES+20u;++i){assert(tts_transport_can_accept_rx(&t));assert(tts_transport_rx_byte(&t,'A'));}
 assert(tts_transport_rx_byte(&t,'\n')); drain_tx_chunked(&t,out,sizeof(out),5); assert(strstr(out,"LINE_TOO_LONG")); assert(tts_transport_line_rejects(&t)==1); assert(!tts_transport_command_pop(&t,&c));

 /* Incomplete lines, queued commands, partial replies and completions are isolated by session rotation. */
 feed(&t,"HELP\n"); drain_tx_chunked(&t,out,sizeof(out),4); assert(strstr(out,"ACK id=8 ADMITTED"));
 feed(&t,"SAY partial"); uint32_t old_s=tts_transport_session(&t); uint32_t old_u=tts_transport_utterance(&t);
 assert(tts_transport_tx_enqueue(&t,old_s,"OK id=999 OLD-PARTIAL\r\n"));
 const uint8_t *partial_data; size_t partial_len; assert(tts_transport_tx_peek(&t,&partial_data,&partial_len)); assert(partial_len>3u); tts_transport_tx_consume(&t,3u);
 uint32_t new_s=tts_transport_rotate_session(&t); assert(new_s!=old_s); assert(tts_transport_utterance(&t)!=old_u); assert(tts_transport_take_engine_cancel(&t));
 /* The queued HELP belonged to the old session and is consumed as stale. */
 assert(!tts_transport_command_pop(&t,&c)); assert(tts_transport_stale_commands(&t)==1);
 /* The partially transmitted old-session tail cannot resume in the new session. */
 assert(!tts_transport_tx_peek(&t,&partial_data,&partial_len)); assert(tts_transport_stale_tx(&t)>=1);
 feed(&t,"STATUS\n"); drain_tx_chunked(&t,out,sizeof(out),4); assert(strstr(out,"ACK id=9 ADMITTED")); assert(tts_transport_command_pop(&t,&c)); assert(c.session==new_s&&!strcmp(c.text,"STATUS"));
 assert(tts_transport_completion_push(&t,old_s,77,"OK id=77 OLD\r\n")); assert(!tts_transport_completion_pop(&t,&done)); assert(tts_transport_stale_completions(&t)==1);

 /* A delayed lifecycle-cancel request must not cancel a newer utterance. */
 uint32_t cancel_for=tts_transport_request_engine_cancel(&t); uint32_t newer=tts_transport_advance_utterance(&t); uint32_t taken=tts_transport_take_engine_cancel(&t); assert(taken==cancel_for && taken!=newer);

 /* Old-generation audio is consumed but never emitted after cancel/reconnect. */
 tts_audio_queue_t q; tts_audio_queue_init(&q); uint32_t e=10,u=tts_transport_utterance(&t); tts_audio_packet_t p=pkt(e,u,100); assert(tts_audio_queue_push(&q,&p)); uint32_t u2=tts_transport_advance_utterance(&t); int16_t pcm[TTS_AUDIO_PACKET_SAMPLES]; uint32_t dropped=0; assert(!tts_audio_queue_pop(&q,e,u2,&dropped,pcm)); assert(dropped==1); for(unsigned i=0;i<TTS_AUDIO_PACKET_SAMPLES;++i)assert(pcm[i]==0);
 p=pkt(e,u2,200); assert(tts_audio_queue_push(&q,&p)); assert(tts_audio_queue_pop(&q,e,u2,&dropped,pcm)); assert(pcm[0]==200);

 /* Repeated wraparound/rapid commands. */
 for(unsigned cycle=0;cycle<5000;++cycle){feed(&t,"HELP\n"); drain_tx_chunked(&t,out,sizeof(out),13); assert(tts_transport_command_pop(&t,&c)); char reply[96]; snprintf(reply,sizeof(reply),"OK id=%u HELP\r\n",(unsigned)c.id); assert(tts_transport_completion_push(&t,c.session,c.id,reply)); assert(tts_transport_completion_pop(&t,&done)); assert(tts_transport_tx_enqueue(&t,done.session,done.text)); drain_tx_chunked(&t,out,sizeof(out),9); assert(strstr(out,"OK id="));}
 puts("transport_core PASS"); return 0;
}
