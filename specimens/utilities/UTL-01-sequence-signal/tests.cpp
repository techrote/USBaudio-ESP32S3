#include "sequence.hpp"

#include <array>
#include <cstdint>
#include <cstdio>

static int failures = 0;

#define CHECK(condition) do { \
    if (!(condition)) { \
        std::fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #condition); \
        ++failures; \
    } \
} while (0)

static utl01::Frame swap_channels(utl01::Frame f) {
    return {f.right, f.left};
}

int main() {
    // Model alt 1 -> alt 0 -> alt 1: the app and component each advance once
    // per SET_INTERFACE event, from generation 1 to generation 3. Force an old
    // generation-1 callback lease to arrive after restart. It must leave the
    // fresh reset alone; the first accepted block still begins at index zero.
    bool capture_reset_pending = true;
    uint32_t capture_next_sequence = 123456u;
    CHECK(!utl01::begin_capture_callback(1u, 3u, true,
                                         capture_reset_pending, capture_next_sequence));
    CHECK(capture_reset_pending);
    CHECK(capture_next_sequence == 123456u);
    CHECK(utl01::begin_capture_callback(3u, 3u, true,
                                        capture_reset_pending, capture_next_sequence));
    CHECK(!capture_reset_pending);
    CHECK(capture_next_sequence == 0u);
    utl01::Tracker restarted_capture;
    for (uint32_t i = 0; i < 480u; ++i)
        restarted_capture.accept(utl01::encode(capture_next_sequence++));
    CHECK(restarted_capture.indexed_frames == 480u);
    CHECK(restarted_capture.missing_frames == 0u);
    CHECK(capture_next_sequence == 480u);

    const std::array<uint32_t, 14> vectors = {
        0u, 1u, 2u, 15u, 255u, 4095u, 0x123456u, 0x07FFFFFu,
        0x0800000u, 0x0ABCDEFu, 0x0FFFFFFCu, 0x0FFFFFFDu, 0x0FFFFFFEu, 0x0FFFFFFFu
    };
    for (const uint32_t sequence : vectors) {
        const auto frame = utl01::encode(sequence);
        const auto decoded = utl01::decode(frame);
        CHECK(decoded.valid);
        CHECK(!decoded.exact_silence);
        CHECK(decoded.sequence == sequence);
        CHECK(frame.left >= -8192 && frame.left <= 8191);
        CHECK(frame.right >= -8192 && frame.right <= 8192);
        CHECK(frame.right != 0);
    }

    // Exercise every right-lane codeword and wrap many complete left lanes.
    for (uint32_t code = 0; code <= utl01::kLaneMask; ++code) {
        const uint32_t sequence = ((code << 14) | (code & utl01::kLaneMask));
        const auto decoded = utl01::decode(utl01::encode(sequence));
        CHECK(decoded.valid);
        CHECK(decoded.sequence == sequence);
    }

    for (uint32_t sequence = 0; sequence < 10000; ++sequence) {
        const auto decoded = utl01::decode(utl01::encode(sequence));
        CHECK(decoded.valid && decoded.sequence == sequence);
    }

    const auto silent = utl01::decode({0, 0});
    CHECK(!silent.valid && silent.exact_silence);
    CHECK(!utl01::decode({24542, -1}).valid); // high PCM bits are not masked away
    CHECK(!utl01::decode({0, 0}).valid);
    CHECK(!utl01::decode({0, 8193}).valid);

    utl01::Tracker clean;
    for (uint32_t sequence = 100; sequence < 1100; ++sequence) clean.accept(utl01::encode(sequence));
    CHECK(clean.frames == 1000);
    CHECK(clean.indexed_frames == 1000);
    CHECK(clean.sequence_mismatch_frames == 0);
    CHECK(clean.invalid_codeword_frames == 0);
    CHECK(clean.missing_frames == 0);
    CHECK(clean.duplicated_frames == 0);
    CHECK(clean.reordered_frames == 0);

    utl01::Tracker wrap;
    for (uint32_t sequence : {0x0FFFFFFDu, 0x0FFFFFFEu, 0x0FFFFFFFu, 0u, 1u, 2u})
        wrap.accept(utl01::encode(sequence));
    CHECK(wrap.wraps == 1);
    CHECK(wrap.missing_frames == 0);
    CHECK(wrap.sequence_mismatch_frames == 0);

    utl01::Tracker missing;
    for (uint32_t sequence : {10u, 11u, 13u}) missing.accept(utl01::encode(sequence));
    CHECK(missing.missing_frames == 1);

    utl01::Tracker duplicate;
    for (uint32_t sequence : {10u, 11u, 11u, 12u}) duplicate.accept(utl01::encode(sequence));
    CHECK(duplicate.duplicated_frames == 1);
    CHECK(duplicate.missing_frames == 0);

    utl01::Tracker reordered;
    for (uint32_t sequence : {10u, 12u, 11u, 13u}) reordered.accept(utl01::encode(sequence));
    CHECK(reordered.forward_gap_frames == 1);
    CHECK(reordered.missing_frames == 0);
    CHECK(reordered.late_arrival_frames == 1);
    CHECK(reordered.reordered_frames == 1);

    utl01::Tracker old_reorder;
    old_reorder.accept(utl01::encode(0));
    for (uint32_t sequence = 2; sequence <= 301; ++sequence)
        old_reorder.accept(utl01::encode(sequence));
    old_reorder.accept(utl01::encode(1));
    old_reorder.accept(utl01::encode(257));
    CHECK(old_reorder.missing_frames == 1);
    CHECK(old_reorder.late_arrival_frames == 0);
    CHECK(old_reorder.duplicated_frames == 1);
    CHECK(old_reorder.reordered_frames == 1);

    utl01::Tracker reordered_duplicate;
    for (uint32_t sequence : {10u, 12u, 11u, 11u, 13u})
        reordered_duplicate.accept(utl01::encode(sequence));
    CHECK(reordered_duplicate.missing_frames == 0);
    CHECK(reordered_duplicate.late_arrival_frames == 1);
    CHECK(reordered_duplicate.duplicated_frames == 1);

    utl01::Tracker startup;
    for (uint64_t i = 0; i < utl01::kMaximumStartupSilenceFrames; ++i) startup.accept({0, 0});
    startup.accept(utl01::encode(900));
    startup.accept(utl01::encode(901));
    CHECK(startup.synchronized);
    CHECK(startup.startup_silence_frames == utl01::kMaximumStartupSilenceFrames);
    CHECK(startup.invalid_codeword_frames == 0);
    CHECK(startup.indexed_frames == 2);

    utl01::Tracker excessive_startup;
    for (uint64_t i = 0; i <= utl01::kMaximumStartupSilenceFrames; ++i)
        excessive_startup.accept({0, 0});
    excessive_startup.accept(utl01::encode(10));
    CHECK(excessive_startup.startup_prefill_exceeded_frames == 1);
    CHECK(excessive_startup.invalid_codeword_frames == 1);

    utl01::Tracker corrupt;
    corrupt.accept(utl01::encode(50));
    corrupt.accept({24542, -1});
    corrupt.accept(utl01::encode(52));
    CHECK(corrupt.invalid_codeword_frames == 1);
    CHECK(corrupt.sequence_mismatch_frames > 0);

    utl01::Tracker swapped;
    for (uint32_t sequence = 1000; sequence < 1100; ++sequence)
        swapped.accept(swap_channels(utl01::encode(sequence)));
    CHECK(swapped.invalid_codeword_frames + swapped.sequence_mismatch_frames +
          swapped.missing_frames + swapped.duplicated_frames + swapped.reordered_frames > 0);

    if (failures != 0) {
        std::fprintf(stderr, "%d UTL-01 sequence checks failed\n", failures);
        return 1;
    }
    std::puts("UTL-01 sequence codec/tracker checks PASS");
    return 0;
}
