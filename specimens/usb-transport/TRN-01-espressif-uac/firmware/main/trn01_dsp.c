#include "trn01_dsp.h"

#include <limits.h>
#include <stddef.h>
#include <string.h>

static const int16_t s_sine_q15[257] = {
    0, 804, 1608, 2410, 3212, 4011, 4808, 5602, 6393, 7179, 7962, 8739,
    9512, 10278, 11039, 11793, 12539, 13279, 14010, 14732, 15446, 16151, 16846, 17530,
    18204, 18868, 19519, 20159, 20787, 21403, 22005, 22594, 23170, 23731, 24279, 24811,
    25329, 25832, 26319, 26790, 27245, 27683, 28105, 28510, 28898, 29268, 29621, 29956,
    30273, 30571, 30852, 31113, 31356, 31580, 31785, 31971, 32137, 32285, 32412, 32521,
    32609, 32678, 32728, 32757, 32767, 32757, 32728, 32678, 32609, 32521, 32412, 32285,
    32137, 31971, 31785, 31580, 31356, 31113, 30852, 30571, 30273, 29956, 29621, 29268,
    28898, 28510, 28105, 27683, 27245, 26790, 26319, 25832, 25329, 24811, 24279, 23731,
    23170, 22594, 22005, 21403, 20787, 20159, 19519, 18868, 18204, 17530, 16846, 16151,
    15446, 14732, 14010, 13279, 12539, 11793, 11039, 10278, 9512, 8739, 7962, 7179,
    6393, 5602, 4808, 4011, 3212, 2410, 1608, 804, 0, -804, -1608, -2410,
    -3212, -4011, -4808, -5602, -6393, -7179, -7962, -8739, -9512, -10278, -11039, -11793,
    -12539, -13279, -14010, -14732, -15446, -16151, -16846, -17530, -18204, -18868, -19519, -20159,
    -20787, -21403, -22005, -22594, -23170, -23731, -24279, -24811, -25329, -25832, -26319, -26790,
    -27245, -27683, -28105, -28510, -28898, -29268, -29621, -29956, -30273, -30571, -30852, -31113,
    -31356, -31580, -31785, -31971, -32137, -32285, -32412, -32521, -32609, -32678, -32728, -32757,
    -32767, -32757, -32728, -32678, -32609, -32521, -32412, -32285, -32137, -31971, -31785, -31580,
    -31356, -31113, -30852, -30571, -30273, -29956, -29621, -29268, -28898, -28510, -28105, -27683,
    -27245, -26790, -26319, -25832, -25329, -24811, -24279, -23731, -23170, -22594, -22005, -21403,
    -20787, -20159, -19519, -18868, -18204, -17530, -16846, -16151, -15446, -14732, -14010, -13279,
    -12539, -11793, -11039, -10278, -9512, -8739, -7962, -7179, -6393, -5602, -4808, -4011,
    -3212, -2410, -1608, -804, 0,
};

static const uint16_t s_soft_clip_q15[257] = {
    0, 128, 256, 384, 512, 640, 768, 896, 1024, 1152, 1279, 1407, 1535, 1663, 1790, 1918,
    2046, 2173, 2301, 2428, 2555, 2683, 2810, 2937, 3064, 3191, 3318, 3445, 3571, 3698, 3824, 3951,
    4077, 4203, 4329, 4455, 4581, 4707, 4832, 4958, 5083, 5208, 5334, 5458, 5583, 5708, 5832, 5957,
    6081, 6205, 6329, 6452, 6576, 6699, 6822, 6945, 7068, 7191, 7313, 7435, 7557, 7679, 7801, 7922,
    8043, 8164, 8285, 8406, 8526, 8646, 8766, 8886, 9006, 9125, 9244, 9363, 9481, 9600, 9718, 9835,
    9953, 10070, 10187, 10304, 10421, 10537, 10653, 10769, 10885, 11000, 11115, 11230, 11344, 11458, 11572, 11686,
    11799, 11912, 12025, 12137, 12249, 12361, 12473, 12584, 12695, 12806, 12916, 13026, 13136, 13245, 13354, 13463,
    13572, 13680, 13788, 13895, 14003, 14109, 14216, 14322, 14428, 14534, 14639, 14744, 14849, 14953, 15057, 15160,
    15264, 15367, 15469, 15571, 15673, 15775, 15876, 15977, 16077, 16178, 16277, 16377, 16476, 16575, 16673, 16771,
    16869, 16966, 17063, 17160, 17256, 17352, 17447, 17543, 17637, 17732, 17826, 17920, 18013, 18106, 18199, 18291,
    18383, 18474, 18565, 18656, 18747, 18837, 18926, 19016, 19104, 19193, 19281, 19369, 19456, 19544, 19630, 19717,
    19802, 19888, 19973, 20058, 20142, 20227, 20310, 20394, 20477, 20559, 20641, 20723, 20805, 20886, 20966, 21047,
    21127, 21206, 21286, 21364, 21443, 21521, 21599, 21676, 21753, 21830, 21906, 21982, 22057, 22132, 22207, 22282,
    22356, 22429, 22503, 22575, 22648, 22720, 22792, 22863, 22935, 23005, 23076, 23146, 23215, 23285, 23353, 23422,
    23490, 23558, 23625, 23693, 23759, 23826, 23892, 23957, 24023, 24088, 24152, 24217, 24281, 24344, 24407, 24470,
    24533, 24595, 24657, 24718, 24779, 24840, 24901, 24961, 25020, 25080, 25139, 25198, 25256, 25314, 25372, 25429,
    25486,
};

static int16_t s_delay[TRN01_DELAY_FRAMES][2];
static uint32_t s_delay_cursor;

