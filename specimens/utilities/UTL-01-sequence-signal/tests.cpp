#include "sequence.hpp"
#include "hid_status.hpp"
#include "firmware/main/utl01_mic_pending.h"
#include "firmware/main/utl01_spk_queue.h"

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <vector>

#ifdef UTL01_TEST_TINYUSB_FIFO
extern "C" {
#include "osal/osal.h"
#include "tusb_fifo.h"
}
#endif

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

static void test_mic_pending_handoff() {
    utl01_mic_pending_t pending{};
    constexpr size_t frame_bytes = 4; // stereo PCM16

    CHECK(utl01_mic_pending_can_produce(&pending, true));
    CHECK(utl01_mic_pending_publish(&pending, 1920, 4096, frame_bytes));
    CHECK(!utl01_mic_pending_can_produce(&pending, true));
    CHECK(utl01_mic_pending_remaining(&pending) == 1920);

    // Simulate FIFO backpressure longer than one producer period: no commit is
    // attempted while there is insufficient free space, and the same block is
    // still pending instead of being replaced by a second callback result.
    constexpr size_t fifo_free_under_pressure = 1919;
    if (fifo_free_under_pressure >= utl01_mic_pending_remaining(&pending)) {
        (void)utl01_mic_pending_commit(&pending, 1920, frame_bytes);
    }
    CHECK(utl01_mic_pending_remaining(&pending) == 1920);
    CHECK(!utl01_mic_pending_can_produce(&pending, true));

    // An aligned short write retains only its suffix; the accepted prefix is
    // never resent. The next complete block can be produced only after commit.
    CHECK(utl01_mic_pending_commit(&pending, 1000, frame_bytes) == UTL01_MIC_WRITE_PENDING);
    CHECK(utl01_mic_pending_remaining(&pending) == 920);
    CHECK(utl01_mic_pending_commit(&pending, 920, frame_bytes) == UTL01_MIC_WRITE_COMPLETE);
    CHECK(utl01_mic_pending_remaining(&pending) == 0);
    CHECK(utl01_mic_pending_can_produce(&pending, true));

    CHECK(utl01_mic_pending_publish(&pending, 1920, 4096, frame_bytes));
    // A stop/restart cancels the prior generation's pending bytes.
    utl01_mic_pending_clear(&pending);
    CHECK(utl01_mic_pending_can_produce(&pending, true));
    CHECK(utl01_mic_pending_remaining(&pending) == 0);

    CHECK(!utl01_mic_pending_publish(&pending, 1919, 4096, frame_bytes));
    CHECK(pending.faulted);
    CHECK(!utl01_mic_pending_can_produce(&pending, true));
    CHECK(utl01_mic_pending_commit(&pending, 4, frame_bytes) == UTL01_MIC_WRITE_FAULT);
    utl01_mic_pending_clear(&pending);
    CHECK(utl01_mic_pending_can_produce(&pending, true));

    CHECK(!utl01_mic_pending_publish(&pending, 1924, 1920, frame_bytes));
    CHECK(pending.faulted); // callback may not publish past the length it was given
    utl01_mic_pending_clear(&pending);
}

