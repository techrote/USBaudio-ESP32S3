---
id: RAG-COMPUTE-PHYSICAL
version: 1.0.0
status: PROPOSED-NOT-RUN
---
# Priority physical experiments

All experiments NOT-RUN in this mission. No hardware actions, flash or reference-repository changes authorized. Common evidence: board pseudonymous ID and revision, physical connection, toolchain/config/source and binary SHA, complete attempts including failures, raw time series and counts, test seed, exact input/output quality, synchronized clock method where applicable, repeat sessions and observer variants. Inspect safe board ratings, port/pin conflicts and restore path before any physical changes. Keep separate implementation specimens; no platform mandate.

## RCP-001 — P0: recover raw baseline and independent reconstruction

PROPOSED; physical tests NOT-RUN.

Clone Diviner read-only at 771064d419c4391f8252a31107606f4a801e8186; verify archive SHA and member manifests; independently parse per-run target/serial records, compare exact kernel nearest-rank p50/p95/p99/max and repetition-specific distributions, memory capability/fragmentation and raw RTT histogram and reply counts. Repeat raw-to-counter comparison for PCM; where no sample stream is retained, mark SNR arithmetic only. For SDR re-decode raw IQ offline against frozen test vectors; preserve conditional denominator, no-header and missing windows. No new hardware needed for this stage. Do not replace report-level evidence silently.

## RCP-002 — P0: native USB endpoint/FIFO boundary

No hardware was flashed and no USB audio operation was independently proven by either computational research mission. Actual hardware admission and host audio behavior remain NOT-RUN.

PROPOSED; physical tests NOT-RUN.

Compare official component v1.3.2 and separately pinned TinyUSB 0.18.0 or alternate backend; actual resolved versions and source must be recorded. Test mono/capture-only, stereo PCM16 48k, packed24 44.1/48k, 24-in-32, asymmetric directions and optional MIDI endpoints. Preflight packet and allocator gates, then record enumeration, descriptor/control trace, alternate selection and actual FIFO register allocation (DMA and non-DMA). Record every rejected profile and whether rejection comes from controller, stack or host. Do not override protection to force oversize configuration. Begin with pure PC-only device, no radio. Report Windows 11 class-driver identity, WASAPI supported formats, actual DAW channel and routing behavior. Claim closure: RCM-001, RCU-001–003; no inferred compatibility.

## RCP-003 — P0: digital identity, timing and feedback

PROPOSED; physical tests NOT-RUN.

Use deterministic distinct channel sequences, known low-amplitude impulses, long pseudorandom streams. Test simplex then duplex, bypass sample identity, 44.1/48k, 32/64/128/256 block, 1/2/4/8+ ms ring options. Measure host render/capture roundtrip on one clock plus target release/completion, ring min/max, sequence counts, drift over 30+ minutes, explicit feedback, overflow/underrun and discontinuity. Test unplug/reconnect, suspend, mute, deliberate host stall with recovery. Compare no-adaptation and bounded clock correction/resample under controlled drift; output SNR/THD+N and phase error when resampling. No assumption of analog I/O; separate analog fixture only with approval.

## RCP-004 — P1: matched DSP, memory and scheduling

PROPOSED; physical tests NOT-RUN.

Same algorithm, coefficients, precision tolerance, seed and output; classic CYD, S3 and C3 fresh boot (C3 first physical execution). Sweep scalar float/fixed and ESP-DSP or separate vector implementation; small/large blocks and aligned/misaligned 16 B input. Hold CPU/flash/PSRAM clocks, memory capabilities, radio off first, then USB duplex/radio and UI. Retain disassembly, actual optimized dispatch, warm/cold cache, observer-minimal vs detailed vs ordinary A/B, per-boot distributions, worst block response and largest free DMA/internal block, not just average kernel cycles. Include voice/mix state and delay memory, aliasing, numerical stability, dropouts. Quantify per-core scheduling and cross-core queue/lock overhead. Claim closure RCA-001–005, RCM-002.

## RCP-005 — P1: matched remote computation and wired alternatives

PROPOSED; physical tests NOT-RUN.

Use exact same local/remote kernel and output. Compare resident-state and transfer-every-job with 64/256/1024 B requests/results, batching, 1/2/4 nodes and workload rates. Initiator clock timestamps submission-to-validated-result, queue time, serialization, compute and apply; capture timeouts and censoring, local freed CPU and deadline impact. UART 1/3 Mbaud, SPI 8/20 MHz and I2S where board pin/clock/electrical feasibility separately verified; no physical wiring here. Compare wireless ESP-NOW, UDP and BLE with actual negotiated settings and loss/rejoin. Use comparable workload, quality and deadlines, retain negative break-even results. No blocking deadline callback. Claim closure RCM-004/005, RCT-001–004.

## RCP-006 — P2: packetized PCM and environmental confounders

PROPOSED; physical tests NOT-RUN.

Only after valid clock/transport instrumentation: sequence indexed TX/RX timestamps and synchronized reference, complete send/receive/queue reasons, actual packets and rendered samples. Sweep offered load, block, fragment, buffer, loss/reorder bursts and recovery; compare explicit concealment reference, no hidden drop/repeat. Separate application pacing from link capacity via isolated load and iperf control. Three or more independent sessions per cell; report attempted and accepted blocks, conditional sample quality, latency including missing-window policy. For thermal comparison fix geometry, airflow separately, record external calibrated probe, use safe stop thresholds; no causality from previous fan repeat. Raw RF work stays WiDAC and is not a prerequisite. Claim closure RCE-002/005, RCM-005. 
