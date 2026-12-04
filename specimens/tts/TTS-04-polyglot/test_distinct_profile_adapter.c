/* Distinct-phonology regression informed by witness
 * 7994feeee3dd9619fadaf01212d981482733ee7e; USB/RTOS doubles only. */
#define main previous_positive_witness_main
#include "test_control_adapter.c"
#undef main

#define CAP_PACKETS 64u
#define CAP_SAMPLES (CAP_PACKETS * TTS_AUDIO_PACKET_SAMPLES)
static int16_t base_pcm[CAP_SAMPLES], vesper_pcm[CAP_SAMPLES], replay_pcm[CAP_SAMPLES];
static uint8_t distinct[2048];

static void upload_distinct(const uint8_t *data,size_t size,bool corrupt,
                            const uint8_t *active_after){
    char command[384], expected_text[128];
    assert(size>=12 && size<=sizeof distinct);
    snprintf(command,sizeof command,"PGBEGIN %u\n",(unsigned)size);
    snprintf(expected_text,sizeof expected_text," PGBEGIN bytes=%u",(unsigned)size);
    control(command,expected_text);
    for(size_t start=0;start<size;start+=160){
        size_t n=size-start;if(n>160)n=160;
        memcpy(command,"PGDATA ",7);
        for(size_t i=0;i<n;i++){
            unsigned x=data[start+i];
            if(corrupt&&start+i==size-1)x^=1u;
            snprintf(command+7+2*i,3,"%02x",x);
        }
        command[7+2*n]='\n';command[8+2*n]='\0';
        snprintf(expected_text,sizeof expected_text," PGDATA received=%u remaining=%u",
                 (unsigned)(start+n),(unsigned)(size-start-n));
        control(command,expected_text);
    }
    if(corrupt)control("PGCOMMIT\n"," PROFILE_INVALID");
    else {
        snprintf(expected_text,sizeof expected_text," PGCOMMIT phones=%u rules=%u",
                 (unsigned)data[4],(unsigned)data[5]);
        control("PGCOMMIT\n",expected_text);
    }
    snprintf(expected_text,sizeof expected_text,
             " PGSTATUS phones=%u rules=%u staging=0 received=0 expected=0",
             (unsigned)active_after[4],(unsigned)active_after[5]);
    control("PGSTATUS\n",expected_text);
}

static void capture_phrase(const char *command,const char *expect,
                           int16_t *out,const char *label){
    uint32_t before=tts_transport_utterance(&transport);
    send(command);
    assert(strstr(tx,"OK id=")&&strstr(tx,expect));
    assert(tts_transport_utterance(&transport)!=before);
    assert(engine_session==tts_transport_session(&transport));
    assert(engine_generation==tts_transport_utterance(&transport));
    unsigned nonzero=0;
    for(unsigned i=0;i<CAP_PACKETS;i++){
        if(i)step();
        nonzero+=receive();
        memcpy(out+i*TTS_AUDIO_PACKET_SAMPLES,captured,sizeof captured);
    }
    printf("DISTINCT %s nonzero=%u samples=%u\n",label,nonzero,(unsigned)CAP_SAMPLES);
    assert(nonzero>0);
    send("CANCEL\n");assert(strstr(tx," CANCEL generation="));assert(receive()==0);
}

static void partial_upload_then_session_change(bool disconnect){
    control("PGBEGIN 12\n"," PGBEGIN bytes=12");
    control("PGDATA 50475031\n"," PGDATA received=4 remaining=8");
    control("SAY hello\n"," BUSY");
    if(disconnect){
        tud_umount_cb();
        tud_mount_cb();
        tud_cdc_line_state_cb(0,true,false);
    }else{
        tud_cdc_line_state_cb(0,false,false);
        step();
        tud_cdc_line_state_cb(0,true,false);
    }
    step();
    open_stream();
    control("PGSTATUS\n"," phones=8 rules=8 staging=0 received=0 expected=0");
    control("PGDATA 50475031\n"," PROFILE_STATE");
    control("PGCOMMIT\n"," PROFILE_INCOMPLETE");
    control("PGSTATUS\n"," phones=8 rules=8 staging=0 received=0 expected=0");
}

