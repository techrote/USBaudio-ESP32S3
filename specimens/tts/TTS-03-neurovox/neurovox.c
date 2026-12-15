#include "neurovox.h"
#include "nv_weights.h"
#include <math.h>
#include <string.h>
_Static_assert(TTS_PHONE_COUNT==40,"phone ABI");
static const int left[5]={6,3,0,0,0},right[5]={0,0,0,3,6};
static const int emphasis[4]={12,24,0,0};
void nv_predict(unsigned p,unsigned a,unsigned b,unsigned q,unsigned stress,nv_mode mode,int out[4]){
 if(p>=40||a>=40||b>=40||q>=5||stress>2||mode<NV_LEARNED||mode>NV_RANDOMIZED){for(unsigned k=0;k<4;k++)out[k]=0;return;}
 if(mode==NV_RANDOMIZED){p=nv_permutation[p];a=nv_permutation[a];b=nv_permutation[b];}
 for(unsigned k=0;k<4;k++){
  if(mode==NV_BASELINE)out[k]=nv_teacher[p][k]+(int)stress*emphasis[k];
  else if(mode==NV_SMALL)out[k]=(nv_small[p][k]*16+nv_small[40][k]*(int)stress*8)/16;
  else out[k]=(nv_large[p][k]*(16-left[q]-right[q])+nv_large[40+a][k]*left[q]+nv_large[80+b][k]*right[q]+nv_large[120][k]*(int)stress*8)/16;
 }
}
static float clamp(float x,float a,float b){return x<a?a:x>b?b:x;}
static void update(neurovox_t*s){
 unsigned i=s->unit,p=s->plan.units[i].phone,a=i?s->plan.units[i-1].phone:0,b=i+1<s->plan.count?s->plan.units[i+1].phone:0;
 unsigned q=5u*s->pos/s->total;if(q>4)q=4;
 int v[4];nv_predict(p,a,b,q,s->plan.units[i].stress,s->mode,v);
 const float bw[3]={100,165,260};
 for(unsigned k=0;k<3;k++){float r=expf(-3.14159265f*bw[k]/48000.f);s->a1[k]=2*r*cosf(6.2831853f*clamp((float)v[k],180,4800)/48000.f);s->a2[k]=-r*r;s->gain[k]=1-r;}
 s->voiced=clamp(v[3]/1000.f,0,1);s->until_update=240;
}
static void begin(neurovox_t*s){
 if(s->unit>=s->plan.count){s->active=false;return;}
 const tts_unit_t*u=&s->plan.units[s->unit];s->pos=0;s->total=(uint32_t)u->duration_ms*4800u/(unsigned)s->settings.rate_percent;if(s->total<480)s->total=480;
 s->inc=(90.f+24.f*s->settings.voice)*powf(2.f,(s->settings.pitch_cents+u->pitch_step*100+u->stress*35)/1200.f)/48000.f;
 memset(s->y1,0,sizeof s->y1);memset(s->y2,0,sizeof s->y2);update(s);
}
void nv_init(neurovox_t*s,nv_mode mode){memset(s,0,sizeof *s);s->mode=mode;}
bool nv_start(neurovox_t*s,const tts_plan_t*p,const tts_control_settings_t*c){
 if(!s||!p||!c||!p->count||p->count>TTS_MAX_UNITS||c->rate_percent<50||c->rate_percent>200||c->pitch_cents< -1200||c->pitch_cents>1200||c->stress_percent<50||c->stress_percent>200||c->voice<0||c->voice>3)return false;
 for(unsigned i=0;i<p->count;i++)if(p->units[i].phone>=40||p->units[i].stress>2||p->units[i].duration_ms>2000||p->units[i].duration_ms==0)return false;
 nv_mode mode=s->mode;if(mode<NV_LEARNED||mode>NV_RANDOMIZED)return false;nv_init(s,mode);s->plan=*p;s->settings=*c;s->noise=0x62d39ab1u;s->active=true;begin(s);return true;
}
size_t nv_render(neurovox_t*s,float*out,size_t n){
 if(!s||!out)return 0;
 for(size_t i=0;i<n;i++){
  if(s->active&&s->pos>=s->total){++s->unit;begin(s);}
  if(!s->active){out[i]=0;continue;}
  const tts_unit_t*u=&s->plan.units[s->unit];if(!s->until_update)update(s);--s->until_update;
  if(u->phone==TTS_PAUSE){out[i]=0;++s->pos;continue;}
  s->phase+=s->inc;if(s->phase>=1)s->phase-=floorf(s->phase);
  uint32_t x=s->noise;x^=x<<13;x^=x>>17;x^=x<<5;s->noise=x;
  float noise=((int32_t)(x&65535u)-32768)/32768.f,pulse=s->phase<.18f?1.f-s->phase/.18f:-.1097561f;
  float input=s->voiced*pulse+(1-s->voiced)*noise*.6f,sum=0;
  for(unsigned k=0;k<3;k++){float y=s->gain[k]*input+s->a1[k]*s->y1[k]+s->a2[k]*s->y2[k];s->y2[k]=s->y1[k];s->y1[k]=y;sum+=y/(float)(k+1);}
  float env=clamp((float)s->pos/240.f,0,1)*clamp((float)(s->total-s->pos)/240.f,0,1);
  float z=.27f*sum*env*(1.f+.0008f*u->stress*s->settings.stress_percent);
  if(!isfinite(z))z=0;
  /* Cheap output conditioning: remove resonator/excitation DC, then use a smooth
   * bounded knee rather than hard clipping. 0.995 is ~38 Hz at 48 kHz. */
  float hp=z-s->dc_x+.995f*s->dc_y;s->dc_x=z;s->dc_y=hp;
  float az=fabsf(hp);float shaped=hp/(1.f+.35f*az);
  out[i]=clamp(shaped,-.90f,.90f);++s->pos;
 }
 return n;
}
void nv_cancel(neurovox_t*s){if(s)s->active=false;}
