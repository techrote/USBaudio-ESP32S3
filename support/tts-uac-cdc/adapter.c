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
#define RESP_BYTES 256u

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
static void process_command(const char*line){char response[RESP_BYTES];tts_plan_t plan;tts_parse_result_t pr;if(!strncmp(line,"SAY ",4)){pr=tts_plan_text(&plan,line+4);if(pr==TTS_PARSE_OK&&tts_engine_binding_start(&plan,&settings))snprintf(response,sizeof(response),"OK SAY units=%u\r\n",plan.count);else{atomic_fetch_add(&parse_errors,1);snprintf(response,sizeof(response),"ERR SAY parse=%d\r\n",pr);}response_push(response);return;}if(!strncmp(line,"PHON ",5)){pr=tts_plan_phonemes(&plan,line+5);if(pr==TTS_PARSE_OK&&tts_engine_binding_start(&plan,&settings))snprintf(response,sizeof(response),"OK PHON units=%u\r\n",plan.count);else{atomic_fetch_add(&parse_errors,1);snprintf(response,sizeof(response),"ERR PHON parse=%d\r\n",pr);}response_push(response);return;}struct{const char*name;int*target;int lo,hi;} opts[]={{"RATE ",&settings.rate_percent,50,200},{"PITCH ",&settings.pitch_cents,-1200,1200},{"STRESS ",&settings.stress_percent,50,200},{"VOICE ",&settings.voice,0,3}};for(unsigned i=0;i<sizeof(opts)/sizeof(opts[0]);++i){size_t n=strlen(opts[i].name);if(!strncmp(line,opts[i].name,n)){int v;if(parse_int_range(line+n,opts[i].lo,opts[i].hi,&v)){*opts[i].target=v;snprintf(response,sizeof(response),"OK %.*s%d\r\n",(int)(n-1),opts[i].name,v);}else snprintf(response,sizeof(response),"ERR RANGE\r\n");response_push(response);return;}}if(!strcmp(line,"CANCEL")){tts_engine_binding_cancel();response_push("OK CANCEL\r\n");return;}if(!strcmp(line,"STATUS")){snprintf(response,sizeof(response),"OK STATUS engine=%s active=%u rate=%d pitch=%d stress=%d voice=%d packets=%u underflows=%u cmd_drop=%u resp_drop=%u parse_err=%u render_max_us=%u render_over_1ms=%u clips=%u fifo_short=%u state_bytes=%u\r\n",tts_engine_binding_name(),tts_engine_binding_active()?1u:0u,settings.rate_percent,settings.pitch_cents,settings.stress_percent,settings.voice,(unsigned)atomic_load(&packets),(unsigned)atomic_load(&underflows),(unsigned)atomic_load(&command_drops),(unsigned)atomic_load(™\ÜÛœÙWÙ›ÜÊK
[œÚYÛ™Y
X]ÛZX×ÛØY
	œ\œÙWÙ\œ›ÜœÊK
[œÚYÛ™Y
X]ÛZX×ÛØY
	œ™[™\—ÛX^Ý\ÊK
[œÚYÛ™Y
X]ÛZX×ÛØY
&VæFW%ö÷fW%ó×2’Â‡Vç6–væVB–FöÖ–5öÆöB‚f6Æ—ö6÷VçB’Â‡Vç6–væVB–FöÖ–5öÆöB‚g¦–fõ÷6†÷'E÷w&—FW2’Â‡Vç6–væVB—GG5öVæv–æUö&–æF–æu÷7FFUö'—FW2‚’“·&W7öç6U÷W6‚‡&W7öç6R“·&WGW&ã·Ö–b‚7G&6×†Æ–æRÂ$„TÅ"’—·&W7öç6U÷W6‚‚$ô²„TÅ4’ÇFW‡CâÂ„ôâÇ†öæW3âÂ$DRSâã#Â•D4‚Ó#âã#Â5E$U52Sâã#Âdô”4Râã2Â4ä4TÂÂ5DEU5Ç%Æâ"“·&WGW&ã·×&W7öç6U÷W6‚‚$U%"4ôÔÔäEÇ%Æâ"“·Ð §7FF–2fö–B7–çF…÷F6²‡fö–B¦&r—²‡fö–B–&s¶fÆöBÖöæõµEE5ôTD”õõ4´UEôe$ÔU5Ó·GG5öVF–õ÷6¶WE÷B¶f÷"ƒ³²—¶6öÖÖæE÷B6ÖC¶–b†6öÖÖæE÷÷‚f6ÖB’—&ö6W75ö6öÖÖæB†6ÖBçFW‡B“¶–b‚FöÖ–5öÆöEöW‡Æ–6—B‚g7G&VÕö7F—fRÆÖVÖ÷'•ö÷&FW%ö7V—&R’—·eF6´FVÆ’‡DÕ5õDõõD”4µ2ƒ’“¶6öçF–çVS·Ö–b‡GG5öVF–õ÷VWVUö6÷VçB‚fVF–õ÷VWVR“ãÕEE5ôTD”õõTUTUõ4´UE2Ó"—·eF6´FVÆ’‡DÕ5õDõõD”4µ2ƒ’“¶6öçF–çVS·×V–çC3%÷BSÖFöÖ–5öÆöEöW‡Æ–6—B‚fWö6‚ÆÖVÖ÷'•ö÷&FW%ö7V—&R“¶–çCcE÷B7F'CÖW7÷F–ÖW%övWE÷F–ÖR‚“·GG5öVæv–æUö&–æF–æu÷&VæFW"†ÖöæòÅEE5ôTD”õõ4´UEôe$ÔU2“·V–çC3%÷BVÆ6VCÒ‡V–çC3%÷B’†W7÷F–ÖW%övWE÷F–ÖR‚’×7F'B“·WFFUöÖ‚‚g&VæFW%öÖ…÷W2ÆVÆ6VB“¶–b†VÆ6VCã–FöÖ–5öfWF6…öFB‚g&VæFW%ö÷fW%ó×2Ã“¶fÆöBv–ãÖFöÖ–5öÆöB‚fÖ7FW%ö×WFR“óãc§÷vbƒãbÂ†fÆöB–FöÖ–5öÆöB‚gföÇVÖUöF##Sb’òƒ#Sbãb£#ãb’“·æWö6ƒÖS¶f÷"‡Vç6–væVB“Ó¶“ÅEE5ôTD”õõ4´UEôe$ÔU3²²¶’—¶fÆöBƒÖÖöæõ¶•Ó¶–b‚—6f–æ—FR‡‚’—ƒÓ¶–b‡ƒâã†b—·ƒÒã†c¶FöÖ–5öfWF6…öFB‚f6Æ—ö6÷VçBÃ“·Ö–b‡ƒÂÒã†b—·ƒÒÒã†c¶FöÖ–5öfWF6…öFB‚f6Æ—ö6÷VçBÃ“·Ö–çCe÷BÒ†–çCe÷B–Ç&–çFb‡‚¦v–â£3#scrãb“·ç6Õ³"¦•Ó×·ç6Õ³"¦’³Ó×·Ò‡fö–B—GG5öVF–õ÷VWVU÷W6‚‚fVF–õ÷VWVRÂg“·×Ð §7FF–2fö–BW6%÷6W'f–6R‡fö–B—·7FF–26†"Æ–æU´4ÔEô%•DU5Ó·7FF–26—¦U÷BW6VCÓ·7FF–2&ööÂ÷fW&fÆ÷sÖfÇ6S·V–çC…÷B'Ve³cEÓ·v†–ÆR‡GVEö6F5öf–Æ&ÆR‚’—·V–çC3%÷Bã×GVEö6F5÷&VB†'VbÇ6—¦Vöb†'Vb’“¶f÷"‡V–çC3%÷B“Ó¶“Æã²²¶’—¶6†"3Ò†6†"–'Ve¶•Ó¶–b†3ÓÒuÇ"wÇÆ3ÓÒuÆâr—¶–b†÷fW&fÆ÷r—·GVEö6F5÷w&—FU÷7G"‚$U%"Ä”äUõDôõôÄôäuÇ%Æâ"“·GVEö6F5÷w&—FUöfÇW6‚‚“¶÷fW&fÆ÷sÖfÇ6S·W6VCÓ¶6öçF–çVS·Ö–b‡W6VB—¶Æ–æU·W6VEÓÓ¶–b‚6öÖÖæE÷W6‚†Æ–æR’—·GVEö6F5÷w&—FU÷7G"‚$U%"%U5•Ç%Æâ"“·GVEö6F5÷w&—FUöfÇW6‚‚“·×W6VCÓ·Ö6öçF–çVS·Ö–b‚‡Vç6–væVB6†"–3Ã3'ÇÆ3ÓÓ#r–6öçF–çVS¶–b‡W6VB³Ä4ÔEô%•DU2bb÷fW&fÆ÷r–Æ–æU·W6VB²µÓÖ3¶VÇ6R÷fW&fÆ÷s×G'VS·××&W7öç6U÷B#·v†–ÆR‡&W7öç6U÷÷‚g"’—·GVEö6F5÷w&—FU÷7G"‡"çFW‡B“·GVEö6F5÷w&—FUöfÇW6‚‚“·×Ð§7FF–2fö–BW6%÷F6²‡fö–B¦&r—²‡fö–B–&s¶f÷"ƒ³²—·GVE÷F6²‚“·W6%÷6W'f–6R‚“·×Ð §fö–BöÖ–â‡fö–B—·GG5öVF–õ÷VWVUö–æ—B‚fVF–õ÷VWVR“·GG5öVæv–æUö&–æF–æuö–æ—B‚“¶FöÖ–5÷7F÷&R‚gföÇVÖUöF##SbÃ“¶FöÖ–5÷7F÷&R‚fÖ7FW%ö×WFRÃ“·W6%÷‡•ö†æFÆU÷B‡“·W6%÷‡•ö6öæf–u÷B6fs×²æ6öçG&öÆÆW#ÕU4%õ…•ô5E$ÅôõDrÂæ÷FuöÖöFSÕU4%ôõDuôÔôDUôDUd”4RÂçF&vWCÕU4%õ…•õD$tUEô”åGÓ´U5ôU%$õ%ô4„T4²‡W6%öæWu÷‡’‚f6frÂg‡’’“¶6öç7BGW6%÷&‡÷'Eö–æ—E÷B–æ—C×²ç&öÆSÕEU4%õ$ôÄUôDUd”4RÂç7VVCÕEU4%õ5TTEôeTÄÇÓ´U5ôU%$õ%ô4„T4²‡GW6%ö–æ—BƒÂf–æ—B“ôU5ôô³¤U5ôd”Â“´U5ôU%$õ%ô4„T4²‡…F6´7&VFU–ææVEFô6÷&R‡7–çF…÷F6²Â'GG2ÖG7"Ãƒ“"ÄåTÄÂÃRÄåTÄÂÃ“Ó×E53ôU5ôô³¤U5ôU%%ôäõôÔTÒ“´U5ôU%$õ%ô4„T4²‡…F6´7&VFU–ææVEFô6÷&R‡W6%÷F6²Â'GG2×W6""ÃC“bÄåTÄÂÃbÄåTÄÂÃ“Ó×E53ôU5ôô³¤U5ôU%%ôäõôÔTÒ“´U5ôÄôt’‚'GG2"Â%T3"C†²7FW&Vò6GW&R²4D26öçG&öÂÂVæv–æSÒW27FFSÒWR'—FW2Âæò5$Ò"ÇGG5öVæv–æUö&–æF–æuöæÖR‚’Â‡Vç6–væVB—GG5öVæv–æUö&–æF–æu÷7FFUö'—FW2‚’“·Ð