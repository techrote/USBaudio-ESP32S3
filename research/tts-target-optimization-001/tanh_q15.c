#include "tanh_q15.h"

#include <math.h>
#include <stdint.h>

#define TTS_TANH_Q15_COUNT 513u
#define TTS_TANH_Q15_MIN (-8.0f)
#define TTS_TANH_Q15_MAX (8.0f)
#define TTS_TANH_Q15_SCALE (32.0f)
/* Constant-folded by C; multiplying avoids software float division per sample. */
#define TTS_TANH_Q15_TO_UNIT (1.0f / 32767.0f)

static const int16_t q15_table[TTS_TANH_Q15_COUNT] = {
#include "tanh_q15_table.inc"
};

float tts_target_tanh_q15(float value) {
    if (isnan(value)) return value;
    if (value <= TTS_TANH_Q15_MIN) return -1.0f;
    if (value >= TTS_TANH_Q15_MAX) return 1.0f;

    const float position = (value - TTS_TANH_Q15_MIN) * TTS_TANH_Q15_SCALE;
    /* The float position can round to 512 for values immediately below +8. */
    if (position >= (float)(TTS_TANH_Q15_COUNT - 1u)) return 1.0f;
    const unsigned index = (unsigned)position;
    const float fraction = position - (float)index;
    const float left = (float)q15_table[index] * TTS_TANH_Q15_TO_UNIT;
    const float right = (float)q15_table[index + 1u] * TTS_TANH_Q15_TO_UNIT;
    return left + fraction * (right - left);
}

/* GNU ld --wrap=tanhf redirects only PR #30 engine calls at link time. */
float __wrap_tanhf(float value) {
    return tts_target_tanh_q15(value);
}

size_t tts_target_tanh_q15_table_bytes(void) {
    return sizeof(q15_table);
}
