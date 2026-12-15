#include "neurovox.h"
static neurovox_t engine;
void tts_engine_binding_init(void){nv_init(&engine,NV_LEARNED);}
bool tts_engine_binding_start(const tts_plan_t*p,const tts_control_settings_t*s){return nv_start(&engine,p,s);}
size_t tts_engine_binding_render(float*m,size_t n){return nv_render(&engine,m,n);}
void tts_engine_binding_cancel(void){nv_cancel(&engine);}
bool tts_engine_binding_active(void){return engine.active;}
size_t tts_engine_binding_state_bytes(void){return sizeof engine;}
const char*tts_engine_binding_name(void){return "NEUROVOX";}
