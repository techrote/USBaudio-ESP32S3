#ifndef NEUROVOX_H
#define NEUROVOX_H
#include "engine_binding.h"
typedef enum {NV_LEARNED=0,NV_SMALL=1,NV_BASELINE=2,NV_RANDOMIZED=3} nv_mode;
typedef struct {
 tts_plan_t plan; tts_control_settings_t settings; nv_mode mode;
 uint32_t pos,total,noise,until_update; unsigned unit; bool active;
 float phase,inc,voiced,a1[3],a2[3],gain[3],y1[3],y2[3],dc_x,dc_y;
} neurovox_t;
void nv_predict(unsigned p,unsigned a,unsigned b,unsigned q,unsigned stress,nv_mode mode,int out[4]);
void nv_init(neurovox_t *s,nv_mode mode);
bool nv_start(neurovox_t *s,const tts_plan_t *p,const tts_control_settings_t *c);
size_t nv_render(neurovox_t *s,float *out,size_t n);
void nv_cancel(neurovox_t *s);
#endif
