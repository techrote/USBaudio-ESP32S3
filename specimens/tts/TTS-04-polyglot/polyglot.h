#ifndef POLYGLOT_H
#define POLYGLOT_H
#include "engine_binding.h"
#define PG_PHONES 48
#define PG_RULES 64
#define PG_BYTES (12+16*(PG_PHONES+PG_RULES))
typedef struct{char name[5];uint8_t cls;uint16_t ms;int8_t pitch;uint8_t open,front,round,voice,amp;} pg_phone;
typedef struct{char key[9];uint8_t n,id[4],whole;}pg_rule;
typedef struct{pg_phone phones[PG_PHONES];pg_rule rules[PG_RULES];uint8_t count,nrules,stress;}pg_profile;
typedef struct{tts_plan_t plan;pg_profile profile;tts_control_settings_t controls;unsigned index;uint32_t pos,total,noise,update;bool active;float phase,si,co,ds,dc,weights[24],voice,amp,prevnoise;float from[5],to[5];}polyglot_t;
void pg_init(polyglot_t*s);
bool pg_load(polyglot_t*s,const uint8_t*b,size_t n);
bool pg_plan(const polyglot_t*s,const char*str,bool phon,tts_plan_t*out);
bool pg_start(polyglot_t*s,const tts_plan_t*p,const tts_control_settings_t*c);
bool pg_shared(polyglot_t*s,const tts_plan_t*p,const tts_control_settings_t*c);
size_t pg_render(polyglot_t*s,float*out,size_t n);
void pg_cancel(polyglot_t*s);
#endif
