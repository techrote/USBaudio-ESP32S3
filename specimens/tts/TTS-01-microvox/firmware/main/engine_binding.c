#include "engine_binding.h"
#include "microvox.h"
static microvox_t engine;
void tts_engine_binding_init(void){microvox_init(&engine,48000);}
bool tts_engine_binding_start(const tts_plan_t*plan,const tts_control_settings_t*s){microvox_settings_t m={s->rate_percent,s->pitch_cents,s->stress_percent,s->voice};return microvox_start(&engine,plan,&m);}
size_t tts_engine_binding_render(float*mono,size_t frames){return microvox_render(&engine,mono,frames);}
void tts_engine_binding_cancel(void){microvox_cancel(&engine);} bool tts_engine_binding_active(void){return microvox_active(&engine);} size_t tts_engine_binding_state_bytes(void){return microvox_state_bytes();} const char*tts_engine_binding_name(void){return "MICROVOX";}
