#include "polyglot.h"
#include <math.h>
#include <string.h>
static unsigned u16(const uint8_t*b){return b[0]|(unsigned)b[1]<<8;}
static uint32_t crc(const uint8_t*b,size_t n){uint32_t x=~0u;while(n--){x^=*b++;for(unsigned i=0;i<8;i++)x=(x>>1)^(0xedb88320u&(0u-(x&1u)));}return ~x;}
static bool key(const uint8_t*b,unsigned n,bool upper){unsigned i=0;while(i<n&&b[i]){if(b[i]<(upper?'A':'a')||b[i]>(upper?'Z':'z'))return false;i++;}if(!i||i==n)return false;while(i<n)if(b[i++])return false;return true;}
void pg_init(polyglot_t*s){memset(s,0,sizeof *s);}
bool pg_load(polyglot_t*s,const uint8_t*b,size_t n){
 if(!s||!b||s->active||n<12||memcmp(b,"PGP1",4)||!b[4]||b[4]>PG_PHONES||b[5]>PG_RULES||b[6]>2||b[7]||n!=12u+16u*(b[4]+b[5]))return false;
 uint32_t sum=(uint32_t)b[8]|(uint32_t)b[9]<<8|(uint32_t)b[10]<<16|(uint32_t)b[11]<<24;if(crc(b+12,n-12)!=sum)return false;
 pg_profile p={0};p.count=b[4];p.nrules=b[5];p.stress=b[6];b+=12;
 for(unsigned i=0;i<p.count;i++,b+=16){
  if(!key(b,5,true)||b[5]>2||(i==0?(strcmp((const char*)b,"PAU")||b[5]):(!strcmp((const char*)b,"PAU")||!b[5]))||u16(b+6)<12||u16(b+6)>1000||b[8]>24||b[14]||b[15])return false;
  for(unsigned j=9;j<14;j++)if(b[j]>100)return false;
  for(unsigned j=0;j<i;j++)if(!strcmp(p.phones[j].name,(const char*)b))return false;
  pg_phone*q=&p.phones[i];memcpy(q->name,b,5);q->cls=b[5];q->ms=(uint16_t)u16(b+6);q->pitch=(int8_t)((int)b[8]-12);q->open=b[9];q->front=b[10];q->round=b[11];q->voice=b[12];q->amp=b[13];
 }
 for(unsigned i=0;i<p.nrules;i++,b+=16){
  if(!key(b,9,false)||!b[9]||b[9]>4||b[14]>1||b[15])return false;
  for(unsigned j=0;j<4;j++)if(j<b[9]?(!b[10+j]||b[10+j]>=p.count):b[10+j]!=0)return false;
  for(unsigned j=0;j<i;j++)if(p.rules[j].whole==b[14]&&!strcmp(p.rules[j].key,(const char*)b))return false;
  pg_rule*q=&p.rules[i];memcpy(q->key,b,9);q->n=b[9];memcpy(q->id,b+10,4);q->whole=b[14];
 }
 s->profile=p;return true;
}
static int find(const pg_profile*p,const char*s){for(unsigned i=0;i<p->count;i++)if(!strcmp(p->phones[i].name,s))return (int)i;return -1;}
static bool emit(const pg_profile*p,tts_plan_t*q,unsigned id,unsigned stress){
 if(id>=p->count||q->count>=TTS_MAX_UNITS)return false;
 const pg_phone*x=&p->phones[id];q->units[q->count++]=(tts_unit_t){(uint8_t)id,(uint8_t)stress,x->ms,x->pitch};return true;
}
static bool space(char c){return c==' '||c=='\t'||c=='\n'||c=='\r';}
static bool word(const pg_profile*p,tts_plan_t*q,const char*w,size_t n){
 unsigned start=q->count;
 for(size_t at=0;at<n;){const pg_rule*best=NULL;size_t len=0;
  for(unsigned j=0;j<p->nrules;j++){const pg_rule*r=&p->rules[j];size_t k=strlen(r->key);if(k<=n-at&&!memcmp(w+at,r->key,k)&&(r->whole?at==0&&k==n:k>len)){best=r;len=k;if(r->whole)break;}}
  if(!best)return false;
  for(unsigned j=0;j<best->n;j++)if(!emit(p,q,best->id[j],0))return false;
  at+=len;
 }
 int vowel=-1;for(unsigned i=start;i<q->count;i++)if(p->phones[q->units[i].phone].cls==1){vowel=(int)i;if(p->stress==1)break;}
 if(p->stress&&vowel>=0)q->units[vowel].stress=2;
 return true;
}
bool pg_plan(const polyglot_t*s,const char*str,bool phon,tts_plan_t*out){
 if(!s||!str||!out||!s->profile.count)return false;
 size_t n=0;while(n<TTS_MAX_TEXT&&str[n])n++;if(n==TTS_MAX_TEXT)return false;
 tts_plan_t q={0};const pg_profile*p=&s->profile;
 for(size_t i=0;i<n;){while(i<n&&space(str[i]))i++;if(i==n)break;
  char tok[33]={0};size_t k=0;
  while(i<n&&!space(str[i])){if(k>=32)return false;tok[k++]=str[i++];}
  if(phon){unsigned stress=0;if(k&&tok[k-1]>='0'&&tok[k-1]<='2'){stress=(unsigned)(tok[--k]-'0');tok[k]=0;}
   int id=find(p,tok);if(id<0||!emit(p,&q,(unsigned)id,stress))return false;
  }else{for(size_t j=0;j<k;j++){if(tok[j]>='A'&&tok[j]<='Z')tok[j]=(char)(tok[j]+32);if(tok[j]<'a'||tok[j]>'z')return false;}
   if(q.count&&!emit(p,&q,0,0))return false;
   if(!word(p,&q,tok,k))return false;}
 }
 if(!q.count)return false;
 q.source_chars=(uint16_t)n;*out=q;return true;
}
static float clamp(float x,float lo,float hi){return x<lo?lo:x>hi?hi:x;}
static void update(polyglot_t*s){
 float t=clamp((float)s->pos/(.25f*s->total),0,1),x[5];for(unsigned j=0;j<5;j++)x[j]=s->from[j]+(s->to[j]-s->from[j])*t;
 float f1=220+7*x[0],f2=650+20*x[1]-3*x[2],f3=2300+5*x[1],f0=atan2f(s->ds,s->dc)*7639.4373f;
 for(unsigned k=1;k<=24;k++){float f=f0*k,a=(f-f1)/170,b=(f-f2)/280,c=(f-f3)/450;
  s->weights[k-1]=f<21000?(1/(1+a*a)+.65f/(1+b*b)+.3f/(1+c*c))/(1+.13f*k):0;}
 s->voice=x[3]*.01f;s->amp=x[4]*.01f;s->update=240;
}
static void begin(polyglot_t*s){
 if(s->index>=s->plan.count){s->active=false;return;}
 const tts_unit_t*u=&s->plan.units[s->index];const pg_phone*p=&s->profile.phones[u->phone];
 memcpy(s->from,s->to,sizeof s->from);s->to[0]=p->open;s->to[1]=p->front;s->to[2]=p->round;s->to[3]=p->voice;s->to[4]=p->amp;
 if(!s->index||u->phone==0)memcpy(s->from,s->to,sizeof s->from);
 s->pos=0;s->total=(uint32_t)u->duration_ms*4800u/(unsigned)s->controls.rate_percent;if(s->total<480)s->total=480;
 float f=(90.f+25*s->controls.voice)*powf(2.f,(s->controls.pitch_cents+100*u->pitch_step+u->stress*30)/1200.f);
 float w=6.2831853f*f/48000.f;s->ds=sinf(w);s->dc=cosf(w);update(s);
}
bool pg_start(polyglot_t*s,const tts_plan_t*p,const tts_control_settings_t*c){
 if(!s||!p||!c||!p->count||p->count>TTS_MAX_UNITS||c->rate_percent<50||c->rate_percent>200||c->pitch_cents< -1200||c->pitch_cents>1200||c->stress_percent<50||c->stress_percent>200||c->voice<0||c->voice>3)return false;
 for(unsigned i=0;i<p->count;i++)if(p->units[i].phone>=s->profile.count||p->units[i].stress>2||!p->units[i].duration_ms||p->units[i].duration_ms>2000||p->units[i].pitch_step< -24||p->units[i].pitch_step>24)return false;
 s->plan=*p;s->controls=*c;s->index=0;s->active=true;s->noise=0xd31245a1u;s->si=0;s->co=1;s->prevnoise=0;memset(s->to,0,sizeof s->to);begin(s);return true;
}
bool pg_shared(polyglot_t*s,const tts_plan_t*p,const tts_control_settings_t*c){
 if(!s||!p||p->count>TTS_MAX_UNITS)return false;
 tts_plan_t q=*p;for(unsigned i=0;i<p->count;i++){if(p->units[i].phone>=TTS_PHONE_COUNT)return false;int id=find(&s->profile,tts_phone_name((tts_phone_t)p->units[i].phone));if(id<0)return false;q.units[i].phone=(uint8_t)id;}
 return pg_start(s,&q,c);
}
size_t pg_render(polyglot_t*s,float*out,size_t n){
 if(!s||!out)return 0;
 for(size_t i=0;i<n;i++){
  if(s->active&&s->pos>=s->total){++s->index;begin(s);}
  if(!s->active){out[i]=0;continue;}
  if(!s->update)update(s);
  --s->update;
  const tts_unit_t*u=&s->plan.units[s->index];if(!u->phone){out[i]=0;++s->pos;continue;}
  float si=s->si*s->dc+s->co*s->ds,co=s->co*s->dc-s->si*s->ds;s->si=si;s->co=co;
  if((s->pos&255u)==0){float norm=1.5f-.5f*(si*si+co*co);s->si*=norm;s->co*=norm;}
  float a=0,b=si,sum=0;for(unsigned k=0;k<24;k++){sum+=b*s->weights[k];float c=2*co*b-a;a=b;b=c;}
  uint32_t x=s->noise;x^=x<<13;x^=x>>17;x^=x<<5;s->noise=x;
  float noise=((int32_t)(x&65535u)-32768)/32768.f,high=.5f*(noise-s->prevnoise);s->prevnoise=noise;
  float env=clamp(s->pos/240.f,0,1)*clamp((s->total-s->pos)/240.f,0,1);
  float y=.17f*s->amp*env*(s->voice*sum+(1-s->voice)*high*2)*(1+.001f*u->stress*s->controls.stress_percent);
  out[i]=isfinite(y)?clamp(y,-.95f,.95f):0;++s->pos;
 }return n;
}

void pg_cancel(polyglot_t*s){if(s)s->active=false;}
