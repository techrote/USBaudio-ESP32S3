// Native contract tests of each specimen's local transport adapter, not USB execution.
#include "stream_state.hpp"
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>

static unsigned checks = 0;
static void check(bool ok, const char *name) {
    ++checks;
    if (!ok) { std::fprintf(stderr, "FAIL %s\n", name); std::exit(1); }
}

int main() {
    fx_transport::State s;
    std::array<int16_t, 2 * fx_transport::capacity_frames> in{}, out{};
    for (size_t i = 0; i < in.size(); ++i) in[i] = int16_t(int(i % 65536) - 32768);
    s.push(reinterpret_cast<const uint8_t*>(in.data()), 32);
    check(s.count == 0, "unmounted input is discarded");
    s.mount(true); s.interface_change(1, 1); s.interface_change(2, 1);
    check(s.ready(), "duplex is active");
    s.push(reinterpret_cast<const uint8_t*>(in.data()), 8 * 4);
    check(s.count == 8, "whole stereo frames enqueued");
    s.push(reinterpret_cast<const uint8_t*>(in.data()), 7);
    check(s.invalid_bytes == 3 && s.count == 9, "partial trailing frame discarded");
    check(s.pop(out.data(), 8) == 8 && std::memcmp(in.data(), out.data(), 32) == 0,
          "PCM order and full signed range preserved");
    s.clear();
    for (unsigned repeat = 0; repeat < 9; ++repeat) {
        s.push(reinterpret_cast<const uint8_t*>(in.data()), in.size() * sizeof(int16_t));
        s.push(reinterpret_cast<const uint8_t*>(in.data()), 4);
        check(s.count == fx_transport::capacity_frames, "overflow never admits partial frame");
        check(s.pop(out.data(), fx_transport::capacity_frames) == fx_transport::capacity_frames,
              "full wrapped queue drains");
        check(in == out, "wrap preserves both channels");
    }
    check(s.dropped_frames == 9, "overflow is counted");
    check(s.pop(out.data(), 48) == 0, "underflow returns no stale samples");
    s.push(reinterpret_cast<const uint8_t*>(in.data()), 400);
    auto epoch = s.epoch;
    s.interface_change(1, 0);
    check(!s.ready() && s.count == 0 && s.epoch != epoch, "OUT close invalidates session");
    s.interface_change(1, 1);
    s.push(reinterpret_cast<const uint8_t*>(in.data()), 400);
    s.interface_change(2, 0);
    check(!s.ready() && s.count == 0, "IN close invalidates session");
    s.interface_change(2, 1);
    s.push(reinterpret_cast<const uint8_t*>(in.data()), 400);
    s.suspend(true);
    check(!s.ready() && s.count == 0, "suspend clears queued audio");
    s.suspend(false);
    check(s.ready() && s.count == 0, "resume begins empty");
    s.push(reinterpret_cast<const uint8_t*>(in.data()), 400);
    s.command(1, 2);
    check(s.preset == 2 && s.count == 0, "preset mailbox invalidates history epoch");
    epoch = s.epoch; s.command(1, 255);
    check(s.preset == 2 && s.epoch == epoch, "invalid preset rejected");
    s.command(2, 1);
    check(s.bypass, "bypass accepted");
    s.command(2, 0);
    check(!s.bypass, "bypass removed");
    epoch = s.epoch; s.command(3, 0);
    check(s.epoch != epoch, "explicit reset is an owner-thread request");
    s.mount(false);
    check(!s.ready() && !s.input_active && !s.output_active, "disconnect closes both streams");
    for (int sample = -32768; sample <= 32767; ++sample)
        check(fx_transport::scale_pcm(int16_t(sample), 32768) == sample,
              "unity gain is bit-exact for every PCM16 code");
    check(fx_transport::scale_pcm(-32768, 16384) == -16384, "negative half gain");
    check(fx_transport::scale_pcm(32767, 16384) == 16384, "positive rounded half gain");
    fx_transport::GainRamp ramp;
    ramp.target(0);
    int previous = 32768;
    for (unsigned i = 0; i < 480; ++i) {
        const int gain = ramp.next();
        check(gain <= previous && gain >= 0, "monotonic bounded volume ramp");
        previous = gain;
    }
    check(previous == 0, "ramp reaches exact zero");
    ramp.target(32768);
    for (unsigned i = 0; i < 480; ++i) ramp.next();
    check(ramp.next() == 32768, "ramp reaches exact unity");
    std::printf("{\"suite\":\"local-frame-queue-and-lifecycle\",\"checks\":%u,\"failures\":0,\"physical_usb\":\"NOT-RUN\"}\n", checks);
}
