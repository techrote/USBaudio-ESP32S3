#ifndef TTS_TARGET_OPT_TANH_Q15_H
#define TTS_TARGET_OPT_TANH_Q15_H

#include <stddef.h>

/* Research-only substitute used with -Dtanhf=tts_target_tanh_q15. */
float tts_target_tanh_q15(float value);
size_t tts_target_tanh_q15_table_bytes(void);

#endif
