#include "polyglot.h"
#include "pg_default.h"
static polyglot_t engine;
void tts_engine_binding_init(void){pg_init(&engine);(void)pg_load(&engine,pg_default,sizeof pg_default);}
bool tts_engine_binding_start(const tts_plan_t*p,const tts_control_settings_t*s){return pg_shared(&engine,p,s);}
size_t tts_engine_binding_render(float*m,size_t n){return pg_render(&engine,m,n);}
void tts_engine_binding_cancel(void){engine.active=false;}
bool tts_engine_binding_active(void){return engine.active;}
size_t tts_engine_binding_state_bytes(void){return sizeof engine;}
const char*tts_engine_binding_name(void){return "POLYGLOT";}
