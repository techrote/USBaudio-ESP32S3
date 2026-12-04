/* PCM output gain ramp only. No synthesis or event architecture is imposed. */
#ifndef SYNTH_PCM_TRANSITION_H
#define SYNTH_PCM_TRANSITION_H
#include <stdint.h>
typedef struct {
    float level, target, increment;
    uint32_t remaining;
} synth_fade_t;
static inline void synth_fade_reset(synth_fade_t *f, float level) {
    f->level = f->target = level; f->increment = 0; f->remaining = 0;
}
static inline void synth_fade_to(synth_fade_t *f, float target, uint32_t frames) {
    f->target = target; f->remaining = frames;
    if (!frames) { f->level = target; f->increment = 0; }
    else f->increment = (target - f->level) / (float)frames;
}
static inline float synth_fade_next(synth_fade_t *f) {
    float current = f->level;
    if (f->remaining) {
        f->level += f->increment;
        if (--f->remaining == 0) f->level = f->target;
    }
    return current;
}
#endif
