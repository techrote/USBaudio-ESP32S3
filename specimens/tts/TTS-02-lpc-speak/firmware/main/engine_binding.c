#include "engine_binding.h"
#include "lpc_speak.h"
static lpc_speak_t engine;
void tts_engine_binding_init(void){lpc_speak_init(&engine,48000);}
bool tts_engine_binding_start(const tts_plan_t*plan,const tts_control_settings_t*s){lpc_speak_settings_t m={s->rate_percent,s->pitch_cents,s->stress_percent,s->voice};return lpc_speak_start(&engine,plan,&m);}
size_t tts_engine_binding_render(float*mono,size_t frames){return lpc_speak_render(&engine,mono,frames);}
void tts_engine_binding_cancel(void){lpc_speak_cancel(&engine);} bool tts_engine_binding_active(void){return lpc_speak_active(&engine);} size_t tts_engine_binding_state_bytes(void){return lpc_speak_state_bytes();} const char*tts_engine_binding_name(void){return "LPC-SPEAK";}