static void test_speaker_packet_queue() {
    constexpr size_t frame_bytes = 4; // stereo PCM16
    std::array<uint8_t, UTL01_SPK_QUEUE_SLOTS * UTL01_SPK_QUEUE_PACKET_BYTES> storage{};
    utl01_spk_queue_t queue{};
    CHECK(sizeof(queue) == 88u);
    CHECK(storage.size() == 2156u);
    uint8_t slot_index = 0;
    size_t packet_bytes = 0;
    uint32_t generation = 0;

    CHECK(utl01_spk_new_play_interval_us(10) == 10000);
    CHECK(utl01_spk_new_play_interval_us(100) == 100000);

    CHECK(utl01_spk_queue_count(&queue) == 0u);
    CHECK(utl01_spk_queue_free(&queue) == UTL01_SPK_QUEUE_SLOTS);
    CHECK(!utl01_spk_queue_peek(&queue, &slot_index, &packet_bytes, &generation));

    // The first-start prefill is 5 ms / 960 B. Split it into five bounded,
    // frame-aligned chunks: four 196-byte slots and one 176-byte remainder.
    const size_t prefill_lengths[] = {196, 196, 196, 196, 176};
    for (unsigned packet = 0; packet < 5; ++packet) {
        CHECK(utl01_spk_queue_reserve(&queue, &slot_index));
        auto *payload = storage.data() + slot_index * UTL01_SPK_QUEUE_PACKET_BYTES;
        std::fill(payload, payload + prefill_lengths[packet], static_cast<uint8_t>(packet + 1));
        CHECK(utl01_spk_queue_commit(&queue, slot_index, prefill_lengths[packet], frame_bytes, 7));
    }
    CHECK(utl01_spk_queue_count(&queue) == 5u);
    CHECK(utl01_spk_queue_free(&queue) == 6u);

    // A consumer holds the head slot until its callback completes. The payload
    // remains intact, and release in order is required before the ring can wrap.
    CHECK(utl01_spk_queue_peek(&queue, &slot_index, &packet_bytes, &generation));
    CHECK(slot_index == 0u && packet_bytes == 196u && generation == 7u);
    const uint8_t held_byte = storage[0];
    CHECK(!utl01_spk_queue_release(&queue, 1u, false));
    CHECK(utl01_spk_queue_reserve(&queue, &slot_index));
    CHECK(slot_index == 5u);
    CHECK(storage[0] == held_byte);

    // A full ring reports pressure without overwriting the consumer-owned slot.
    for (unsigned packet = 5; packet < UTL01_SPK_QUEUE_SLOTS; ++packet) {
        CHECK(utl01_spk_queue_reserve(&queue, &slot_index));
        auto *payload = storage.data() + slot_index * UTL01_SPK_QUEUE_PACKET_BYTES;
        std::fill(payload, payload + 196, static_cast<uint8_t>(packet + 1));
        CHECK(utl01_spk_queue_commit(&queue, slot_index, 196, frame_bytes, 7));
    }
    CHECK(utl01_spk_queue_count(&queue) == UTL01_SPK_QUEUE_SLOTS);
    CHECK(!utl01_spk_queue_reserve(&queue, &slot_index));
    CHECK(storage[0] == held_byte);

    // Release then enqueue across the wrap boundary. FIFO order and variable
    // frame-aligned packet lengths survive the wrap unchanged.
    CHECK(utl01_spk_queue_release(&queue, 0u, false));
    CHECK(utl01_spk_queue_reserve(&queue, &slot_index));
    CHECK(slot_index == 0u);
    auto *wrapped_payload = storage.data() + slot_index * UTL01_SPK_QUEUE_PACKET_BYTES;
    std::fill(wrapped_payload, wrapped_payload + 188, 0xA5);
    CHECK(utl01_spk_queue_commit(&queue, slot_index, 188, frame_bytes, 8));

    // Drop entries from the previous lifecycle generation without invoking the
    // callback; a new generation can then consume the wrapped slot.
    uint8_t expected_old_payload = 2u;
    while (utl01_spk_queue_peek(&queue, &slot_index, &packet_bytes, &generation)) {
        if (generation != 8u) {
            CHECK(storage[slot_index * UTL01_SPK_QUEUE_PACKET_BYTES] == expected_old_payload++);
            CHECK(utl01_spk_queue_release(&queue, slot_index, true));
            continue;
        }
        CHECK(packet_bytes == 188u);
        CHECK(generation == 8u);
        CHECK(wrapped_payload[0] == 0xA5);
        CHECK(utl01_spk_queue_release(&queue, slot_index, false));
    }
    CHECK(utl01_spk_queue_count(&queue) == 0u);

    // Misaligned or oversized payloads are rejected and remain visible in stats.
    CHECK(utl01_spk_queue_reserve(&queue, &slot_index));
    CHECK(!utl01_spk_queue_commit(&queue, slot_index, 191, frame_bytes, 9));
    CHECK(utl01_spk_queue_count(&queue) == 0u);
    CHECK(utl01_spk_queue_reserve(&queue, &slot_index));
    CHECK(!utl01_spk_queue_commit(&queue, slot_index, 200, frame_bytes, 9));

    utl01_spk_queue_stats_t stats{};
    utl01_spk_queue_get_stats(&queue, &stats);
    CHECK(stats.queued_packets == 0u);
    CHECK(stats.high_water_packets == UTL01_SPK_QUEUE_SLOTS);
    CHECK(stats.full_events == 1u);
    CHECK(stats.stale_packets == UTL01_SPK_QUEUE_SLOTS - 1u);
    CHECK(stats.invalid_packets == 2u);
}

