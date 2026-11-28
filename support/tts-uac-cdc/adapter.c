#include <math.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "audio_queue.h"
#include "engine_binding.h"
#include "tts_frontend.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_private/usb_phy.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "tusb.h"

#define CMD_CAPACITY 4u
#define CMD_BYTES 384u
#define RESP_CAPACITY 4u
#define RESP_BYTES 384u

typedef struct { char text[CMD_BYTES]; } command_t;
typedef struct { char text[RESP_BYTES]; } response_t;
static command_t commands[CMD_CAPACITY];
static response_t responses[RESP_CAPACITY];
static _Atomic uint32_t cmd_head,cmd_tail,resp_head,resp_tail;
static _Atomic uint32_t epoch;
static _Atomic bool stream_active;
static _Atomic bool resume_stream;
static _Atomic uint32_t underflows,packets,command_drops,response_drops,parse_errors,render_over_1ms,render_max_us,clip_count,fifo_short_writes;
static _Atomic int volume_db256;
static _Atomic unsigned master_mute;
static tts_audio_queue_t audio_queue;
static tts_control_settings_t settings={100,0,100,1};

static void update_max(_Atomic uint32_t *counter,uint32_t value){uint32_t old=atomic_load_explicit(counter,memory_order_relaxed);while(value>old&&!atomic_compare_exchange_weak_explicit(counter,&old,value,memory_order_relaxed,memory_order_relaxed)){} }
static void stream_set(bool enabled){atomic_store_explicit(&stream_active,false,memory_order_release);atomic_fetch_add_explicit(&epoch,1u,memory_order_acq_rel);atomic_store_explicit(&stream_active,enabled,memory_order_release);}
void tud_mount_cb(void){atomic_store(&resume_stream,false);stream_set(false);} void tud_umount_cb(void){atomic_store(&resume_stream,false);stream_set(false);} 
void tud_suspend_cb(bool remote_wakeup_en){(void)remote_wakeup_en;atomic_store(&resume_stream,atomic_load(&stream_active));stream_set(false);} void tud_resume_cb(void){stream_set(atomic_load(&resume_stream));}
bool tud_audio_set_itf_close_ep_cb(uint8_t rhport,tusb_control_request_t const*r){(void)rhport;(void)r;atomic_store(&resume_stream,false);stream_set(false);return true;}
bool tud_audio_set_itf_cb(uint8_t rhport,tusb_control_request_t const*r){(void)rhport;unsigned itf=tu_le16toh(r->wIndex),alt=tu_le16toh(r->wValue);if(itf!=1||alt>1)return false;atomic_store(&resume_stream,alt==1);stream_set(alt==1);return true;}

bool tud_audio_tx_done_isr(uint8_t rhport,uint16_t n,uint8_t func,uint8_t ep,uint8_t alt){(void)rhport;(void)n;(void)func;(void)ep;(void)alt;int16_t pcm[TTS_AUDIO_PACKET_SAMPLES];uint32_t e=atomic_load_explicit(&epoch,memory_order_acquire);bool running=atomic_load_explicit(&stream_active,memory_order_acquire);bool have=tts_audio_queue_pop(&audio_queue,e,pcm);if(!running||e!=atomic_load_explicit(&epoch,memory_order_acquire)){memset(pcm,0,sizeof(pcm));have=false;}if(running&&!have)atomic_fetch_add_explicit(&underflows,1,memory_order_relaxed);if(tud_audio_write(pcm,sizeof(pcm))!=sizeof(pcm))atomic_fetch_add_explicit(&fifo_short_writes,1,memory_order_relaxed);atomic_fetch_add_explicit(&packets,1,memory_order_relaxed);return true;}

