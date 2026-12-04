#ifndef TTS_ENGINE_BINDING_H
#define TTS_ENGINE_BINDING_H
#include <stdbool.h>
#include <stddef.h>
#include "tts_frontend.h"
typedef struct { int rate_percent; int pitch_cents; int stress_percent; int voice; } tts_control_settings_t;
void tts_engine_binding_init(void);
bool tts_engine_binding_start(const tts_plan_t *plan,const tts_control_settings_t *settings);
size_t tts_engine_binding_render(float *mono,size_t frames);
void tts_engine_binding_cancel(void);
bool tts_engine_binding_active(void);
size_t tts_engine_binding_state_bytes(void);
const char *tts_engine_binding_name(void);
#ifdef TTS_ENGINE_CONTROL
typedef enum {
    TTS_CONTROL_UNHANDLED = 0,
    TTS_CONTROL_REPLY,
    TTS_CONTROL_STARTED
} tts_engine_control_result_t;
tts_engine_control_result_t tts_engine_binding_control(const char *command,
                                                       char *response,
                                                       size_t response_capacity);
#endif
#endif