#ifdef UTL01_TEST_TINYUSB_FIFO
static void test_mic_pending_with_pinned_tinyusb_fifo() {
    // This is TinyUSB's UAC FIFO shape: byte items and overwritable=true.
    // The production overlay's remaining-space guard must therefore prevent
    // tu_fifo_write_n() from overwriting unread bytes when the FIFO is short.
    constexpr uint16_t fifo_depth = 4312;
    constexpr uint16_t block_bytes = 1920;
    constexpr size_t frame_bytes = 4;
    std::array<uint8_t, fifo_depth> storage{};
    tu_fifo_t fifo{};
    CHECK(tu_fifo_config(&fifo, storage.data(), fifo_depth, 1, true));

    std::vector<uint8_t> prefix(fifo_depth - (block_bytes - 1));
    for (size_t i = 0; i < prefix.size(); ++i)
        prefix[i] = static_cast<uint8_t>((i * 29u + 0x53u) & 0xffu);
    CHECK(tu_fifo_write_n(&fifo, prefix.data(), static_cast<uint16_t>(prefix.size())) == prefix.size());
    CHECK(tu_fifo_remaining(&fifo) == block_bytes - 1);

    std::array<uint8_t, block_bytes> first{};
    std::array<uint8_t, block_bytes> second{};
    for (size_t i = 0; i < block_bytes; ++i) {
        first[i] = static_cast<uint8_t>((i * 17u + 0x11u) & 0xffu);
        second[i] = static_cast<uint8_t>((i * 31u + 0xa7u) & 0xffu);
    }

    utl01_mic_pending_t pending{};
    CHECK(utl01_mic_pending_publish(&pending, first.size(), block_bytes, frame_bytes));
    CHECK(!utl01_mic_pending_can_produce(&pending, true));

    // Three producer periods with 1,919 free bytes must neither write into the
    // overwritable FIFO nor admit another input callback block.
    for (unsigned period = 0; period < 3; ++period) {
        const size_t remaining = utl01_mic_pending_remaining(&pending);
        if (tu_fifo_remaining(&fifo) >= remaining) {
            const uint16_t accepted = tu_fifo_write_n(
                &fifo, first.data() + pending.offset_bytes, static_cast<uint16_t>(remaining));
            (void)utl01_mic_pending_commit(&pending, accepted, frame_bytes);
        }
        CHECK(utl01_mic_pending_remaining(&pending) == block_bytes);
        CHECK(tu_fifo_remaining(&fifo) == block_bytes - 1);
        CHECK(!utl01_mic_pending_can_produce(&pending, true));
    }

    // Drain and verify the old FIFO prefix survived backpressure unchanged.
    std::vector<uint8_t> drained_prefix(prefix.size());
    CHECK(tu_fifo_read_n(&fifo, drained_prefix.data(), static_cast<uint16_t>(drained_prefix.size())) == prefix.size());
    CHECK(drained_prefix == prefix);

    // Once space recovers, commit A then B through the real pinned FIFO API.
    // The helper releases the producer lease only after the entire block was
    // accepted, so the byte stream must be A followed by B exactly once.
    size_t remaining = utl01_mic_pending_remaining(&pending);
    CHECK(tu_fifo_remaining(&fifo) >= remaining);
    uint16_t accepted = tu_fifo_write_n(
        &fifo, first.data() + pending.offset_bytes, static_cast<uint16_t>(remaining));
    CHECK(accepted == remaining);
    CHECK(utl01_mic_pending_commit(&pending, accepted, frame_bytes) == UTL01_MIC_WRITE_COMPLETE);
    CHECK(utl01_mic_pending_can_produce(&pending, true));

    CHECK(utl01_mic_pending_publish(&pending, second.size(), block_bytes, frame_bytes));
    remaining = utl01_mic_pending_remaining(&pending);
    CHECK(tu_fifo_remaining(&fifo) >= remaining);
    accepted = tu_fifo_write_n(&fifo, second.data(), static_cast<uint16_t>(remaining));
    CHECK(accepted == remaining);
    CHECK(utl01_mic_pending_commit(&pending, accepted, frame_bytes) == UTL01_MIC_WRITE_COMPLETE);

    std::vector<uint8_t> observed(first.size() + second.size());
    CHECK(tu_fifo_read_n(&fifo, observed.data(), static_cast<uint16_t>(observed.size())) == observed.size());
    CHECK(std::equal(first.begin(), first.end(), observed.begin()));
    CHECK(std::equal(second.begin(), second.end(), observed.begin() + first.size()));

    // A stream stop cancels an unpublished old-generation block. After clear,
    // only the new-generation payload can enter the FIFO.
    CHECK(utl01_mic_pending_publish(&pending, first.size(), block_bytes, frame_bytes));
    utl01_mic_pending_clear(&pending);
    CHECK(utl01_mic_pending_can_produce(&pending, true));
    CHECK(tu_fifo_clear(&fifo));
    CHECK(utl01_mic_pending_publish(&pending, second.size(), block_bytes, frame_bytes));
    accepted = tu_fifo_write_n(&fifo, second.data(), static_cast<uint16_t>(second.size()));
    CHECK(accepted == second.size());
    CHECK(utl01_mic_pending_commit(&pending, accepted, frame_bytes) == UTL01_MIC_WRITE_COMPLETE);
    std::vector<uint8_t> restarted(second.size());
    CHECK(tu_fifo_read_n(&fifo, restarted.data(), static_cast<uint16_t>(restarted.size())) == restarted.size());
    CHECK(std::equal(second.begin(), second.end(), restarted.begin()));
}

