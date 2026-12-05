#include "tts_frontend.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    tts_plan_t a,b;
    assert(tts_plan_text(&a,"Hello, world 123!")==TTS_PARSE_OK);
    assert(a.count>8 && a.count<TTS_MAX_UNITS);
    assert(a.terminal=='!');
    assert(tts_plan_text(&b,"Hello, world 123!")==TTS_PARSE_OK);
    assert(a.count==b.count && memcmp(a.units,b.units,a.count*sizeof(a.units[0]))==0);
    assert(tts_plan_phonemes(&a,"HH EH1 L OW PAU W ER1 L D")==TTS_PARSE_OK);
    assert(a.count==9);
    assert(tts_plan_phonemes(&a,"HH NOTAPHONE")==TTS_PARSE_BAD_PHONEME);
    assert(tts_plan_text(&a,"\x01")==TTS_PARSE_BAD_CHARACTER);
    char huge[TTS_MAX_TEXT+3]; memset(huge,'a',sizeof(huge)); huge[sizeof(huge)-1]=0;
    assert(tts_plan_text(&a,huge)==TTS_PARSE_TOO_LONG);
    printf("frontend PASS\n");
    return 0;
}
