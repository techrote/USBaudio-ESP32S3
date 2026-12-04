# FX-12 — stereo-linked noise gate (Draft/HOLD)

**Scope:** issue #24; independent DAW-FX specimen `FX-12-stereo-noise-gate`.
This record describes the local source and executed host evidence only. It does
not qualify a Windows endpoint, physical USB stream, target timing or audio
quality on the ESP32-S3.

## Implementation witness

`specimens/fx/FX-12-stereo-noise-gate/dsp.hpp` implements a downward gate with
one peak detector shared across stereo channels. Opening uses the configured
threshold; closing uses threshold minus hysteresis. A fixed one-pole detector
uses 0.5 ms attack and 20 ms release. Configurable hold delays closing, then a
cached one-pole gain coefficient applies bounded attack/release ramps toward
unity or the attenuated floor. Parameters clamp to finite documented ranges.
The threshold comparator allows less than 0.0009 dB relative slack because a
single-precision one-pole recurrence may settle a few ULP below a constant
signal exactly at threshold.
`process()` allocates no memory, uses no transcendental functions per sample,
supports arbitrary segmentation and exact in-place operation, and has an
explicit bit-copy bypass for every PCM16 code.

The firmware profile is UAC2 48 kHz stereo PCM16 full-duplex with a vendor HID
control/status endpoint. HID selects one of three presets, toggles bypass or
resets DSP state. The ordinary USB audio path does not require the HID utility.
`303A:80FC` is a repository-local provisional identity, not an externally
allocated production identity.

## Host-executed numerical evidence

Local Windows execution used Clang 23.1.4, C++17, `-O2` and `-O3`, warning-as-error
and floating-point contraction disabled. Both suites report **25 numerical
checks and 15 callback checks passed, 0 failed**. They cover exhaustive PCM16
bypass, both channel orders, low-level floor attenuation, exact-threshold
equality at 0 dBFS and half amplitude, the analytically predicted detector
threshold-crossing
frame, a stereo-linked channel-gain comparison, hysteresis, hold, analytic
one-pole attack/release comparisons, reset, deterministic segmentation,
in-place processing, non-finite/range control validation and full-scale
attenuation bounds.

The independently calculated opening frame for a 2000-code left-channel peak
and -30 dBFS threshold is frame 17. The local attack oracle's absolute gain
error was 8.16026e-6; the release oracle's was 9.81062e-5. The linked-channel
gain difference was zero codes at reported precision. These results describe
this host binary and test vector; they are not target-cycle or audible-quality
measurements. The native runner also generates a deterministic four-second
source and three preset WAVs, reporting low-level opening-noise RMS separately;
these are host renders rather than physical captures. In the recorded local
render, the source opening-noise RMS was 127.777 PCM codes; `studio-expander`
and `percussive-gate` rendered it to zero, while `gentle-room` retained 126.777
codes. The test is a deterministic preset illustration, not a claim that one
setting is preferable for all material.

## Build and physical boundary

The project pins ESP-IDF 5.5.6 commit
`880a203ae603d08a94d06aa01e0d6761958e5e9e`, Espressif UAC 1.3.2 and TinyUSB
`0.19.0~3`, with the resolved hashes in `firmware/dependencies.lock`. The
matching ESP-IDF source tree exists locally, but its Xtensa toolchain and other
IDF tools are absent, so local target build is **NOT-RUN**. A dedicated hosted
workflow runs three native configurations and the pinned target build, then
audits the linked descriptors, FL/FR channel maps, master mute/volume controls,
and lifecycle hook call sites. A hosted build is
still not physical USB evidence. A local Windows ASan/UBSan binary could not
start because the sanitizer runtime DLL was unavailable (`0xC0000135`); this is
**NOT-RUN**, with Linux hosted sanitizers pending.

Physical enumeration, actual Windows playback/capture, duplex integrity,
device-side deadlines, latency, CPU/heap/stack, disconnect/reconnect and
suspend/resume remain **NOT-RUN**. Exact firmware image identity and physical
board identity must accompany any later result. Keep the candidate Draft/HOLD
until those applicable gates and owner review are complete.
