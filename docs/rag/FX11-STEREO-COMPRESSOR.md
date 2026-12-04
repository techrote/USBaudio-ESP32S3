---
id: FX11-STEREO-COMPRESSOR-001
version: 0.1.0
as_of: 2026-12-04
status: host-and-build-qualified-draft-hold
scope: FX-11 stereo compressor native DSP, compiled ESP32-S3/UAC profile and offline Windows evaluator; physical USB NOT-RUN
source_repository: https://github.com/techrote/USBaudio-ESP32S3
source_commit: 0e15c9a7e518af6aa35af109d7b2c1e63a72504a
source_tree: 2117bd3ef81c404eea3eb3e8360fd343c28b5472
tags: [esp32-s3, usb-audio, compressor, stereo-link, pcm16, native-tests, compiled-descriptor, windows-wasapi-offline-qualifier, physical-not-run]
---

# FX-11 — Stereo-linked compressor evidence

## FX11-001 — Specimen scope and provenance

**HOST-REPRODUCED / BUILD-REPRODUCED / DRAFT-HOLD.** FX-11 is an independently buildable ESP32-S3 stereo PCM16 compressor specimen. Its code and profile are isolated under [the specimen directory](../../specimens/fx/FX-11-stereo-compressor/). The exact tested source identity is commit 0e15c9a7e518af6aa35af109d7b2c1e63a72504a, tree 2117bd3ef81c404eea3eb3e8360fd343c28b5472; the source working tree was clean for native and target execution. The DSP header SHA-256 is d4f1b8b7703c56fbb688de5b8c0ea60493afd44a7da431e4fe42ef76825ac5b0.

The committed [qualification receipt](../../specimens/fx/FX-11-stereo-compressor/evidence/qualification-2026-12-04.json) records exact source, build, native, image and dependency identities; compiled descriptor bytes; endpoint budget; linked lifecycle-hook checks; preset output metrics; and unrun physical boundaries. The application binary, ELF, partition table and SDK build outputs remain local ignored artifacts, identified by hashes rather than committed as large binaries.

## FX11-002 — Processing contract and bounded state

The fixed processing profile is stereo signed PCM16 at 48,000 Hz. The engine state is 80 bytes and it performs no per-frame dynamic allocation. One linked peak is computed as max(abs(left), abs(right)); a one-pole attack or release envelope drives the same gain on both channels. Parameters are bounded: threshold −48 to −3 dBFS, ratio 1:1 to 12:1, knee 0 to 18 dB, attack 0.1 to 100 ms, release 10 to 1000 ms, makeup 0 to 18 dB, mix 0 to 1, and final output 0 to 1. Nonfinite controls fall back to documented defaults; finite values outside the range clamp.

For over = level_dB − threshold_dB and slope = 1 − 1/ratio, hard-knee gain reduction is zero below threshold and −slope × over above it. For soft-knee width W, reduction is zero below −W/2, −slope × (over + W/2)^2 / (2W) inside the knee, then −slope × over above +W/2. Hand-derived landmarks and lower/upper join and slope checks pass. PCM conversion rounds to nearest with ties away from zero and saturates to signed PCM16, so custom settings can clip but never wrap. Exact hard bypass preserves all 65,536 signed PCM16 values and channel order; zero-wet at unity output is also sample exact.

The detector has no lookahead. The first samples of a transient can pass before gain reduction begins, so this is not a brick-wall or true-peak limiter. Attack/release parameter changes affect detector coefficients immediately; curve, makeup, mix and output controls glide over approximately 10 ms. The processing owner must serialize controls, reset and processing.

## FX11-003 — Native numerical, transient-headroom and integration results

The clean Windows 11 host run used Python 3.13.16, Clang 23.1.4 with -O2, and NumPy 2.3.5. The full population native harness passed all seven registered specimens with 187 numerical checks. FX-11 passed 24/24 numerical checks, 18 cross-checks, 66,064 frame-queue checks and 15 firmware-adapter checks. The protocol-only control self-test passed 7 checks; source-identity unit tests passed 6/6.

