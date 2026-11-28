---
id: RAG-CONVERGENCE-QUALIFICATION
version: 1.0.0
status: DRAFT-HOLD
---
# Convergence qualification and physical research package
## CONV-001 — Source reconciliation and evidence boundaries

BUILD-REPORTED predecessor; exact convergence CI receipts are separate. Host benchmark and successful compilation are not measured ESP32-S3 timing or application speedup.
Base main 3ef7a6ce2b169fb8529cfc59d52bff03f379508c; DSP 3d7bed63e391554556f8f9f6041e929b3fa80cc1; compute 0724120f6fce09312023ae0b355a882de360883f. Preserve both parent lineages, standalone DSP-03 and all frozen outputs. Only the research convergence branch is modified. No reference repository, USB-UAC branch, firmware flash or physical configuration change. Exact head build evidence is required; predecessor [run 46095537468](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46095537468) had four successful native jobs and failed S3 build: printf uint32_t mismatch and misleading indentation. Fix both; target build/linked instruction gates must be rerun, not assumed. Do not promote earlier cancelled/superseded runs.

## CONV-002 — Independent computational tests
Run Node verify from root, independent Python arithmetic, deterministic retrieval and archive jobs; see research/rag-convergence-001. The original model uses stack-specific device FIFO assumptions, not USB specification universal limits. Archive recovery validates pinned SHA-256, sizes, ZIP CRC and status inventory; complete raw sample reconstruction remains a separate gate. Original 195 PCM run records (50 measured, 145 failed) refer to counters/energy, not analog waveform; all-size scalar savings 3–912 us derived from published medians (RCE-004). Report independently reproduced physical timing only after new board runs, which are NOT-RUN here.

## CONV-003 — Physical benchmark protocol (NOT-RUN)

PROPOSED; physical execution NOT-RUN.
Use standalone DSP-03 ESP-IDF v5.4.2 with ESP-DSP v1.6.0, default internal memory first; optional quad PSRAM profile only on compatible board. Retain classic ESP32/C3 portable scalar comparison as separate future builds, not supported by this S3-only target. Profile exact ELF/bin SHA, board revision, actual/configured clock, core, IDF, CPU affinity, heap, PSRAM type, radio/USB load, seed 23063. Baseline 8 warmups, 101 indexed raw repetitions per case; observer_empty measured with same timing wrapper. Export paired elapsed ns and cycles before sorting; serial prints outside timed interval but between workloads, so test observer/no-export configurations later. Compare 32/64/128/256/512 frames and 512/2048/8192/32768 element memory dot, scalar/unrolled/AES3, aligned vs rejected misaligned, state reset vs continuous, output oracle. Run fresh boots x3 minimum; retain all failed/unsupported/allocation cases. Raw replay via trace_verify.py; report nearest-rank p50/p95/p99/max per boot, not pooled as if independent. Separate multicore interference, USB-loaded sustained 48k timing, cache cold/warm, radio, PSRAM/internal, and long runs. Host benchmark is HOST only. No physical execution authorized.

## CONV-004 — USB-UAC independent advisory
For PC/DAW-only USB FX, start simple PCM16 stereo duplex at 48 kHz, pinned stack, explicit clock controls, feedback and alt settings. The modeled 48 kHz packed24 stereo duplex can pass nominal bus screen but fail TinyUSB 0.18.0 device FIFO (269/256 words); 44.1 kHz packed24 is stack/DMA dependent. Do not generalize to all descriptors or stacks. Record real endpoint allocation and register snapshots, class-driver negotiation, render/capture clocks, ring occupancy, sequence gaps and latency at low signal; test WASAPI/DAW separately. Composite control/MIDI endpoints consume resources. For custom VST3 bulk accelerator use bounded asynchronous queues and fallback, no blocking audio callback; compare local DSP against total transfer+compute and quality. Independent synth can be capture-only or vendor-specific; no obligatory bridge/cluster. Autonomous host is distinct from PC USB-device mode (CLUST-001). Every hardware experiment NOT-RUN.
