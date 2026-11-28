---
id: RAG-COMPUTE-MODELS
version: 1.0.0
status: DRAFT-HOLD
---
# Executable predictive models (HOST-REPRODUCED, not physical)

Source: ../../research/rag-compute-001/models.mjs; frozen JSON/CSV in that directory. All numbers below computed by running the pure functions in the connector JS runtime. Node 18+ reproduction: `node research/rag-compute-001/models.mjs /tmp/model-output`; `node research/rag-compute-001/models.mjs --test` (24 invariants). usb 216, voices 135, clocks 72, offload 15, nodes 144, radio 216, wires 45 rows. No performance claim is a hardware observation.

## RCM-001 — Packet, periodic bus and stack FIFO screening

DERIVED: full-speed 1 ms interval, 12 Mbit/s signalling, 1023 bytes per isochronous endpoint per frame; one stream in each direction, independent max packets. MPS uses ceil(rate/1000 × (1+100 ppm)); at 44.1 kHz nominal floor-difference cadence is nine 44 and one 45 sample frames per ten USB frames. Rate tolerance is illustrative; actual descriptor maximum and clock law may differ. Periodic transaction time is a Linux-style worst-bit-stuff approximation from USB 2.0 §5.11.3 with 1 us host delay, 900 us per FS frame reserved-periodic screening; not exact host admission. See [Linux source](https://cos.googlesource.com/third_party/kernel/+/9f9d2760da8c7f94fae119fac3e13d5a1702f8f0/drivers/usb/core/hcd.c), [USB specification](https://www.usb.org/document-library/usb-20-specification). Explicit feedback IN 4 B reserved each frame as conservative example; other endpoint types and periodic loads require explicit addition.

DOCUMENTED source constraint, not universal hardware impossibility: TinyUSB 0.18.0 at 86ad6e56c1700e85f1c5678607a762cfe3aa2f47, [controller definition](https://github.com/hathach/tinyusb/blob/86ad6e56c1700e85f1c5678607a762cfe3aa2f47/src/portable/synopsys/dwc2/dwc2_esp32.h#L42-L48) and [allocator](https://github.com/hathach/tinyusb/blob/86ad6e56c1700e85f1c5678607a762cfe3aa2f47/src/portable/synopsys/dwc2/dcd_dwc2.c#L159-L239). Seven endpoint numbers including EP0, five simultaneous IN including EP0; model conservatively permits six total OUT including EP0 per ESP-IDF's 5 IN/OUT + 1 IN description. 256 words (1024 B) total. Shared RX words = 28 + 2 × (ceil(max(64, OUT max packet)/4)+1); TX words = ceil(each IN MPS/4) including 16 for EP0 and feedback. Add 14 reserved words in buffer DMA configuration. Assumes complete-empty TX interrupt, as configured in source; half-empty doubles allocation. Endpoint addresses, allocation order, alt switching, descriptor topology, software FIFO and stack build not proven. The numerical allocator is a version-specific gate: alternate implementation may differ. No adoption of that TinyUSB version is mandated.

| 48k stereo duplex | Worst packet bytes each | Bus us/frame (approx) | FIFO words non-DMA | Screen |
|---|---:|---:|---:|---|
| 2 B slot | 196 | 333.26 | 194/256 | PASS |
| 3 B slot | 294 | 486.13 | 269/256 | FAIL |
| 4 B slot | 392 | 638.85 | 341/256 | FAIL |

44.1k packed24 stereo duplex uses 251 words in modeled non-DMA mode, leaving five; DMA reserve makes it fail. Passing does not establish Windows enumeration or real-time transfer. Even USB-compliant profiles may fail a particular FIFO allocator. Additional endpoint (MIDI/control) allocations must be counted. Feedback, USB audio class, USB speed and actual host driver separate.

## RCM-002 — Voice capacity, memory and block deadlines

DERIVED sensitivity only: anchor 32 × 512 scalar float modal p99 1741 us at 240 MHz from EMP-DSP-001 -> 25.50 cycles per voice-frame. This is an average-equivalent conversion, not measured instruction cost, not a measured 64-frame execution, not all algorithms. Three named scenarios vary fixed service overhead, utilization and cycle multiplier; no empirical USB service distribution. One core budget only: (deadline_us × utilization - fixed_us) × MHz. Memory uses illustrative 32 B/voice, four stereo float block buffers and delay line (4 B/sample); 64/128/192 KiB usable memory assumed after firmware, not measured heap. Capacity=min(compute, contiguous available-memory screen). At 48 kHz block 64 without delay: optimistic 172 voices; empirically-anchored-assumptions 112 voices; conservative 35 voices. Not actual polyphony; include mixing, cache, IRQ, USB and correctness before qualification. Sweep block 32..512, 24/48/96 kHz, 0/100/1000ms delay. Memory model not placement, fragmentation or DMA proof.

## RCM-003 — Clock drift and feedback/resampling

DERIVED/host simulation. Two sample clocks differ by declared relative ppm; open-loop buffer centered at half depth. At 48 kHz, +100 ppm = 4.8 frames/s, 128-frame ring hits boundary after 13.333 s analytically, 13.334s in 1ms integration. Negative drift depletes instead. Synthetic bounded proportional/integral occupancy correction quantized to an illustrative rate quantum (not a USB descriptor or required feedback format); ideal-resample removes constant mismatch exactly, assumes perfect rate knowledge. Fluid model uses fractional sample counts, not integer USB packets, no FIR or sonic quality, delayed/noisy observations, feedback loop plant, host clock, or actual resampling algorithm modeled. Treat as stability experiment, not control law to deploy. Sweep signed ppm, buffers, 30 s; overflow and underflow distinct.

## RCM-004 — Synchronous speedup versus concurrent expansion

DERIVED: for sequential batch of N matched resident jobs, local N L, remote fixed overhead H + N R, strict speedup requires N > H/(L-R). H includes a whole RTT; do not add already counted transfer. Additional bytes only for hypothetical marginal overhead with separate service rate. At modal 1916/1741 us, H=4980 us requires N>=29; at 65536 us N>=375. These use a different-workload observed echo as a screening assumption, not actual job RPC; return sizes may make real numbers worse. No finite threshold when L<=R. For concurrent expansion, min(remote capacity across nodes, network service / bytes per job, local dispatch capacity) is a necessary throughput screen; locally freed fraction = job rate × (local compute - dispatch) / 1e6. M/D/1 queue mean valid only Poisson arrivals and deterministic service, rho<1; no correlated contention or actual scheduler. 1/2/4/8 nodes, 64/256/1024 bytes and 10..250 jobs/s. Independent network service caps mean node count can stop helping. No proof of hard deadlines or actual freed CPU.

## RCM-005 — Wireless audio buffering and wired comparison

HOST-REPRODUCED stochastic model, not measured packet loss. PCM16 stereo, 8..128 frames/block, 250 B total fragment limit, 20 B header, all fragments needed; serial application service, bounded sender age, per-fragment Bernoulli losses with a two-state burst Markov process, uniform jitter and rare additional delay. Loss, late and sender age drops separately counted; denominator all generated blocks; missing blocks concealed, no audio quality waveform. Three fixed seeds, 3000 blocks per cell; 2/8/32 block deadlines. The middle scenario constrains only service rate to observed 138240 B/s SoftAP UDP goodput, not measured one-way jitter or packet loss; it is a different workload/transport from ESP-NOW, not a calibrated prediction. Conservative service uses 25860 B/s observed ESP-NOW pace. Other parameters intentionally hypothetical. Report sample proportions, not physical CIs. No claim that increasing buffer solves sustained overload; larger buffer adds latency/memory. Re-run with actual distributions after synchronized packet and PCM traces.

48k stereo PCM16 192000 B/s before headers. At 24k, 32 frames, 20 B header, offered 111000 B/s for one fragment. UART 8N1 includes start/stop (10 bits/byte), SPI serial bits plus assumed setup, I2S continuous bit clock uses actual slot width (32 BITS here, not 32 bytes). Wired screens are serialization-only, no electrical, driver, flow control, clock negotiation, contention or measured latency. I2S modeled dedicated synchronous stream, no packet headers; shared clocks do not prove sample synchronization across independent USB devices. Compare actual board pin availability and verified electrical constraints separately.

## RCM-006 — Reproducibility and limits

HOST-REPRODUCED model arithmetic; physical qualification NOT-RUN. No hardware was flashed and the computational mission did not prove working native USB audio.

No native target builds, hardware tests, OS admission, physical latency, optimized-kernel timings, or raw RTT/IQ replay occurred. Tests include exact packet cadence, FIFO gates, raw bus limit, strict break-even, drift boundary, deterministic loss simulation and conservation, overload, and wired serialization. Model source and machine outputs are research aids only, not a required implementation framework. Hardware qualification must use exact firmware/descriptor hashes and measured distributions under realistic concurrent workload.