The float implementation was compared against an independent double-precision renderer that computes level in the power/dB domain with 10*log10 and gain with pow(10, dB/20), while production uses float amplitude-dB and exp2. On a deterministic 48,000-frame full-range stereo input (96,000 output sample values), maximum error was one PCM16 code and no value exceeded two codes. The suite also covers exhaustive identity bypass, exact zero-wet identity, stereo linking, attack/release, silence, reset, segmentation, in-place operation, sanitization, saturation, soft-knee fixtures and a hand-derived one-frame attack.

An independent source review found the initial preset outputs could clip on a full-scale first transient before the no-lookahead detector responded. Preset 0/1 output gains were reduced to 0.70/0.54; preset 2 stays at 0.65. A deterministic 12,000-frame full-scale stereo burst now checks steady presets and control transitions against a 0.97 full-scale ceiling. Observed maximum PCM codes were: preset 0, 30,981 settled and transitioning; preset 1, 31,466 settled and 31,159 transitioning; preset 2, 21,299 settled and 30,959 transitioning. The worst was 0.9603 full scale, leaving 3.97% of PCM full scale. The tests pass for all cases.

The workflow-compatible native/offline audition run rendered all three FX-11 presets and passed the dynamic registry/audio audit for all seven effects. Preset WAV hashes and levels are in the qualification receipt. The optional host benchmark processed 80,000 48-frame stereo blocks: median 800 ns, p95 1,300 ns, p99 1,600 ns, observed maximum 137,200 ns. These are Windows steady_clock observations including timer overhead; they do not estimate ESP32-S3 execution time.

## FX11-004 — Pinned target build, compiled descriptors and resources

The Windows build wrapper checks that IDF_PATH is the pinned ESP-IDF checkout before compiling. A deliberately unpinned path was rejected with exit code 2; the pinned wrapper build passed. The exact-source post-commit build used ESP-IDF 5.5.6 at commit 880a203ae603d08a94d06aa01e0d6761958e5e9e and the Espressif Xtensa GCC 14.2.0 toolchain (esp-14.2.0_20260121). Component versions are espressif/usb_device_uac 1.3.2 and espressif/tinyusb 0.19.0~3.

The built application is 237,264 bytes, SHA-256 64e867147a656fffc2c2685e44214a40affe718b87663fce0ce4c402b6ff4d07. The ELF SHA-256 is 8f9a1b1580a29c10804f18241815e5a35aaac90fbbb7b03297ec62002dede1bd. The dependency-lock SHA-256 is 5fe3eba74c78ddab086487374e9ce7616dac173970e43324b48dc29aacaa4b4f, and sdkconfig SHA-256 is e3f5a1f338705f477fcda709d1975185a560a69a8fc9f2d9b082189337436172.

The independent ELF descriptor audit passes for VID:PID 303A:80FB, product FX-11 Stereo Compressor, a 261-byte UAC2/HID configuration, 48 kHz / 4-byte stereo frames, two streaming interfaces, 196-byte IN/OUT isochronous packets, and 4,312-byte IN / 2,156-byte OUT FIFO allocations. The linked lifecycle audit passes all six TinyUSB-to-public-hook-to-component call-site checks. These descriptors were read from the compiled ELF; they have not been captured from the physical bus.

The linked memory map reports 117,240 bytes flash code, 44,632 bytes flash data, DIRAM use of 69,731/341,760 bytes, and IRAM use of 16,384/16,384 bytes. The full linker-reported IRAM region has no remaining static allocation space in this profile. The runtime heap, DSP callback cost and deadline margin were not measured; the compiled state values are not runtime high-water measurements.

