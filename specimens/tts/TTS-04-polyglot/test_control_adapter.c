#define TTS_ENGINE_CONTROL 1
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../../support/tts-uac-cdc/adapter.c"
static bool mock_active;static const char*rx;static char tx[32768];static size_t tx_used;static uint8_t staged[2048];static size_t used,expected;static bool open;
void tud_cdc_read_flush(void){rx=NULL;} bool tud_cdc_write_clear(void){tx_used=0;tx[0]=0;return true;} bool tud_cdc_connected(void){return atomic_load(&cdc_dtr);}
uint32_t tud_cdc_write_available(void){return 128;} uint32_t tud_cdc_write(const void*d,uint32_t n){assert(tx_used+n<sizeof tx);memcpy(tx+tx_used,d,n);tx_used+=n;tx[tx_used]=0;return n;}uint32_t tud_cdc_write_flush(void){return 0;}uint32_t tud_cdc_available(void){return rx&&*rx;}int32_t tud_cdc_read_char(void){return rx&&*rx?(unsigned char)*rx++:-1;}uint16_t tud_audio_write(const void*d,uint16_t n){(void)d;return n;}
void tts_engine_binding_init(void){} bool tts_engine_binding_start(const tts_plan_t*p,const tts_control_settings_t*s){(void)p;(void)s;mock_active=true;return true;}size_t tts_engine_binding_render(float*m,size_t n){memset(m,0,n*sizeof *m);return n;}void tts_engine_binding_cancel(void){mock_active=false;}bool tts_engine_binding_active(void){return mock_active;}size_t tts_engine_binding_state_bytes(void){return 1;}const char*tts_engine_binding_name(void){return "pgmock";}
static int hv(char c){return c<='9'?c-'0':c-'a'+10;}
bool tts_engine_binding_control(const char*c,char*out,size_t cap){if(!strncmp(c,"PGBEGIN ",8)){if(mock_active||open){snprintf(out,cap,"ERR BUSY");return true;}expected=(size_t)atoi(c+8);used=0;open=true;snprintf(out,cap,"OK PGBEGIN");return true;}if(!strncmp(c,"PGDATA ",7)){if(!open){snprintf(out,cap,"ERR STATE");return true;}for(const char*p=c+7;*p;p+=2)staged[used++]=(uint8_t)((hv(p[0])<<4)|hv(p[1]));snprintf(out,cap,"OK PGDATA");return true;}if(!strcmp(c,"PGCOMMIT")){bool ok=open&&used==expected&&used>=4&&!memcmp(staged,"PGP1",4);open=false;snprintf(out,cap,ok?"OK PGCOMMIT":"ERR PROFILE");return true;}if(!strcmp(c,"PGABORT")){open=false;snprintf(out,cap,"OK PGABORT");return true;}if(!strcmp(c,"PGSTATUS")){snprintf(out,cap,"OK PGSTATUS");return true;}return false;}
static void pump(void){for(int i=0;i<100;i++)usb_service();}static void send(const char*s){rx=s;pump();}static void step(void){synth_step();pump();}
int main(void){
 app_main();tud_mount_cb();tud_cdc_line_state_cb(0,true,false);
 send("PGSTATUS\n");step();assert(strstr(tx,"OK id=1 PGSTATUS"));
 send("PGBEGIN 4\n");step();assert(strstr(tx,"OK id=2 PGBEGIN"));send("PGDATA 50475031\n");step();send("PGCOMMIT\n");step();assert(strstr(tx,"OK id=4 PGCOMMIT"));
 send("PGBEGIN 5\n");step();send("PGDATA 5047\n");step();send("PGCOMMIT\n");step();assert(strstr(tx,"ERR id=7 PROFILE"));
 mock_active=true;send("PGBEGIN 4\n");step();assert(strstr(tx,"ERR id=8 BUSY"));mock_active=false;
 send("PGABORT\n");step();assert(strstr(tx,"OK id=9 PGABORT"));
 puts("polyglot adapter control PASS");return 0;
}
