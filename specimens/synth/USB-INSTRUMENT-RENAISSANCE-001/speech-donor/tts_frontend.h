#ifndef TTS_FRONTEND_H
#define TTS_FRONTEND_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define TTS_MAX_UNITS 256u
#define TTS_MAX_TEXT 384u

typedef enum {
    TTS_PAUSE = 0,
    TTS_AA, TTS_AE, TTS_AH, TTS_AO, TTS_AW, TTS_AY,
    TTS_B, TTS_CH, TTS_D, TTS_DH, TTS_EH, TTS_ER, TTS_EY,
    TTS_F, TTS_G, TTS_HH, TTS_IH, TTS_IY, TTS_JH, TTS_K,
    TTS_L, TTS_M, TTS_N, TTS_NG, TTS_OW, TTS_OY, TTS_P,
    TTS_R, TTS_S, TTS_SH, TTS_T, TTS_TH, TTS_UH, TTS_UW,
    TTS_V, TTS_W, TTS_Y, TTS_Z, TTS_ZH,
    TTS_PHONE_COUNT
} tts_phone_t;

typedef struct {
    uint8_t phone;
    uint8_t stress;
    uint16_t duration_ms;
    int8_t pitch_step;
} tts_unit_t;

typedef struct {
    tts_unit_t units[TTS_MAX_UNITS];
    uint16_t count;
    uint16_t source_chars;
    uint8_t terminal;
} tts_plan_t;

typedef enum {
    TTS_PARSE_OK = 0,
    TTS_PARSE_EMPTY = -1,
    TTS_PARSE_TOO_LONG = -2,
    TTS_PARSE_TOO_MANY_UNITS = -3,
    TTS_PARSE_BAD_CHARACTER = -4,
    TTS_PARSE_BAD_PHONEME = -5,
    TTS_PARSE_BAD_ARGUMENT = -6
} tts_parse_result_t;

void tts_plan_clear(tts_plan_t *plan);
tts_parse_result_t tts_plan_text(tts_plan_t *plan, const char *text);
tts_parse_result_t tts_plan_phonemes(tts_plan_t *plan, const char *symbols);
const char *tts_phone_name(tts_phone_t phone);
bool tts_phone_is_vowel(tts_phone_t phone);

#ifdef __cplusplus
}
#endif
#endif