static void le16(uint8_t*p,uint16_t v){p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);} static void le32(uint8_t*p,uint32_t v){le16(p,(uint16_t)v);le16(p+2,(uint16_t)(v>>16));}
bool tud_audio_get_req_entity_cb(uint8_t rhport,tusb_control_request_t const*r){uint16_t index=tu_le16toh(r->wIndex),value=tu_le16toh(r->wValue);if((index&255)!=0)return false;uint8_t out[14]={0};uint8_t entity=(uint8_t)(index>>8),sel=(uint8_t)(value>>8),ch=(uint8_t)value,req=r->bRequest;uint16_t want=tu_le16toh(r->wLength);size_t size=0;if(ch!=0)return false;if(entity==4&&sel==1&&req==AUDIO_CS_REQ_CUR){le32(out,48000);size=4;}else if(entity==4&&sel==1&&req==AUDIO_CS_REQ_RANGE){le16(out,1);le32(out+2,48000);le32(out+6,48000);le32(out+10,0);size=14;}else if(entity==4&&sel==2&&req==AUDIO_CS_REQ_CUR){out[0]=1;size=1;}else if(entity==2&&sel==1&&req==AUDIO_CS_REQ_CUR){out[0]=(uint8_t)atomic_load(&master_mute);size=1;}else if(entity==2&&sel==2&&req==AUDIO_CS_REQ_CUR){le16(out,(uint16_t)(int16_t)atomic_load(&volume_db256));size=2;}else if(entity==2&&sel==2&&req==AUDIO_CS_REQ_RANGE){le16(out,1);le16(out+2,(uint16_t)(int16_t)(-60*256));le16(out+4,0);le16(out+6,256);size=8;}if(!size||!want)return false;if(size>want)size=want;return tud_audio_buffer_and_schedule_control_xfer(rhport,r,out,(uint16_t)size);}
bool tud_audio_set_req_entity_cb(uint8_t rhport,tusb_control_request_t const*r,uint8_t*data){(void)rhport;uint16_t index=tu_le16toh(r->wIndex),value=tu_le16toh(r->wValue);if((index&255)!=0)return false;uint8_t entity=(uint8_t)(index>>8),sel=(uint8_t)(value>>8),ch=(uint8_t)value;if(entity!=2||ch!=0||r->bRequest!=AUDIO_CS_REQ_CUR)return false;uint16_t n=tu_le16toh(r->wLength);if(sel==1&&n==1&&data[0]<=1){atomic_store(&master_mute,data[0]);return true;}if(sel==2&&n==2){int32_t v=(int32_t)((uint32_t)data[0]|((uint32_t)data[1]<<8));if(v>=32768)v-=65536;if(v<-60*256||v>0||v%256)return false;atomic_store(&volume_db256,v);return true;}return false;}

static bool command_push(const char*line){uint32_t h=atomic_load_explicit(&cmd_head,memory_order_relaxed),t=atomic_load_explicit(&cmd_tail,memory_order_acquire);if(h-t>=CMD_CAPACITY){atomic_fetch_add(&command_drops,1);return false;}snprintf(commands[h%CMD_CAPACITY].text,CMD_BYTES,"%s",line);atomic_store_explicit(&cmd_head,h+1,memory_order_release);return true;}
static bool command_pop(command_t*out){uint32_t t=atomic_load_explicit(&cmd_tail,memory_order_relaxed),h=atomic_load_explicit(&cmd_head,memory_order_acquire);if(t==h)return false;*out=commands[t%CMD_CAPACITY];atomic_store_explicit(&cmd_tail,t+1,memory_order_release);return true;}
static void response_push(const char*text){uint32_t h=atomic_load_explicit(&resp_head,memory_order_relaxed),t=atomic_load_explicit(&resp_tail,memory_order_acquire);if(h-t>=RESP_CAPACITY){atomic_fetch_add(&response_drops,1);return;}snprintf(responses[h%RESP_CAPACITY].text,RESP_BYTES,"%s",text);atomic_store_explicit(&resp_head,h+1,memory_order_release);}
static bool response_pop(response_t*out){uint32_t t=atomic_load_explicit(&resp_tail,memory_order_relaxed),h=atomic_load_explicit(&resp_head,memory_order_acquire);if(t==h)return false;*out=responses[t%RESP_CAPACITY];atomic_store_explicit(&resp_tail,t+1,memory_order_release);return true;}

