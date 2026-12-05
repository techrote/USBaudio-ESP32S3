#include "tts_frontend.h"
#include "microvox.h"
#include "lpc_speak.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

static void le16(FILE*f,uint16_t v){fputc(v&255,f);fputc(v>>8,f);} static void le32(FILE*f,uint32_t v){le16(f,v&65535);le16(f,v>>16);}
static void wav_header(FILE*f,uint32_t frames,uint32_t sr){uint32_t bytes=frames*2;fwrite("RIFF",1,4,f);le32(f,36+bytes);fwrite("WAVEfmt ",1,8,f);le32(f,16);le16(f,1);le16(f,1);le32(f,sr);le32(f,sr*2);le16(f,2);le16(f,16);fwrite("data",1,4,f);le32(f,bytes);}
static int16_t q16(float x){if(x>0.999f)x=.999f;if(x<-.999f)x=-.999f;return (int16_t)lrintf(x*32767.0f);}
int main(int argc,char**argv){
    const char *engine=NULL,*text=NULL,*phon=NULL,*out=NULL; int rate=100,pitch=0,stress=100,voice=1;
    for(int i=1;i<argc;++i){
        if(!strcmp(argv[i],"--engine")&&i+1<argc)engine=argv[++i]; else if(!strcmp(argv[i],"--text")&&i+1<argc)text=argv[++i];
        else if(!strcmp(argv[i],"--phonemes")&&i+1<argc)phon=argv[++i]; else if(!strcmp(argv[i],"--out")&&i+1<argc)out=argv[++i];
        else if(!strcmp(argv[i],"--rate")&&i+1<argc)rate=atoi(argv[++i]); else if(!strcmp(argv[i],"--pitch")&&i+1<argc)pitch=atoi(argv[++i]);
        else if(!strcmp(argv[i],"--stress")&&i+1<argc)stress=atoi(argv[++i]); else if(!strcmp(argv[i],"--voice")&&i+1<argc)voice=atoi(argv[++i]); else return 2;
    }
    if(!engine||(!text&&!phon)||!out)return 2;
    tts_plan_t plan; tts_parse_result_t pr=text?tts_plan_text(&plan,text):tts_plan_phonemes(&plan,phon); if(pr!=TTS_PARSE_OK){fprintf(stderr,"parse=%d\n",pr);return 3;}
    uint64_t ms=0;for(unsigned i=0;i<plan.count;++i)ms+=plan.units[i].duration_ms; ms=ms*100u/(rate<50?50:(rate>200?200:rate));
    uint32_t frames=(uint32_t)((ms+250u)*48u); if(frames<4800)frames=4800; if(frames>48000u*60u)frames=48000u*60u;
    FILE*f=fopen(out,"wb");if(!f)return 4;wav_header(f,frames,48000);float buf[96];uint32_t done=0;
    if(!strcmp(engine,"microvox")){
        microvox_t s;microvox_init(&s,48000);microvox_settings_t c={rate,pitch,stress,voice};if(!microvox_start(&s,&plan,&c))return 5;
        while(done<frames){size_t n=frames-done>96?96:frames-done;microvox_render(&s,buf,n);for(size_t j=0;j<n;++j)le16(f,(uint16_t)q16(buf[j]));done+=(uint32_t)n;}
    }else if(!strcmp(engine,"lpc")){
        lpc_speak_t s;lpc_speak_init(&s,48000);lpc_speak_settings_t c={rate,pitch,stress,voice};if(!lpc_speak_start(&s,&plan,&c))return 5;
        while(done<frames){size_t n=frames-done>96?96:frames-done;lpc_speak_render(&s,buf,n);for(size_t j=0;j<n;++j)le16(f,(uint16_t)q16(buf[j]));done+=(uint32_t)n;}
    }else return 6;
    fclose(f);return 0;
}
