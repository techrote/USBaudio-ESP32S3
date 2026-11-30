#include "neurovox.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int put16(FILE*f,unsigned x){return fputc(x&255,f)!=EOF&&fputc((x>>8)&255,f)!=EOF;}
static int put32(FILE*f,unsigned x){return put16(f,x)&&put16(f,x>>16);}
static int tag(FILE*f,const char*s,unsigned n){return fwrite(s,1,n,f)==n;}
static int header(FILE*f,unsigned n){return tag(f,"RIFF",4)&&put32(f,36+n*2)&&tag(f,"WAVEfmt ",8)&&put32(f,16)&&put16(f,1)&&put16(f,1)&&put32(f,48000)&&put32(f,96000)&&put16(f,2)&&put16(f,16)&&tag(f,"data",4)&&put32(f,n*2);}
static void test(void){
 tts_plan_t p;assert(tts_plan_phonemes(&p,"AA1 M IY2 S UW1")==TTS_PARSE_OK);
 tts_control_settings_t c={100,0,100,1};neurovox_t a,b,d;nv_init(&a,NV_LEARNED);nv_init(&b,NV_LEARNED);nv_init(&d,NV_BASELINE);
 assert(nv_start(&a,&p,&c)&&nv_start(&b,&p,&c)&&nv_start(&d,&p,&c));
 double energy=0,diff=0,mean=0;float peak=0;float x[48],y[48],z[48];unsigned loops=0,samples=0;
 while(a.active){assert(++loops<10000);nv_render(&a,x,48);nv_render(&b,y,48);nv_render(&d,z,48);assert(!memcmp(x,y,sizeof x));for(unsigned i=0;i<48;i++){assert(isfinite(x[i])&&fabsf(x[i])<=.95f);energy+=x[i]*x[i];diff+=fabsf(x[i]-z[i]);mean+=x[i];samples++;if(fabsf(x[i])>peak)peak=fabsf(x[i]);}}
 assert(energy>0&&diff>0&&peak<.90f&&fabs(mean/samples)<.02);nv_cancel(&b);nv_render(&b,y,48);for(unsigned i=0;i<48;i++)assert(y[i]==0);
 p.units[0].phone=255;assert(!nv_start(&a,&p,&c));printf("PASS state=%zu energy=%g difference=%g\n",sizeof a,energy,diff);
}
int main(int argc,char**argv){
 if(argc==2&&!strcmp(argv[1],"--test")){test();return 0;}
 if(argc!=9)return 2;
 int m=atoi(argv[1]);if(m<0||m>3)return 2;
 tts_plan_t p;int ret=!strcmp(argv[2],"text")?tts_plan_text(&p,argv[3]):!strcmp(argv[2],"phonemes")?tts_plan_phonemes(&p,argv[3]):-1;if(ret!=TTS_PARSE_OK)return 3;
 tts_control_settings_t c={atoi(argv[5]),atoi(argv[6]),atoi(argv[7]),atoi(argv[8])};neurovox_t a;nv_init(&a,(nv_mode)m);if(!nv_start(&a,&p,&c))return 4;
 unsigned n=12000;for(unsigned i=0;i<p.count;i++){unsigned u=p.units[i].duration_ms*4800u/(unsigned)c.rate_percent;n+=u<480?480:u;}
 FILE*f=fopen(argv[4],"wb");if(!f)return 5;int ok=header(f,n);float x[48];
 for(unsigned t=0;t<n&&ok;){unsigned k=n-t<48?n-t:48;nv_render(&a,x,k);for(unsigned j=0;j<k;j++)if(!put16(f,(uint16_t)(int16_t)lrintf(x[j]*32767.f))){ok=0;break;}t+=k;}
 return fclose(f)!=0||!ok?6:0;
}
