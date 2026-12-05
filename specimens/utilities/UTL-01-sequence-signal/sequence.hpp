#pragma once

#include <array>
#include <cstdint>

namespace utl01 {

// Every 28-bit value is encoded into two canonical PCM16 samples. The right
// lane deliberately skips zero, making exact (0, 0) distinguishable as USB
// startup silence without sacrificing any sequence values or adding DC bias.
constexpr uint32_t kSequenceMask = 0x0FFFFFFFu;
constexpr uint32_t kSequenceModulus = 0x10000000u;
constexpr uint32_t kHalfSequenceRange = 0x08000000u;
constexpr uint16_t kLaneMask = 0x3FFFu;
constexpr int16_t kLaneCenter = 8192;
constexpr uint32_t kSampleRate = 48000u;
constexpr uint64_t kMaximumStartupSilenceFrames = kSampleRate;
constexpr uint32_t kReorderWindowFrames = 256u;

struct Frame {
    int16_t left;
    int16_t right;
};

// Only a callback lease from the currently active USB stream may consume a
// pending reset. The UAC worker passes the generation it captured before the
// callback; stop/restart can otherwise let a stale invocation consume the new
// stream's reset before the component rejects that invocation's output.
inline bool begin_capture_callback(uint32_t lease_generation,
                                  uint32_t current_generation,
                                  bool active,
                                  bool &reset_pending,
                                  uint32_t &next_sequence) noexcept {
    if (!active || lease_generation != current_generation) return false;
    if (reset_pending) {
        next_sequence = 0;
        reset_pending = false;
    }
    return true;
}

struct Decoded {
    uint32_t sequence;
    bool valid;
    bool exact_silence;
};

inline Frame encode(uint32_t sequence) noexcept {
    sequence &= kSequenceMask;
    const uint16_t left_code = uint16_t(sequence & kLaneMask);
    const uint16_t right_code = uint16_t((sequence >> 14) & kLaneMask);
    const int32_t left = int32_t(left_code) - kLaneCenter;
    int32_t right = int32_t(right_code) - kLaneCenter;
    if (right >= 0) ++right; // map to [-8192,-1] U [1,8192]
    return {int16_t(left), int16_t(right)};
}

inline Decoded decode(Frame frame) noexcept {
    const bool exact_silence = frame.left == 0 && frame.right == 0;
    if (frame.left < -kLaneCenter || frame.left > kLaneCenter - 1 ||
        frame.right < -kLaneCenter || frame.right > kLaneCenter || frame.right == 0) {
        return {0, false, exact_silence};
    }
    const uint16_t left_code = uint16_t(int32_t(frame.left) + kLaneCenter);
    const uint16_t right_code = uint16_t(frame.right < 0
                                             ? int32_t(frame.right) + kLaneCenter
                                             : int32_t(frame.right) + kLaneCenter - 1);
    return {uint32_t(left_code) | (uint32_t(right_code) << 14), true, false};
}

struct Tracker {
    uint64_t frames = 0;
    uint64_t indexed_frames = 0;
    uint64_t startup_silence_frames = 0;
    uint64_t startup_prefill_exceeded_frames = 0;
    uint64_t invalid_codeword_frames = 0;
    uint64_t sequence_mismatch_frames = 0;
    uint64_t forward_gap_frames = 0;
    uint64_t late_arrival_frames = 0;
    uint64_t missing_frames = 0;
    uint64_t duplicated_frames = 0;
    uint64_t reordered_frames = 0;
    uint64_t wraps = 0;
    uint32_t first_sequence = 0;
    uint32_t last_sequence = 0;
    uint32_t expected_sequence = 0;
    std::array<uint32_t, kReorderWindowFrames> pending_gap_sequences{};
    std::array<uint32_t, kReorderWindowFrames> seen_sequences{};
    bool synchronized = false;

    void reset() noexcept { *this = Tracker{}; }

    void accept(Frame frame) noexcept {
        ++frames;
        const Decoded decoded = decode(frame);
        if (!decoded.valid) {
            if (!synchronized && decoded.exact_silence &&
                startup_silence_frames < kMaximumStartupSilenceFrames) {
                ++startup_silence_frames;
                return;
            }
            if (!synchronized && decoded.exact_silence) ++startup_prefill_exceeded_frames;
            ++invalid_codeword_frames;
            if (synchronized) {
                ++sequence_mismatch_frames;
                expected_sequence = (expected_sequence + 1u) & kSequenceMask;
            }
            return;
        }

        ++indexed_frames;
        if (!synchronized) {
            synchronized = true;
            first_sequence = decoded.sequence;
            last_sequence = decoded.sequence;
            expected_sequence = (decoded.sequence + 1u) & kSequenceMask;
            seen_sequences[decoded.sequence % kReorderWindowFrames] = decoded.sequence + 1u;
            return;
        }

        const uint32_t forward = (decoded.sequence - expected_sequence) & kSequenceMask;
        if (forward == 0) {
            if (decoded.sequence < last_sequence) ++wraps;
            last_sequence = decoded.sequence;
            expected_sequence = (decoded.sequence + 1u) & kSequenceMask;
            seen_sequences[decoded.sequence % kReorderWindowFrames] = decoded.sequence + 1u;
            return;
        }

        ++sequence_mismatch_frames;
        if (forward < kHalfSequenceRange) {
            forward_gap_frames += forward;
            missing_frames += forward;
            const uint32_t first_pending = forward > kReorderWindowFrames
                                               ? forward - kReorderWindowFrames
                                               : 0u;
            for (uint32_t offset = first_pending; offset < forward; ++offset) {
                const uint32_t missing_sequence =
                    (expected_sequence + offset) & kSequenceMask;
                pending_gap_sequences[missing_sequence % kReorderWindowFrames] =
                    missing_sequence + 1u;
            }
            if (decoded.sequence < last_sequence) ++wraps;
            last_sequence = decoded.sequence;
            expected_sequence = (decoded.sequence + 1u) & kSequenceMask;
            seen_sequences[decoded.sequence % kReorderWindowFrames] = decoded.sequence + 1u;
            return;
        }

        const uint32_t backward = (expected_sequence - decoded.sequence) & kSequenceMask;
        if (backward < kReorderWindowFrames) {
            const uint32_t seen = seen_sequences[decoded.sequence % kReorderWindowFrames];
            if (seen == decoded.sequence + 1u) {
                ++duplicated_frames;
            } else {
                ++reordered_frames;
                const uint32_t slot = decoded.sequence % kReorderWindowFrames;
                if (pending_gap_sequences[slot] == decoded.sequence + 1u) {
                    pending_gap_sequences[slot] = 0;
                    if (missing_frames) --missing_frames;
                    ++late_arrival_frames;
                }
                seen_sequences[slot] = decoded.sequence + 1u;
            }
        } else {
            ++reordered_frames;
        }
    }
};

} // namespace utl01