static int16_t read_sample(const uint8_t *pcm, size_t index)
{
    int16_t sample;
    memcpy(&sample, &pcm[index * sizeof(sample)], sizeof(sample));
    return sample;
}

static void write_sample(uint8_t *pcm, size_t index, int16_t sample)
{
    memcpy(&pcm[index * sizeof(sample)], &sample, sizeof(sample));
}

static int16_t saturate_i16(int64_t value)
{
    if (value > INT16_MAX) return INT16_MAX;
    if (value < INT16_MIN) return INT16_MIN;
    return (int16_t)value;
}

int16_t trn01_soft_clip_sample(int16_t sample)
{
    const uint32_t magnitude = sample < 0 ? (uint32_t)-(int32_t)sample : (uint32_t)sample;
    const uint32_t index = magnitude >> 7;
    if (index >= 256u) {
        const int16_t output = (int16_t)s_soft_clip_q15[256];
        return sample < 0 ? (int16_t)-output : output;
    }
    const int32_t fraction = (int32_t)(magnitude & 0x7fu);
    const int32_t first = s_soft_clip_q15[index];
    const int32_t difference = (int32_t)s_soft_clip_q15[index + 1u] - first;
    const int32_t bias = difference < 0 ? -64 : 64;
    const int16_t output = (int16_t)(first + (difference * fraction + bias) / 128);
    return sample < 0 ? (int16_t)-output : output;
}

void trn01_soft_clip_stereo(uint8_t *pcm, uint32_t frames)
{
    if (pcm == NULL) return;
    for (uint32_t i = 0; i < frames * 2u; ++i) {
        write_sample(pcm, i, trn01_soft_clip_sample(read_sample(pcm, i)));
    }
}

void trn01_delay_reset(void)
{
    memset(s_delay, 0, sizeof(s_delay));
    s_delay_cursor = 0;
}

void trn01_delay_stereo(uint8_t *pcm, uint32_t frames)
{
    if (pcm == NULL) return;
    for (uint32_t frame = 0; frame < frames; ++frame) {
        const int16_t input_left = read_sample(pcm, frame * 2u);
        const int16_t input_right = read_sample(pcm, frame * 2u + 1u);
        const int16_t delayed_left = s_delay[s_delay_cursor][0];
        const int16_t delayed_right = s_delay[s_delay_cursor][1];
        const int32_t output_left = (3 * (int32_t)input_left + delayed_left) / 4;
        const int32_t output_right = (3 * (int32_t)input_right + delayed_right) / 4;
        s_delay[s_delay_cursor][0] = saturate_i16((int32_t)input_left + (int32_t)delayed_left / 4);
        s_delay[s_delay_cursor][1] = saturate_i16((int32_t)input_right + (int32_t)delayed_right / 4);
        write_sample(pcm, frame * 2u, saturate_i16(output_left));
        write_sample(pcm, frame * 2u + 1u, saturate_i16(output_right));
        s_delay_cursor++;
        if (s_delay_cursor == TRN01_DELAY_FRAMES) s_delay_cursor = 0;
    }
}

static int16_t sine_interpolated(uint32_t phase)
{
    const uint32_t index = phase >> 24;
    const int32_t fraction = (int32_t)((phase >> 16) & 0xffu);
    const int32_t first = s_sine_q15[index];
    const int32_t difference = (int32_t)s_sine_q15[index + 1u] - first;
    const int32_t bias = difference < 0 ? -128 : 128;
    return (int16_t)(first + (difference * fraction + bias) / 256);
}

void trn01_synth_reset(trn01_synth_state_t *state)
{
    if (state != NULL) memset(state, 0, sizeof(*state));
}

void trn01_synth_render(trn01_synth_state_t *state, uint8_t *pcm, uint32_t frames)
{
    static const uint32_t phase_step_left[6] = {
        23409859u, 26276679u, 29494575u, 35075158u, 29494575u, 26276679u
    };
    static const uint32_t phase_step_right[6] = {
        35114788u, 39415018u, 44241862u, 52612737u, 44241862u, 39415018u
    };
    enum { NOTE_FRAMES = TRN01_DSP_SAMPLE_RATE / 2u,
           ATTACK_FRAMES = TRN01_DSP_SAMPLE_RATE / 50u,
           RELEASE_FRAMES = TRN01_DSP_SAMPLE_RATE / 20u,
           PEAK_Q15 = 14746 };
    if (state == NULL || pcm == NULL) return;
    for (uint32_t frame = 0; frame < frames; ++frame) {
        const uint32_t note_position = (uint32_t)(state->frame_index % NOTE_FRAMES);
        const uint32_t note = (uint32_t)((state->frame_index / NOTE_FRAMES) % 6u);
        int32_t envelope = PEAK_Q15;
        if (note_position < ATTACK_FRAMES) {
            envelope = (int32_t)((uint64_t)PEAK_Q15 * note_position / ATTACK_FRAMES);
        } else if (note_position >= NOTE_FRAMES - RELEASE_FRAMES) {
            envelope = (int32_t)((uint64_t)PEAK_Q15 * (NOTE_FRAMES - note_position) / RELEASE_FRAMES);
        }
        const int32_t left = ((int32_t)sine_interpolated(state->phase_left) * envelope) / 32768;
        const int32_t right = ((int32_t)sine_interpolated(state->phase_right) * envelope) / 32768;
        write_sample(pcm, frame * 2u, saturate_i16(left));
        write_sample(pcm, frame * 2u + 1u, saturate_i16(right));
        state->phase_left += phase_step_left[note];
        state->phase_right += phase_step_right[note];
        state->frame_index++;
    }
}
