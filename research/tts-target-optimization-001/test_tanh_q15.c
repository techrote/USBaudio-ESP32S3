#include "tanh_q15.h"

#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>

int main(void) {
    float previous = -1.0f;
    double squared_error = 0.0;
    float max_error = 0.0f;
    unsigned samples = 0u;

    for (int i = -16384; i <= 16384; ++i) {
        const float x = (float)i / 1024.0f;
        const float actual = tts_target_tanh_q15(x);
        const float expected = tanhf(x);
        const float error = fabsf(actual - expected);
        assert(isfinite(actual));
        assert(actual >= -1.0f && actual <= 1.0f);
        assert(actual >= previous);
        assert(error < 0.00015f);
        assert(fabsf(actual + tts_target_tanh_q15(-x)) < 0.000001f);
        previous = actual;
        if (error > max_error) max_error = error;
        squared_error += (double)error * (double)error;
        ++samples;
    }

    assert(tts_target_tanh_q15(INFINITY) == 1.0f);
    assert(tts_target_tanh_q15(-INFINITY) == -1.0f);
    assert(isnan(tts_target_tanh_q15(NAN)));
    assert(tts_target_tanh_q15(0.0f) == 0.0f);
    assert(tts_target_tanh_q15(-0.0f) == 0.0f);
    assert(tts_target_tanh_q15(100.0f) == 1.0f);
    assert(tts_target_tanh_q15(-100.0f) == -1.0f);
    assert(tts_target_tanh_q15(nextafterf(8.0f, 0.0f)) == 1.0f);
    assert(tts_target_tanh_q15(nextafterf(-8.0f, 0.0f)) == -1.0f);
    assert(tts_target_tanh_q15_table_bytes() == 513u * sizeof(int16_t));

    printf("tanh_q15 PASS samples=%u max_abs_error=%g rms_error=%g table_bytes=%zu\n",
           samples, max_error, sqrt(squared_error / (double)samples),
           tts_target_tanh_q15_table_bytes());
    return 0;
}