static void test_speaker_queue_overwritable_tinyusb_fifo() {
    constexpr uint16_t fifo_depth = 392; // two maximum 49-frame stereo PCM16 packets
    constexpr size_t frame_bytes = 4;
    std::array<uint8_t, fifo_depth> storage{};
    tu_fifo_t fifo{};
    CHECK(tu_fifo_config(&fifo, storage.data(), fifo_depth, 1, true));

    utl01_spk_queue_t queue{};
    uint8_t slot_index = 0;
    for (unsigned packet = 0; packet < UTL01_SPK_QUEUE_SLOTS; ++packet) {
        CHECK(utl01_spk_queue_reserve(&queue, &slot_index));
        CHECK(utl01_spk_queue_commit(&queue, slot_index, 196, frame_bytes, 4));
    }
    CHECK(utl01_spk_queue_count(&queue) == UTL01_SPK_QUEUE_SLOTS);

    std::array<uint8_t, fifo_depth> initial{};
    std::array<uint8_t, 196> overflow_packet{};
    std::array<uint8_t, 196> consumed{};
    for (size_t i = 0; i < initial.size(); ++i) initial[i] = static_cast<uint8_t>(i);
    for (size_t i = 0; i < overflow_packet.size(); ++i)
        overflow_packet[i] = static_cast<uint8_t>(0x80u + i % 0x7fu);

    // When the app ring is full, leave the TinyUSB OUT FIFO unread. Its pinned
    // overwritable mode replaces the oldest packet as later USB data arrives.
    CHECK(tu_fifo_write_n(&fifo, initial.data(), static_cast<uint16_t>(initial.size())) == initial.size());
    CHECK(!utl01_spk_queue_reserve(&queue, &slot_index));
    CHECK(tu_fifo_write_n(&fifo, overflow_packet.data(), static_cast<uint16_t>(overflow_packet.size())) == overflow_packet.size());

    // Free one app slot, then verify recovery receives the retained FIFO suffix
    // followed by the newest packet. The overwritten prefix is intentionally
    // reported as a full event, not misrepresented as recovered audio.
    CHECK(utl01_spk_queue_release(&queue, 0u, false));
    CHECK(utl01_spk_queue_reserve(&queue, &slot_index));
    CHECK(slot_index == 0u);
    CHECK(tu_fifo_read_n(&fifo, consumed.data(), static_cast<uint16_t>(consumed.size())) == consumed.size());
    CHECK(std::equal(consumed.begin(), consumed.end(), initial.begin() + 196));
    CHECK(utl01_spk_queue_commit(&queue, slot_index, 196, frame_bytes, 4));

    CHECK(!utl01_spk_queue_reserve(&queue, &slot_index));
    CHECK(utl01_spk_queue_release(&queue, 1u, false));
    CHECK(utl01_spk_queue_reserve(&queue, &slot_index));
    CHECK(slot_index == 1u);
    CHECK(tu_fifo_read_n(&fifo, consumed.data(), static_cast<uint16_t>(consumed.size())) == consumed.size());
    CHECK(consumed == overflow_packet);
    CHECK(utl01_spk_queue_commit(&queue, slot_index, 196, frame_bytes, 4));

    utl01_spk_queue_stats_t stats{};
    utl01_spk_queue_get_stats(&queue, &stats);
    CHECK(stats.full_events == 2u);
    CHECK(stats.high_water_packets == UTL01_SPK_QUEUE_SLOTS);
}
#endif

