#include "polyglot.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static int put16(FILE*f,unsigned x){return fputc(x&255,f)!=EOF&&fputc((x>>8)&255,f)!=EOF;}
static int put32(FILE*f,unsigned x){return put16(f,x)&&put16(f,x>>16);}
static int tag(FILE*f,const char*s,unsigned n){return fwrite(s,1,n,f)==n;}
static int header(FILE*f,unsigned n){return tag(f,"RIFF",4)&&put32(f,36+n*2)&&tag(f,"WAVEfmt ",8)&&put32(f,16)&&put16(f,1)&&put16(f,1)&&put32(f,48000)&&put32(f,96000)&&put16(f,2)&&put16(f,16)&&tag(f,"data",4)&&put32(f,n*2);}
static size_t read_profile(const char*p,uint8_t*b){FILE*f=fopen(p,"rb");if(!f)return 0;size_t n=fread(b,1,PG_BYTES+1,f);int ok=!ferror(f);if(fclose(f))ok=0;return ok&&n<=PG_BYTES?n:0;}
static int test(const char*base,const char*other){
 uint8_t a[PG_BYTES+1],b[PG_BYTES+1];size_t n=read_profile(base,a),m=read_profile(other,b);
 polyglot_t s,t;pg_init(&s);pg_init(&t);assert(pg_load(&s,a,n)&&pg_load(&t,b,m));assert(s.profile.count==40&&t.profile.count<40);
 tts_plan_t p,q;assert(pg_plan(&s,"M AA1 S IY2",true,&p));assert(pg_plan(&t,"M AA1 S IY2",true,&q));assert(p.count==q.count);
 tts_plan_t saved=p;assert(!pg_plan(&s,"M BADPHONE",true,&p)&&!memcmp(&p,&saved,sizeof p));
 assert(!pg_plan(&t,"unknown!",false,&q));assert(pg_plan(&t,"sala khaz",false,&q));
 assert(pg_plan(&t,"M AA1 S IY2",true,&q));
 tts_control_settings_t c={100,0,100,1};assert(pg_start(&s,&p,&c)&&pg_start(&t,&q,&c));assert(!pg_load(&s,b,m));
 float x[48],y[48];double sum=0,diff=0;unsigned loops=0;
 while(s.active||t.active){assert(++loops<10000);pg_render(&s,x,48);pg_render(&t,y,48);for(unsigned i=0;i<48;i++){assert(isfinite(x[i])&&isfinite(y[i])&&fabsf(x[i])<=.95f&&fabsf(y[i])<=.95f);sum+=x[i]*x[i];diff+=fabsf(x[i]-y[i]);}}
 assert(sum>0&&diff>0);pg_profile old=s.profile;assert(!pg_load(&s,b,m-1)&&!memcmp(&old,&s.profile,sizeof old));
 b[15]^=1;assert(!pg_load(&s,b,m)&&!memcmp(&old,&s.profile,sizeof old));b[15]^=1;assert(pg_load(&s,b,m)&&s.profile.count==t.profile.count);
 assert(pg_plan(&s,"KHA LU2 ZE",true,&p));assert(pg_start(&s,&p,&c));s.active=false;pg_render(&s,x,48);for(unsigned i=0;i<48;i++)assert(x[i]==0);
 printf("PASS state=%zu energy=%g difference=%g\n",sizeof s,sum,diff);return 0;
}
int main(int argc,char**argv){
 if(argc==4&&!strcmp(argv[1],"--test"))return test(argv[2],argv[3]);
 if(argc!=9)return 2;
 uint8_t bytes[PG_BYTES+1];size_t n=read_profile(argv[1],bytes);polyglot_t s;pg_init(&s);if(!pg_load(&s,bytes,n))return 3;
 tts_plan_t p;tts_control_settings_t c={atoi(argv[5]),atoi(argv[6]),atoi(argv[7]),atoi(argv[8])};
 if(!strcmp(argv[2],"shared-text")||!strcmp(argv[2],"shared-phonemes")){
  int rc=!strcmp(argv[2],"shared-text")?tts_plan_text(&p,argv[3]):tts_plan_phonemes(&p,argv[3]);if(rc!=TTS_PARSE_OK||!pg_shared(&s,&p,&c))return 4;
 }else{if(strcmp(argv[2],"text")&&strcmp(argv[2],"phonemes"))return 4;if(!pg_plan(&s,argv[3],!strcmp(argv[2],"phonemes"),&p)||!pg_start(&s,&p,&c))return 4;}
 unsigned frames=12000;for(unsigned i=0;i<p.count;i++){unsigned z=p.units[i].duration_ms*4800u/(unsigned)c.rate_percent;frames+=z<480?480:z;}
 FILE*f=fopen(argv[4],"wb");if(!f)return 5;int ok=header(f,frames);float x[48];
 for(unsigned t=0;t<frames&&ok;){unsigned k=frames-t<48?frames-t:48;pg_render(&s,x,k);for(unsigned j=0;j<k;j++)if(!put16(f,(uint16_t)(int16_t)lrintf(x[j]*32767.f))){ok=0;break;}t+=k;}
 return fclose(f)!=0||!ok?6:0;
}