static void partial_upload_then_cancel(void){
    control("PGBEGIN 12\n"," PGBEGIN bytes=12");
    control("PGDATA 50475031\n"," PGDATA received=4 remaining=8");
    control("SAY hello\n"," BUSY");
    send("CANCEL\n");assert(strstr(tx," CANCEL generation="));assert(receive()==0);
    control("PGSTATUS\n"," phones=8 rules=8 staging=0 received=0 expected=0");
    control("PGDATA 50475031\n"," PROFILE_STATE");
    capture_phrase("PGSAY kh\n"," PGSAY units=1",replay_pcm,
                   "Vesper profile retained after CANCEL");
    assert(memcmp(vesper_pcm,replay_pcm,sizeof vesper_pcm)==0);
}

int main(int argc,char **argv){
    assert(setvbuf(stdout,NULL,_IONBF,0)==0);assert(argc==2);
    FILE *f=fopen(argv[1],"rb");assert(f);
    size_t n=fread(distinct,1,sizeof distinct,f);
    assert(!ferror(f)&&feof(f)&&fclose(f)==0);
    assert(n>=12&&n<sizeof distinct&&memcmp(distinct,"PGP1",4)==0);
    assert(distinct[4]==8&&distinct[5]==8);
    assert(pg_default[4]==40&&pg_default[5]==36);
    app_main();tud_mount_cb();tud_cdc_line_state_cb(0,true,false);open_stream();
    control("PGPHON KHA\n"," PROFILE_PARSE");
    capture_phrase("PGSAY kh\n"," PGSAY units=2",base_pcm,"base K+HH");
    upload_distinct(distinct,n,false,distinct);
    capture_phrase("PGSAY kh\n"," PGSAY units=1",vesper_pcm,"Vesper KHA");
    unsigned changed=0;
    for(unsigned i=0;i<CAP_SAMPLES;i++)changed+=base_pcm[i]!=vesper_pcm[i];
    printf("DISTINCT changed PCM samples=%u/%u\n",changed,(unsigned)CAP_SAMPLES);
    assert(changed>0);
    capture_phrase("SAY hello\n"," SAY units=",replay_pcm,
                   "shared SAY retains base inventory after Vesper upload");
    capture_phrase("PHON AE1\n"," PHON units=",replay_pcm,
                   "shared PHON retains base inventory after Vesper upload");
    capture_phrase("PGPHON KHA\n"," PGPHON units=1",replay_pcm,"Vesper explicit KHA");
    /* No vowel stress in either KHA plan. Same profile/phone, same output. */
    assert(memcmp(vesper_pcm,replay_pcm,sizeof vesper_pcm)==0);
    partial_upload_then_cancel();
    partial_upload_then_session_change(false);
    capture_phrase("PGSAY kh\n"," PGSAY units=1",replay_pcm,"Vesper after DTR session change");
    assert(memcmp(vesper_pcm,replay_pcm,sizeof vesper_pcm)==0);
    partial_upload_then_session_change(true);
    capture_phrase("PGSAY kh\n"," PGSAY units=1",replay_pcm,"Vesper after USB disconnect");
    assert(memcmp(vesper_pcm,replay_pcm,sizeof vesper_pcm)==0);
    upload_distinct(pg_default,sizeof pg_default,true,distinct);
    capture_phrase("PGSAY kh\n"," PGSAY units=1",replay_pcm,"Vesper after corrupt base");
    assert(memcmp(vesper_pcm,replay_pcm,sizeof vesper_pcm)==0);
    upload_distinct(pg_default,sizeof pg_default,false,pg_default);
    control("PGPHON KHA\n"," PROFILE_PARSE");
    capture_phrase("PGSAY kh\n"," PGSAY units=2",replay_pcm,"restored base K+HH");
    assert(memcmp(base_pcm,replay_pcm,sizeof base_pcm)==0);
    puts("DISTINCT PROFILE PASS (proposed correction, native callbacks only)");
    return 0;
}