int main() {
    test_mic_pending_handoff();
    test_speaker_packet_queue();
#ifdef UTL01_TEST_TINYUSB_FIFO
    test_mic_pending_with_pinned_tinyusb_fifo();
    test_speaker_queue_overwritable_tinyusb_fifo();
#endif
    utl01::HidPlaybackStatus hid_status{};
    hid_status.active = true;
    hid_status.tracker_synchronized = true;
    hid_status.snapshot_matches_current_generation = true;
    hid_status.callback_seen = true;
    hid_status.report_sequence = 0x1234u;
    hid_status.current_generation = 0x01020304u;
    hid_status.snapshot_generation = 0x11121314u;
    hid_status.uptime_ms = 0x21222324u;
    hid_status.last_callback_uptime_ms = 0x31323334u;
    hid_status.indexed_frames = 0x41424344u;
    hid_status.wraps = 0x51525354u;
    hid_status.first_sequence = 0x61626364u;
    hid_status.last_sequence = 0x71727374u;
    hid_status.startup_prefill_exceeded_frames = UINT64_MAX;
    hid_status.invalid_codeword_frames = 0x81828384u;
    hid_status.sequence_mismatch_frames = 0x91929394u;
    hid_status.missing_frames = 0xA1A2A3A4u;
    hid_status.duplicated_frames = 0xB1B2B3B4u;
    hid_status.reordered_frames = 0xC1C2C3C4u;
    hid_status.callback_budget_overruns = 0xD1D2u;
    hid_status.invalid_bytes = UINT64_MAX;
    std::array<uint8_t, utl01::kHidStatusPayloadBytes> hid_bytes{};
    utl01::encode_hid_playback_status(hid_status, hid_bytes.data());
    CHECK(hid_bytes[0] == utl01::kHidStatusVersion);
    CHECK(hid_bytes[1] == 0x1Fu); // active, synchronized, current, callback seen, saturated
    CHECK(hid_bytes[2] == 0x34u && hid_bytes[3] == 0x12u);
    CHECK(hid_bytes[4] == 0x04u && hid_bytes[7] == 0x01u);
    CHECK(hid_bytes[8] == 0x14u && hid_bytes[11] == 0x11u);
    CHECK(hid_bytes[12] == 0x24u && hid_bytes[15] == 0x21u);
    CHECK(hid_bytes[16] == 0x34u && hid_bytes[19] == 0x31u);
    CHECK(hid_bytes[20] == 0x44u && hid_bytes[23] == 0x41u);
    CHECK(hid_bytes[24] == 0x54u && hid_bytes[27] == 0x51u);
    CHECK(hid_bytes[28] == 0x64u && hid_bytes[31] == 0x61u);
    CHECK(hid_bytes[32] == 0x74u && hid_bytes[35] == 0x71u);
    CHECK(hid_bytes[36] == 0xFFu && hid_bytes[39] == 0xFFu);
    CHECK(hid_bytes[40] == 0x84u && hid_bytes[43] == 0x81u);
    CHECK(hid_bytes[60] == 0xD2u && hid_bytes[61] == 0xD1u);
    CHECK(hid_bytes[62] == 0xFFu);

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