static bool parse_int_range(const char*s,int lo,int hi,int*out){if(!s||!*s)return false;char*end=NULL;long v=strtol(s,&end,10);if(end==s||*end||v<lo||v>hi)return false;*out=(int)v;return true;}
static void process_command(const char*line){char response[RESP_BYTES];tts_plan_t plan;tts_parse_result_t pr;if(!strncmp(line,"SAY ",4)){pr=tts_plan_text(&plan,line+4);if(pr==TTS_PARSE_OK&&tts_engine_binding_start(&plan,&settings))snprintf(response,sizeof(response),"OK SAY units=%u\r\n",plan.count);else{atomic_fetch_add(&parse_errors,1);snprintf(response,sizeof(response),"ERR SAY parse=%d\r\n",pr);}response_push(response);return;}if(!strncmp(line,"PHON ",5)){pr=tts_plan_phonemes(&plan,line+5);if(pr==TTS_PARSE_OK&&tts_engine_binding_start(&plan,&settings))snprintf(response,sizeof(response),"OK PHON units=%u\r\n",plan.count);else{atomic_fetch_add(&parse_errors,1);snprintf(response,sizeof(response),"ERR PHON parse=%d\r\n",pr);}response_push(response);return;}struct{const char*name;int*target;int lo,hi;} opts[]={{"RATE ",&settings.rate_percent,50,200},{"PITCH ",&settings.pitch_cents,-1200,1200},{"STRESS ",&settings.stress_percent,50,200},{"VOICE ",&settings.voice,0,3}};for(unsigned i=0;i<sizeof(opts)/sizeof(opts[0]);++i){size_t n=strlen(opts[i].name);if(!strncmp(line,opts[i].name,n)){int v;if(parse_int_range(line+n,opts[i].lo,opts[i].hi,&v)){*opts[i].target=v;snprintf(response,sizeof(response),"OK %.*s%d\r\n",(int)(n-1),opts[i].name,v);}else snprintf(response,sizeof(response),"ERR RANGE\r\n");response_push(response);return;}}if(!strcmp(line,"CANCEL")){tts_engine_binding_cancel();response_push("OK CANCEL\r\n");return;}if(!strcmp(line,"STATUS")){snprintf(response,sizeof(response),"OK STATUS engine=%s active=%u rate=%d pitch=%d stress=%d voice=%d packets=%u underflows=%u cmd_drop=%u resp_drop=%u parse_err=%u render_max_us=%u render_over_1ms=%u clips=%u fifo_short=%u state_bytes=%u\r\n",tts_engine_binding_name(),tts_engine_binding_active()?1u:0u,settings.rate_percent,settings.pitch_cents,settings.stress_percent,settings.voice,(unsigned)atomic_load(&packets),(unsigned)atomic_load(&underflows),(unsigned)atomic_load(&command_drops),(unsigned)atomic_load(&response_drops),(unsigned)atomic_load(&parse_errors),(unsigned)atomic_load(&render_max_us),(unsigned)atomic_load(&render_over_1ms),(unsigned)atomic_load(&clip_count),(unsigned)atomic_load(&fifo_short_writes),(unsigned)tts_engine_binding_state_bytes());response_push(response);return;}if(!strcmp(line,"HELP")){response_push("OK HELP SAY <text> | PHON <phones> | RATE 50..200 | PITCH -1200..1200 | STRESS 50..200 | VOICE 0..3 | CANCEL | STATUS\r\n");return;}response_push("ERR COMMAND\r\n");}

