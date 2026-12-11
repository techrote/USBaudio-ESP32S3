#include "tts_frontend.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void json_string(FILE *f, const char *s) {
    fputc('"', f);
    for (; *s; ++s) {
        unsigned char c=(unsigned char)*s;
        if (c=='"'||c=='\\') { fputc('\\',f); fputc(c,f); }
        else if (c>=32 && c<127) fputc(c,f);
        else fprintf(f,"\\u%04x",(unsigned)c);
    }
    fputc('"', f);
}

int main(int argc,char **argv) {
    const char *text=NULL,*phon=NULL,*out=NULL;
    for (int i=1;i<argc;++i) {
        if (!strcmp(argv[i],"--text") && i+1<argc) text=argv[++i];
        else if (!strcmp(argv[i],"--phonemes") && i+1<argc) phon=argv[++i];
        else if (!strcmp(argv[i],"--out") && i+1<argc) out=argv[++i];
        else return 2;
    }
    if ((!text && !phon) || (text && phon) || !out) return 2;
    tts_plan_t plan;
    tts_parse_result_t pr=text?tts_plan_text(&plan,text):tts_plan_phonemes(&plan,phon);
    if (pr!=TTS_PARSE_OK) { fprintf(stderr,"parse=%d\n",pr); return 3; }
    FILE *f=fopen(out,"wb"); if(!f) return 4;
    fprintf(f,"{\n  \"count\": %u,\n  \"source_chars\": %u,\n  \"terminal\": %u,\n  \"units\": [\n",
            (unsigned)plan.count,(unsigned)plan.source_chars,(unsigned)plan.terminal);
    for (unsigned i=0;i<plan.count;++i) {
        const tts_unit_t *u=&plan.units[i];
        fprintf(f,"    {\"phone\": "); json_string(f,tts_phone_name((tts_phone_t)u->phone));
        fprintf(f,", \"stress\": %u, \"duration_ms\": %u, \"pitch_step\": %d}%s\n",
                (unsigned)u->stress,(unsigned)u->duration_ms,(int)u->pitch_step,
                i+1u<plan.count?",":"");
    }
    fprintf(f,"  ]\n}\n");
    int failed=ferror(f);
    if (fclose(f)!=0 || failed) return 4;
    return 0;
}
