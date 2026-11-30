#include "polyglot.h"
#include "pg_default.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static polyglot_t engine;
static uint8_t staging[PG_BYTES];
static size_t expected,used;
static bool open;
static void reset_upload(void){expected=used=0;open=false;}
static int hex(char c){if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;if(c>='A'&&c<='F')return c-'A'+10;return -1;}
void tts_engine_binding_init(void){pg_init(&engine);(void)pg_load(&engine,pg_default,sizeof pg_default);reset_upload();}
bool tts_engine_binding_start(const tts_plan_t*p,const tts_control_settings_t*s){return pg_shared(&engine,p,s);}
size_t tts_engine_binding_render(float*m,size_t n){return pg_render(&engine,m,n);}
void tts_engine_binding_cancel(void){pg_cancel(&engine);}
bool tts_engine_binding_active(void){return engine.active;}
size_t tts_engine_binding_state_bytes(void){return sizeof engine+sizeof staging;}
const char*tts_engine_binding_name(void){return "POLYGLOT";}
bool tts_engine_binding_control(const char*cmd,char*out,size_t cap){
 if(!cmd||!out||cap<64)return false;
 if(!strncmp(cmd,"PGBEGIN ",8)){if(engine.active||open){snprintf(out,cap,"ERR BUSY");return true;}char*e=NULL;unsigned long n=strtoul(cmd+8,&e,10);if(e==cmd+8||*e||n<12||n>PG_BYTES){snprintf(out,cap,"ERR PROFILE_SIZE");return true;}expected=(size_t)n;used=0;open=true;snprintf(out,cap,"OK PGBEGIN bytes=%u",(unsigned)n);return true;}
 if(!strncmp(cmd,"PGDATA ",7)){const char*p=cmd+7;size_t chars=strlen(p);if(!open){snprintf(out,cap,"ERR PROFILE_STATE");return true;}if(!chars||(chars&1u)||chars>320||used+chars/2>expected){reset_upload();snprintf(out,cap,"ERR PROFILE_DATA");return true;}for(size_t i=0;i<chars;i+=2){int x=hex(p[i]),y=hex(p[i+1]);if(x<0||y<0){reset_upload();snprintf(out,cap,"ERR PROFILE_HEX");return true;}staging[used++]=(uint8_t)((x<<4)|y);}snprintf(out,cap,"OK PGDATA received=%u remaining=%u",(unsigned)used,(unsigned)(expected-used));return true;}
 if(!strcmp(cmd,"PGABORT")){reset_upload();snprintf(out,cap,"OK PGABORT");return true;}
 if(!strcmp(cmd,"PGCOMMIT")){if(!open||used!=expected){reset_upload();snprintf(out,cap,"ERR PROFILE_INCOMPLETE");return true;}if(engine.active){reset_upload();snprintf(out,cap,"ERR BUSY");return true;}bool ok=pg_load(&engine,staging,used);reset_upload();if(!ok){snprintf(out,cap,"ERR PROFILE_INVALID");return true;}snprintf(out,cap,"OK PGCOMMIT phones=%u rules=%u",(unsigned)engine.profile.count,(unsigned)engine.profile.nrules);return true;}
 if(!strncmp(cmd,"PGSAY ",6)||!strncmp(cmd,"PGPHON ",7)){
  if(engine.active||open){snprintf(out,cap,"ERR BUSY");return true;}
  bool phon=cmd[2]=='P';const char*text=cmd+(phon?7:6);tts_plan_t plan;
  if(!pg_plan(&engine,text,phon,&plan)){snprintf(out,cap,"ERR PROFILE_PARSE");return true;}
  if(!pg_start(&engine,&plan,&(tts_control_settings_t){100,0,100,1})){snprintf(out,cap,"ERR PROFILE_START");return true;}
  snprintf(out,cap,"OK %s units=%u",phon?"PGPHON":"PGSAY",(unsigned)plan.count);return true;
 }
 if(!strcmp(cmd,"PGSTATUS")){snprintf(out,cap,"OK PGSTATUS phones=%u rules=%u staging=%u received=%u expected=%u",(unsigned)engine.profile.count,(unsigned)engine.profile.nrules,open?1u:0u,(unsigned)used,(unsigned)expected);return true;}
 return false;
}