static void synth_task(void*arg){(void)arg;float mono[TTS_AUDIO_PACKET_FRAMES];tts_audio_packet_t p;for(;;){command_t cmd;if(command_pop(&cmd))process_command(cmd.text);if(!atomic_load_explicit(&stream_active,memory_order_acquire)){vTaskDelay(pdMS_TO_TICKS(1));continue;}if(tts_audio_queue_count(&audio_queue)>=TTS_AUDIO_QUEUE_PACKETS-2){vTaskDelay(pdMS_TO_TICKS(1));continue;}uint32_t e=atomic_load_explicit(&epoch,memory_order_acquire);int64_t start=esp_timer_get_time();tts_engine_binding_render(mono,TTS_AUDIO_PACKET_FRAMES);uint32_t elapsed=(uint32_t)(esp_timer_get_time()-start);update_max(&render_max_us,elapsed);if(elapsed>1000)atomic_fetch_add(&render_over_1ms,1);float gain=atomic_load(&master_mute)?0.0f:powf(10.0f,(float)atomic_load(&volume_db256)/(256.0f*20.0f));p.epoch=e;for(unsigned i=0;i<TTS_AUDIO_PACKET_FRAMES;++i){float x=mono[i];if(!isfinite(x))x=0;if(x>.8f){x=.8f;atomic_fetch_add(&clip_count,1);}if(x<-.8f){x=-.8f;atomic_fetch_add(&clip_count,1);}int16_t q=(int16_t)lrintf(x*gain*32767.0f);p.pcm[2*i]=q;p.pcm[2*i+1]=q;}(void)tts_audio_queue_push(&audio_queue,&p);}}

static void usb_service(void){static char line[CMD_BYTES];static size_t used=0;static bool overflow=false;uint8_t buf[64];while(tud_cdc_available()){uint32_t n=tud_cdc_read(buf,sizeof(buf));for(uint32_t i=0;i<n;++i){char c=(char)buf[i];if(c=='\r'||c=='\n'){if(overflow){tud_cdc_write_str("ERR LINE_TOO_LONG\r\n");tud_cdc_write_flush();overflow=false;used=0;continue;}if(used){line[used]=0;if(!command_push(line)){tud_cdc_write_str("ERR BUSY\r\n");tud_cdc_write_flush();}used=0;}continue;}if((unsigned char)c<32||c==127)continue;if(used+1<CMD_BYTES&&!overflow)line[used++]=c;else overflow=true;}}response_t r;while(response_pop(&r)){tud_cdc_write_str(r.text);tud_cdc_write_flush();}}
static void usb_task(void*arg){(void)arg;for(;;){tud_task();usb_service();}}

void app_main(void){tts_audio_queue_init(&audio_queue);tts_engine_binding_init();atomic_store(&volume_db256,0);atomic_store(&master_mute,0);usb_phy_handle_t phy;usb_phy_config_t cfg={.controller=USB_PHY_CTRL_OTG,.otg_mode=USB_OTG_MODE_DEVICE,.target=USB_PHY_TARGET_INT};ESP_ERROR_CHECK(usb_new_phy(&cfg,&phy));const tusb_rhport_init_t init={.role=TUSB_ROLE_DEVICE,.speed=TUSB_SPEED_FULL};ESP_ERROR_CHECK(tusb_init(0,&init)?ESP_OK:ESP_FAIL);ESP_ERROR_CHECK(xTaskCreatePinnedToCore(synth_task,"tts-dsp",8192,NULL,5,NULL,1)==pdPASS?ESP_OK:ESP_ERR_NO_MEM);ESP_ERROR_CHECK(xTaskCreatePinnedToCore(usb_task,"tts-usb",4096,NULL,6,NULL,0)==pdPASS?ESP_OK:ESP_ERR_NO_MEM);ESP_LOGI("tts","UAC2 48k stereo capture + CDC control, engine=%s state=%u bytes, no PSRAM",tts_engine_binding_name(),(unsigned)tts_engine_binding_state_bytes());}