The population delivery packager was **NOT-RUN** locally. It requires same-source GCC-O2, Clang-O3 and ASan/UBSan receipts plus target artifacts for all seven specimens. The pushed PR #65 head `75990add6717d5428b3601be4af56393ea3b2893` then passed all 14 exact-head GitHub checks in [workflow run 47372227354](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47372227354), including the three native configurations, all seven target ELF builds and delivery assembly. GitHub published the non-expired `USB-FX-POPULATION-001-owner-delivery` artifact (ID `15861165255`, 67,725,366 bytes) in that run. This hosted artifact is compiled and offline evidence; it does not qualify physical USB operation.

## FX11-005 — Physical and performance limits

Physical board access and all USB tests were **NOT-RUN** for this specimen. There is no evidence yet for Windows endpoint enumeration, playback/capture, duplex continuity, on-wire descriptor delivery, lifecycle recovery, latency, clock drift, listening, suspend/resume or reconnect behavior. Target callback execution time, CPU use, deadline margin, heap high-water, stack margin and sustainable DSP capacity also remain **NOT-RUN**.

The audio sample loop evaluates one log10 and one exp2 per 48 kHz stereo frame. Their S3 cost is unmeasured and may dominate the small DSP state update. Do not extrapolate the native host benchmark to target real-time capacity. Keep Draft/HOLD pending hosted CI review and any separately authorized physical evaluation.

## FX11-006 — Offline Windows host evaluator

**BUILD-REPRODUCED / HOST-SELF-CHECK-PASS / PHYSICAL-NOT-RUN.** The specimen-local [Windows WASAPI qualifier](../../specimens/fx/FX-11-stereo-compressor/host/windows_qualifier/README.md) builds offline on .NET SDK 10.0.402 with pinned NAudio 3.3.0 and HidSharp 2.6.4 packages. Its in-memory `self-check` exercises deterministic positive and negative cases for PCM generation, exact endpoint IDs and flows, format rejection, container association, shared-mode INCONCLUSIVE behavior, strict preset and bypass comparison, truncation, silence, channel swaps, dropped/duplicated frames, sample corruption, fresh/stale/unavailable FX-11 status, and output preflight failures including a simulated directory-enumeration denial that preserves prior files and hashes. Build and self-check outputs are archived in [the offline receipt](../../specimens/fx/FX-11-stereo-compressor/evidence/windows-host-qualifier-offline-2026-12-04.json).

The evaluator accepts explicit render and capture MMDevice IDs, retains submitted and captured raw PCM plus capture-block metadata, and compares full-duplex output against the independent FX-11 double-precision reference. Exact bypass allows zero changed codes; compressor presets allow at most two. It does not rely on friendly-name text for product identity. A positive hardware identity association requires the requested render, capture and exact VID/PID `303A:80FB` HID interface to share a Windows PnP ContainerId. When that cannot be established, raw audio may still be retained while the result remains `INCONCLUSIVE`. Shared mode is diagnostic and never a strict identity PASS.

Run receipts expose stable SHA-256 tokens for MMDevice IDs, PnP ContainerIds and HID paths rather than the raw identifiers, and identify the evaluator assembly by SHA-256. The tool does not read or accept a firmware image hash, so image provision, device readback and capture-to-image association are respectively `NOT-PROVIDED`, `NOT-VERIFIED` and `NOT-VERIFIED`.

Exclusive capture bounds a reusable scratch buffer to the negotiated WASAPI `BufferSize × BlockAlign`. It copies or clears a fitting packet while the lease is held, releases the lease, then invokes the sink and records metadata. Oversized, truncated and invalid packets are recorded as bound errors and fail the run. Output-directory resolution, creation and enumeration failures are wrapped as `NOT-RUN` and reported to stdout without writing into the rejected location. Offline checks verify nonempty-directory and file-as-directory targets preserve existing hashes and that an empty directory remains usable.

This offline campaign did not enumerate Windows endpoints, open HID, stream audio, install drivers, change global audio state, or flash firmware. Physical USB streaming, hardware association, endpoint continuity, device callback timing and target CPU/deadline claims remain **NOT-RUN**. The capture service-time counter is a host-side timing estimate, not a USB or target deadline measurement.
