---
id: USB-AUDIO-DSP-RESEARCH
version: 0.1.0
as_of: 2026-11-28
status: research-seed-not-qualified
tags: [esp32-s3, usb-otg, tinyusb, uac2, audio-interface, dsp, fx, synthesis, midi, clocking, bridge, windows, daw]
---

# ESP32-S3 USB audio interface, DSP/FX, instrument and bridge research

This is the initial RAG research dossier, not working firmware or hardware qualification. It uses the [empirical ESP32 baseline](ESP32-EMPIRICAL-BASELINE.md) for prior evidence and explicitly separates **DOCUMENTED** upstream capabilities, **DERIVED** budgets, **PROPOSED** architectures/experiments, and **NOT-RUN** target observations. Target first: owner Windows 11 PC and an individually identified spare S3 with native USB port; no assumption that the board's USB-UART connector supports USB-OTG. No automatic physical flashing, wiring, driver/eFuse changes, or acquisition of other devices.

## USB-HW-001 — Native USB controller and board constraints

**DOCUMENTED.** ESP32-S3 USB-OTG has a full-speed peripheral and internal PHY (12 Mbit/s signaling, not 480 Mbit/s high speed). USB Audio Class 2.0 is a class specification, not a claim of high-speed USB operation. Espressif's device stack supports six configurable non-control endpoints and a maximum of five active IN endpoints including EP0; physical endpoint allocation, direction, FIFO and driver limits must be checked for the actual profile. Native data GPIO20 D+, GPIO19 D−. USB-OTG and USB-Serial-JTAG share the internal PHY; simultaneous use requires an alternate PHY arrangement, so do not depend on native serial/JTAG logging while UAC owns it. UART logging/recovery is preferred if an identified board provides it. Do not burn eFuses or assume the two physical USB ports of a dev board are interchangeable.
Sources: [Espressif USB device stack](https://docs.espressif.com/projects/esp-usb/en/latest/esp32s3/usb_device.html), [ESP-IDF v6.0 external PHY documentation](https://docs.espressif.com/projects/esp-idf/en/v6.0/esp32s3/api-reference/peripherals/usb_device.html), [USB-OTG rates](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_otg.html). Living documentation consulted 2026-11-28; freeze SDK and component hashes when implementing.

**NOT-RUN.** Exact spare-board revisions, native port and connector routing, flash/PSRAM sizes, board power, recovery and stable UAC enumeration. Preserve app/bootloader/partition backup and owner-approved restoration path; no automatic flash.

## USB-STACK-001 — UAC implementation options and compatibility

**DOCUMENTED.** Espressif provides the TinyUSB-based [usb_device_uac v1.3.2 component](https://components.espressif.com/components/espressif/usb_device_uac/versions/1.3.2) for bidirectional host/device audio. The registry describes configurable sample rates and up to 8 speaker/4 microphone channels; those maxima are API/profile limits, not evidence of simultaneous S3 throughput or DAW compatibility. The component documents no dynamic MIC/SPK sample-rate configuration and an inability to support Windows and Linux simultaneously in its current implementation; its macOS-related macro can change Windows recognition. Speaker receive and microphone transmit callbacks permit digital loopback or synthetic/processed data without physical analog converters. Default initial buffering and callback intervals can introduce latency; inspect code and configure intentionally. The [official UAC guide](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_device/usb_device_uac.html) describes FIFO-based feedback and configurable buffering; [example](https://github.com/espressif/esp-iot-solution/tree/master/examples/usb/device/usb_uac).
Sources: [registry](https://components.espressif.com/components/espressif/usb_device_uac?language=en), [UAC device solution](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_device_solutions.html).

**PROPOSED comparison:** (A) minimally modified official UAC2 example with pinned component, then digital loopback; (B) custom TinyUSB UAC descriptors and callbacks if A's latency, channel topology or OS constraints justify it; (C) UAC1 compatibility profile only if researched and verified separately. Lock ESP-IDF, esp_tinyusb, TinyUSB, component registry resolution, toolchain, descriptor bytes, compiler flags and firmware SHA. No wildcard dependencies in evidence-producing builds. Validate descriptor lengths, interfaces/alternate settings, terminal graph/clock sources, endpoint addresses and packet limits offline before hardware. Do not claim custom implementation automatically solves compatibility. Preserve reference and licenses before copying.

## USB-HOST-001 — Virtual input/output, host audio topology and DAWs

**DOCUMENTED.** Windows includes the UAC2 class driver usbaudio2.sys from Windows 10 version 1703 onward. Microsoft specifies audio terminal clock connectivity, a single selected clock source, explicit feedback for asynchronous OUT (implicit feedback unsupported), and packet deviations bounded to one audio slot. Shared clocks across multiple endpoints have limited support. Consult driver-specific descriptor and control-request requirements, including frequency GET CUR/GET RANGE and zero-bandwidth alternate setting.
Source: [Microsoft USB Audio 2.0 driver requirements](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/usb-2-0-audio-drivers).

**PROPOSED.** "Virtual input/output" means physical S3 enumeration as a real class audio device with internally generated/routed digital channels, not a PC-only virtual cable driver:
- USB OUT = PC playback/render to S3 ("speaker" from host view).
- USB IN = S3 to PC capture/recording ("microphone" from host view).
- 2 OUT channels + 2 IN channels = first bidirectional digital stereo interface. No ADC/DAC necessary. Host sends source audio, firmware processes it, host receives the return.
- Multiple channels in a single stream are not automatically separate selectable Windows audio devices, nor independent clock domains. Begin with one audio function and one stream per direction; expand to multichannel bus and separately qualify discrete endpoints/alternate settings, dry/wet returns, sidechain routing and channel labels/maps.
- UAC class compliance does not supply a vendor ASIO driver or guarantee DAW audio insert support. Test Windows endpoint format discovery, WASAPI shared and exclusive (where supported), then actual DAW routing, channel visibility, monitoring and roundtrip. Evaluate user-space ASIO wrapper separately if needed; never claim ASIO support from UAC enumeration.
- Begin Linux ALSA and macOS Core Audio later as independent profile/host qualification, not inferred from Windows.
- UAC mute/volume and optional USB MIDI/control are separate features; endpoint budget and simultaneous performance require verification. No DAW plug-in protocol automatically provided by UAC.

**NOT-RUN:** enumeration, capture/playback channel exposure, WASAPI, actual DAW routing, independent virtual streams, host format changes, composite MIDI/control. No USB-specific results in Diviner's serial PCM evidence.

## USB-BUDGET-001 — Full-speed transport arithmetic and limits

**DERIVED.** Raw PCM bytes/s = sample_rate × channels × bytes_per_sample. For 48 kHz, one full-speed USB frame (1 ms) nominally carries 48 audio sample frames. Packet sizes below exclude protocol, feedback, alternate-setting scheduling, possible extra sample frame, and all CPU costs; use true subslot width (24-bit packed =3 B, 24-bit-in-32 =4 B). Full speed 12 Mbit/s is shared raw signaling. Standard full-speed isochronous data endpoint maximum is 1023 payload bytes per USB frame; confirm exact controller and stack limits, allocation and worst-case packet sizes. Aggregate capacity is smaller than raw bus rate and not validated by the table.

| 48 kHz format | OUT/IN channels | OUT nominal B/ms | IN nominal B/ms | Aggregate PCM Mbit/s |
|---|---|---:|---:|---:|
| PCM16 | 1/1 | 96 | 96 | 1.536 |
| PCM16 | 2/2 | 192 | 192 | 3.072 |
| PCM16 | 4/4 | 384 | 384 | 6.144 |
| PCM16 | 8/4 | 768 | 384 | 9.216 |
| PCM24 packed | 2/2 | 288 | 288 | 4.608 |
| PCM24 packed | 4/4 | 576 | 576 | 9.216 |
| PCM24 in 32-bit subslot | 2/2 | 384 | 384 | 6.144 |
| PCM24 in 32-bit subslot | 4/4 | 768 | 768 | 12.288 (impossible on raw 12 Mbit/s) |

Eight channels ×48 samples ×3 B = 1152 B nominal in one direction, exceeds a single full-speed isochronous endpoint's limit. Nominal 8-out/4-in PCM16 requires 9.216 Mbit/s aggregate before overhead; do not infer it fits. At 96 kHz multiply the 48 kHz numbers by two. 44.1 kHz frames have a fractional cadence; packet size variation and sample-clock control must be correct, not rounded to constant 44 frames. S3's USB-OTG is not HS even when enumerated as UAC2. For every candidate calculate max packet with clock tolerance and framing, endpoint/FIFO allocation and host admission; reject impossible profiles before hardware. Start at fixed 48 kHz PCM16 stereo duplex; 24 kHz or mono as diagnostic/fallback if host profile supports it.

Sources for bus constraints: [Espressif USB OTG](https://docs.espressif.com/projects/esp-iot-solution/en/latest/usb/usb_overview/usb_otg.html), [USB 2.0 specification](https://www.usb.org/document-library/usb-20-specification); Microsoft driver requirements in USB-HOST-001. Values above are arithmetic, not measured goodput.

## USB-TOP-01-001 — Packed and padded PCM24 profile candidate

**BUILD-QUALIFIED CANDIDATE (2026-12-03).** [Draft PR #44](https://github.com/techrote/USBaudio-ESP32S3/pull/44) carries [TOP-01 source at commit `9aca05d`](https://github.com/techrote/USBaudio-ESP32S3/tree/9aca05d9dc75ce05253ebaaf23e43f0d9a6c2264/specimens/usb-topology/TOP-01-packed24) with packed 24-in-24 and padded 24-in-32 full-speed UAC2 stereo at 48 kHz. Each has loopback and channel-unique sequence profiles. Dependencies are locked to ESP-IDF 5.5.6 (`880a203ae603d08a94d06aa01e0d6761958e5e9e`), `usb_device_uac` 1.3.2 and TinyUSB 0.19.0~3. Fresh local rebuilds of all four profiles passed; the exact application hashes and byte lengths are in the committed [build receipts](../../specimens/usb-topology/TOP-01-packed24/evidence/build/).

**COMPILED DESCRIPTOR EVIDENCE.** Offline extraction from the firmware ELF validates three UAC2 interfaces, stereo Front Left/Front Right channel configuration (`0x00000003`) in both directions, zero-bandwidth alt 0 and active alt 1, asynchronous playback OUT with explicit 4-byte feedback, and asynchronous capture IN. Packed profiles advertise a 3-byte subslot, 24 valid bits and 294-byte endpoints; padded profiles advertise a 4-byte subslot, 24 valid bits and 392-byte endpoints. Hash-bound receipts and retrievable application binaries are retained under [build evidence](../../specimens/usb-topology/TOP-01-packed24/evidence/build/). The static UAC2 clock-source descriptor carries no nominal frequency. Endpoint sizing implies a 48 kHz design budget, but runtime clock `GET_CUR` behavior remains unverified.

**DERIVED PROFILE BUDGET (CORRECTED).** The pinned TinyUSB endpoint formula reserves 49 stereo sample frames per 1 ms interval (48 nominal plus one cadence-tolerance frame). Maximum isochronous payload including feedback is 592 bytes/frame for packed-24 and 788 bytes/frame for padded-24. A source audit found that the prior 15,846/21,128-byte audio-storage totals counted only TinyUSB endpoint FIFOs and application PCM, omitting the Espressif component's double capture staging and playback scratch arrays, the ring's generation tags, TinyUSB DWC2 linear packet buffers, 64-byte audio control/4-byte feedback buffers, and shared 64-byte EP0/8-byte DWC2 setup buffers. TinyUSB endpoint unions round the packed-24 OUT FIFO and each linear packet buffer to 4-byte alignment; the accounting now includes that. The component staging arrays are bounded to the largest callback blocks. With pinned 10 ms worker intervals, corrected explicit USB/audio-array estimates are 27,876 bytes packed-24 and 35,748 bytes padded-24. The v2 pre-build guard includes those arrays, restricts this stereo application to two channels at 48 kHz, models `pdMS_TO_TICKS()` and rejects capture intervals that either round to zero ticks or produce a cadence different from the configured interval (at 100 Hz, 11 ms becomes a 10 ms tick). The qualified 10 ms capture interval maps exactly to one tick. It enforces project limits of 900 aggregate isochronous payload bytes/frame and 40 KiB explicit USB/audio arrays, alongside the 1,023-byte per-endpoint USB limit. The project limits are not whole-chip RAM or universal USB limits; stacks, allocator metadata, UAC structure fields and unrelated firmware allocations are excluded.

**COMPONENT TIMING CORRECTION.** The pinned UAC component's playback inactivity setting is documented in milliseconds, while `esp_timer_get_time()` returns microseconds. The TOP-01 component patch now converts the configured millisecond threshold by `1000LL` before comparing, avoiding both a factor-of-ten unit error and signed 32-bit overflow for large valid Kconfig values. The budget receipt reports the resulting threshold; runtime recovery behavior remains a physical qualification item.

**LINK-MAP MEMORY EVIDENCE.** The final four local ESP-IDF 5.5.6 builds bind `esp_idf_size` results and a SHA-256 of each linker map in their build receipts. `packed24` uses 74,767 of 341,760 DIRAM bytes, with 266,993 remaining; `packed24-sequence` uses 74,391, with 267,369 remaining; `padded24` uses 79,855, with 261,905 remaining; and `padded24-sequence` uses 79,863, with 261,897 remaining. Every profile uses all 16,384 configured IRAM bytes (zero link-time IRAM remains). This is static link-map accounting only: UAC staging arrays are dynamically allocated, and runtime heap, allocator fragmentation, stacks, PSRAM, callback timing and USB continuity are not measured by these totals. See the per-profile [`build-receipt.json` files](../../specimens/usb-topology/TOP-01-packed24/evidence/build/).

**OFFLINE SOFTWARE RESULTS.** The host oracle covers packed and padded sequence generation/verification, channel swaps, padding corruption, loss, duplication, reordering, truncation, silence and byte-exact identity. The firmware-tool suite covers descriptor parsing/validation, component-patch idempotence, link-map receipt extraction, and positive/negative endpoint, storage and scheduler-budget cases. The corrected checkout has 21 host-oracle tests and 25 firmware-tool tests; its new receipt will bind the final source revision and test logs. Earlier hosted workflow [run 47025776848 PASS](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47025776848) uploaded the then-current logs and receipt as artifact `top01-offline-evidence` (2,403 bytes; SHA-256 `2061de2df682777657195d3b86c921e36e5a8f36018cc49504e48358b0f191e9`; artifact retention expires 2027-03-03). These results verify host-side logic and compiled artifacts only; the current change still requires hosted rerun.

**NOT-RUN PHYSICAL GATES.** No Windows enumeration, accepted host format, runtime channel map, WASAPI capture/playback, sustained transfer, runtime clock query, latency or reconnect is established by this candidate. ELF-extracted descriptors are not an on-wire capture. Packed-vs-padded Windows admission and channel-map comparison remain required before promotion.

## USB-CLOCK-001 — Audio scheduling, drift, latency and fault behavior

**PROPOSED.** Separate USB service task/callbacks, fixed-capacity SPSC rings, single audio clock/processing ownership, and control/telemetry/network tasks. No heap allocation, logging, network wait or unbounded lock in deadline-critical code. Use explicit bounded startup prefill, under/overrun accounting, discontinuity flags, deterministic concealment/mute, clip/saturation and click-free bypass. USB transfer cadence is distinct from internal DSP block size, host period, I2S clock, and actual end-to-end latency. Never infer roundtrip from a single buffer or USB frame.

At 48 kHz nominal 32/64/128/256 sample DSP blocks = 0.667/1.333/2.667/5.333 ms respectively (DERIVED). A block is an execution deadline for the chosen scheduling contract, not all available compute. Measure scheduling, conversion, kernel, mix, queue, feedback, USB servicing, cache and preemption separately, plus actual end-to-end distributions. At fixed clock difference 100 ppm (illustrative, not measured), relative sample-rate mismatch = 4.8 frames/s at 48 kHz; even small mismatch accumulates. Use one declared clock source and explicit feedback or an appropriate measured rate adaptation strategy; optional resampler for independent clock domains. Never silently drop/repeat samples or claim bit-exact bypass while resampling.

Proposed latency model: host render queue + USB OUT service + receive ring/prefill + DSP scheduling/block/algorithm delay + return ring + USB IN service + host capture queue. If bridging, add actual queue/transport/remote work and clock-domain adaptation; measure jointly rather than summing unrelated p99s. Use sequence-marked impulses, chirps and sample-index correlation on a single host clock where possible; calibrate host loopback/control; separate device sample lag from complete host roundtrip and external analog loopback. USB SOF/log timing not itself audio latency. Report p50/p95/p99/max, sample counts, drift slope, ring minima/maxima, discontinuities, missed deadlines and actual host configuration.

## USB-FX-001 — Digital DSP/FX processor

**PROPOSED reference pipeline:**

PC playback stream → native USB OUT → bounded receive ring → DSP block graph → bounded return ring → USB IN → PC capture stream.

Start with sample-exact identity (no resampling or gain), channel-order impulse witness, gain/polarity, then one-biquad and stereo delay. Progress to multi-band EQ, modulation/chorus, dynamics and feedback-safe reverb; optional FFT/convolution, granular and spectral processing only after measured compute and memory headroom. Define precision (float32/Q formats), accumulator saturation, denormal handling, coefficient stability, delay-line memory/latency, interpolation, clipping, fixed-point noise and long-state error. Compare host reference output and on-target output with explicit tolerances. Provide useful presets and click-free parameter changes; avoid feedback routes without explicit intentional gain limits. Host monitoring can produce external loops; start muted or low level, explicit routing and stop/panic. Dry/wet return channels and sidechain experiments after stereo stability.

**NOT-RUN.** USB full-duplex roundtrip, bypass exactness, DSP correctness under streaming, sustained real-time effects, overload behavior, radio coexistence. Prior EMP-DSP-001 measurements are isolated scalar timed steps and do not establish USB DSP voice counts or headroom. E.g. S3 float modal 32×512 median 1.741 ms vs fixed 3.346 ms at its measured scalar scope; do not extrapolate by sample rate, block length or USB overhead.

## USB-SYNTH-001 — USB-connected synthesizer and instrument

**PROPOSED.** Generate PCM in local audio clock and deliver USB IN to host as recordable instrument (initially mono or stereo); optional USB OUT for FX sidechain, backing audio or hybrid input. Basic oscillator/envelope/polyphonic voice allocator, bounded note state, sample-indexed events, all-notes-off, reproducible patches, touch or MIDI control. Begin with test tone and finite deterministic sequence, then a musically usable local synth. Compare control-to-sample event timing and host-observed response; qualify voice count, note stealing, peak load and jitter with USB transport active. Optional USB MIDI composite device only after endpoint audit and independent enumeration/traffic tests; UART/BLE/ESP-NOW control alternative. MIDI and audio class clocks are not sample locked by default. S3 is not the classic ESP32 internal DAC; local analog audio requires appropriate external I2S codec/DAC and separately verified wiring. No assumption that analog hardware is installed.

## USB-BRIDGE-001 — S3 as a digital audio/control gateway to other ESP32 hardware

**PROPOSED topologies, not measured:**
1. USB-to-control bridge: local S3 USB audio/DSP; transmit MIDI-like timestamped events, compact modulation, patches or analysis to peers. Peer synthesizes locally or returns state. Most plausible first heterogeneous architecture.
2. USB-to-peer DSP gateway: retain local audio deadline/clock and safe bypass; asynchronously dispatch large/stateful kernels or advance-scheduled processing; return compact results or buffered audio only with explicit budget. Compare local vs distributed matched useful workload and concurrent capacity, not merely radio RTT.
3. Digital audio transport bridge: exchange actual PCM via a verified wired interface first (e.g. UART only if throughput measured, SPI/I2S with correct master/slave/clock/pin/voltage roles) and independently evaluate ESP-NOW/UDP. Clock-domain drift, bounded jitter buffer, drop/concealment, rate adaptation and overload are mandatory. No network in USB/audio callback, no blocking waiting for a missing peer.
4. USB-connected remote synth: host controls S3/peers, local or peer generated audio routed to USB IN. First favor local audio plus peer events/state; remote audio return an experimental profile. Bidirectional control, peer reset, stale-message rejection, authentication/pairing and visible disconnection required.

**DERIVED bridge screening.** 48 kHz stereo PCM16 requires 192,000 B/s one way or 384,000 B/s duplex, before framing; compare to EMP-RADIO-001 (e.g. observed S3 SoftAP UDP ~138–151 kB/s with different offered loads, ESP-NOW ~16–26 kB/s). These do not demonstrate sustained 48 kHz stereo. Even 24 kHz stereo needs 96,000 B/s one way and prior best PCM still concealed ~11–13% of blocks. Do not use WiDAC's CPU store rate or sparse header recovery as usable continuous RF throughput. Real job/RPC and streaming physical tests are missing. Distinguish remote acceleration from concurrent expansion.

## USB-COMPUTE-001 — Computational research agenda

**PROPOSED before new hardware:** implement reproducible reference DSP kernels and test/oracle generators; use deterministic impulse, noise, stepped sine, chirp, multitone, silence, extreme inputs, long-duration fixed-seed sequences. Measure spectral response, phase/group delay, aliasing, THD+N/SNR where method is defined, clipping, DC, stability and CPU/memory costs. Compare scalar C/C++, S3-specific optimized instructions/intrinsics or assembly, ESP-DSP and fixed/float variants. [ESP-DSP upstream](https://github.com/espressif/esp-dsp) documents optimized FFT, FIR, IIR and other math routines; investigate actual chip-specific backend, precision, alignment, fallback, license and ABI; do not assume any particular acceleration. Pin commit and toolchain. Benchmark mixed USB-like service and DSP load, allocation alignment, internal/PSRAM memory, cold/warm working set, block lengths 32/64/128/256/512, channels and voices. Host results prove correctness or relative host cost only, not target speed. Simulate ring/feedback/drift and queue faults, descriptor validation, randomized chunking, lifecycle and bounded overflow. Keep raw test vectors and machine-readable output.

## USB-PHYSICAL-001 — Staged owner-hardware qualification matrix

**PROPOSED stages, all currently NOT-RUN.** Exact source, binary digest, board ID, native port, driver/OS build, host API, sample rate/format, endpoints/packet descriptor dump, clock mode, CPU/flash/PSRAM settings, power/radio/thermal context, instrumentation and sample counts accompany each result.

| Stage | Minimal executable witness | Promotion boundary |
|---|---|---|
| H0 inventory/recovery | identify S3 and native USB port, backup, build pinned example; no flash without approval | reproducible source/build and restore instructions |
| H1 enumeration | Windows descriptor dump and actual render/capture endpoints, reconnect/suspend/resume | host recognizes fixed 48 kHz PCM16 intended topology; report failures |
| H2 simplex | deterministic USB IN generator and OUT sink separately, samples/channel verification | continuous data, known counts, documented queue behavior |
| H3 duplex bypass | simultaneous host playback/capture with unique channel impulses and sequence-rich PCM, reference correlation | measured integrity, roundtrip and drift; no hidden loss/resampling |
| H4 local FX | gain, filter, delay and realistic presets, portable oracle and target capture | verified transfer function/error and deadline distribution, bounded failures |
| H5 synth | host records playable generated instrument, MIDI/control path as optional separate variant | meaningful sound, measured note timing/polyphony under streaming |
| H6 channel/format sweep | 1/1, 2/2 first; 4/4, 8/4 only within checked budget; 44.1/48/96 kHz and 24-bit profiles separately | host negotiation, continuity and exact topology; no unsupported blanket matrix |
| H7 bridge | matched local/remote computation plus one verified wired or wireless data/control path | measured net benefit or explicit negative result and safe fallback |
| H8 long run & resilience | 30+ minute proposed initial soak after short smoke passes; repeat sessions, varying buffer sizes and host load, radio off/idle/active, reconnect/reset, thermal/heap | report p50/p95/p99/max, gaps, CPU, heap, drift and recovery; thresholds agreed per profile |
| H9 cross-platform/DAW | actual Windows host/DAW first, then separate Linux/macOS profiles and independent QA | exact host/device evidence; no inferred universal compatibility |

Never claim continuous audio from enumeration, finite capture, a host replay or compile. Measure sustained source and sink samples against sequence and elapsed clocks; report all attempted sessions and why excluded. Independent analog loopback only if analog I/O exists and appropriate safe fixture is approved. Use low-amplitude test signals, controlled thermal conditions and verified electrical connections; don't experiment with unknown voltage or unattended hardware. Host control tooling should allow manual device selection, no automatic flashing or irreversible configuration. No production releases before owner physical review.

## USB-QUESTIONS-001 — Retrieval backlog

PROPOSED retrieval and experiment backlog; physical measurements NOT-RUN.

1. Exact S3 native UAC endpoint and FIFO allocations, official v1.3.2 Windows-vs-Linux incompatibility cause, custom TinyUSB descriptors and alternatives; pin source/commit and reproduce.
2. Minimum achievable stable digital host roundtrip on Windows 11 at 48 kHz stereo, configurable buffering and clock/feedback policy; compare actual DAW and WASAPI, not just USB cadence.
3. Scalar versus S3-optimized DSP throughput at realistic block lengths and precision; voice/filter/FFT/reverb budgets with USB and optional radio active.
4. Multichannel virtual buses vs distinct streams, channel mapping, dry/wet and sidechain, optional MIDI/control composite endpoint limits and host compatibility.
5. Deterministic asynchronous node tasks and bridge clock/packet policies with measured local-vs-remote benefit, not speculative radio speed.
6. Long-run memory fragmentation, PSRAM/flash/cache contention, thermals and instrumentation overhead A/B; target CPU/heap/queue budgets derived from measured distributions.
7. Separate hardware USB synth and FX instrument examples: portable DSP, reproducible patches, Windows capture scripts, qualification receipts and rollback.

Each later computational or physical research mission must produce new scoped claims, reproducible artifacts and negative results; this baseline is an initial seed, not an implementation mandate or proof of hardware success.
