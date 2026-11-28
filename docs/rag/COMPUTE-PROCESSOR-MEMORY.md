---
id: RAG-COMPUTE-ARCHITECTURE
version: 1.0.0
status: DRAFT-HOLD
as_of: 2026-11-28
---
# Processor, memory and execution architecture

## RCA-001 — Hardware features versus usable throughput

DOCUMENTED. ESP-IDF v5.5.5 commit b774170ff46c393eeb5e495ea37936038d3f4f4f: examined all three target soc_caps.h files directly. The chip family summary is [ESP-IDF v5.0 comparison](https://docs.espressif.com/projects/esp-idf/en/v5.0/esp32s3/hw-reference/chip-series-comparison.html). These are nominal SoC values, not board allocation guarantees.

| Feature | Classic ESP32 | ESP32-S3 | ESP32-C3 |
|---|---|---|---|
| Core | LX6, dual on CYD | LX7 dual | single 32-bit RISC-V |
| Typical max clock | 240 MHz | 240 MHz | 160 MHz |
| On-chip SRAM (nominal) | 520 KiB | 512 KiB | 400 KiB |
| Hardware single precision | yes | yes | not exposed/supported in this target |
| S3-specific PIE SIMD | no | yes | no |
| Native programmable USB OTG | no | yes | no |
| USB Serial/JTAG | no | yes | yes, fixed function |
| I2S controllers / UARTs | 2 / 3 | 2 / 3 | 1 / 2 |

Pinned [ESP32](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/soc/esp32/include/soc/soc_caps.h), [S3](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/soc/esp32s3/include/soc/soc_caps.h), [C3](https://github.com/espressif/esp-idf/blob/b774170ff46c393eeb5e495ea37936038d3f4f4f/components/soc/esp32c3/include/soc/soc_caps.h) SoC capability headers. Classic lines 158–160: 2 cores and FPU; S3 lines 46–57,87,145–154: USB/PSRAM DMA/SIMD, two cores, FPU, preferred SIMD alignment 16 B. C3 lines 23–30,132,214,415: GDMA, USB Serial/JTAG, single core, I2S and UART counts; absence of FPU/SIMD/OTG capabilities is a software-target constraint. [C3 USB fixed-function explanation](https://docs.espressif.com/projects/esp-idf/en/v5.1/esp32c3/api-guides/usb-serial-jtag-console.html). A C3 cannot be turned into a native UAC endpoint by changing its serial descriptors in application firmware. No measured C3 timing in Diviner.

No target has hardware double-precision arithmetic per [IDF FreeRTOS v5.5](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/system/freertos_idf.html). Use float suffixes, inspect generated symbols/disassembly for double helpers; compare actual output and cost rather than forcing fixed point. Classic LX6 has DSP/MAC support distinct from S3 PIE; C3 integer multiply/divide support is not vector DSP. Detailed instruction latency/issue/accumulator width for individual PIE operations and target compiler configurations still need pinned TRM/toolchain/disassembly and microbenchmarks. No inferred FLOPS or universal fixed-point advantage.

## RCA-002 — Caches, allocation and peripheral contention

DOCUMENTED: [S3 IDF v5.5 external RAM guide](https://docs.espressif.com/projects/esp-idf/en/release-v5.5/esp32s3/api-guides/external-ram.html). PSRAM and flash use shared cache resources; large working sets may evict instructions/data; flash cache-disabled intervals restrict ordinary external access. S3 DMA capability is not a promise that every peripheral driver accepts external buffers. DMA descriptors must stay internal, simultaneous CPU/DMA access can lower bandwidth, and task stacks are internal by default. Optional XiP/stack settings change the rules and need exact sdkconfig. Do not carry S3 DMA capability to classic CYD or C3. Linker reserved regions, stacks, radio, USB and DMA reduce usable SRAM; heap capability and largest available contiguous allocation matter more than raw total. A 40,016 B allocation cannot fit a largest block of 31,732 B even if aggregate free heap is 75 KB (EMP-MEM-001, PHYSICAL-REPORTED).

PROPOSED matched matrix: aligned 16 B versus deliberately offset buffers; 4/16/32/64/128 KiB working set; cold/warm, internal/external, one and two active cores, DMA off/on, USB simplex/duplex and radio off/on. Observe peak/minimum by heap capability, largest block, cache-sensitive throughput and block deadlines. Do not time only successful allocation paths. Record exact bus/flash/PSRAM clocks and cache config. GPIO-timed and cycle-counter variants quantify observer overhead. Numeric cost includes input/output conversion; no headroom from warm kernel medians alone.

## RCA-003 — RTOS and cross-core execution

DOCUMENTED: [ESP-IDF FreeRTOS v5.5](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32/api-reference/system/freertos_idf.html). ESP-IDF SMP differs from vanilla single-core FreeRTOS; tasks can have affinity and spinlocks guard shared critical sections. Floating-point use can pin a task to its current core under lazy FPU context handling; interrupt-context FPU is disabled by default unless configured. C3 is unicore. Two cores are not an automatic 2x throughput improvement. Task affinity, USB service priority, interrupt masking, preemption, locks, cache and Wi-Fi task placement require qualification. Interrupt delay is a distribution, not an RTOS tick constant. A busy tick is not an instruction retirement counter.

PROPOSED: separate deadline-sensitive service and optional work; compare core affinity, priority, DMA interrupts, cross-core SPSC vs same-core handoff with matched workload and queue lengths. Keep a nonblocking deadline path and bounded queue; time ingress, dispatch, DSP, return and host loop jointly. Sample hardware clock and publish p50/p95/p99/max, exact misses and numerator/denominator. No sum of independently reported p99s is a measured joint p99.

## RCA-004 — ESP-DSP dispatch and instruction specificity

DOCUMENTED source audit: ESP-DSP v1.6.0 commit 3a8bade3e4f702770cc8e9ff22329c803acea51b, [dispatch platform](https://github.com/espressif/esp-dsp/blob/3a8bade3e4f702770cc8e9ff22329c803acea51b/modules/dotprod/include/dsps_dotprod_platform.h), [public aliases](https://github.com/espressif/esp-dsp/blob/3a8bade3e4f702770cc8e9ff22329c803acea51b/modules/dotprod/include/dsps_dotprod.h#L98-L126), [S3 float dot product assembly](https://github.com/espressif/esp-dsp/blob/3a8bade3e4f702770cc8e9ff22329c803acea51b/modules/dotprod/float/dsps_dotprod_f32_aes3.S#L36-L74). Optimized dispatch is conditional on CONFIG_DSP_OPTIMIZED and target macros. The aligned S3 float dot-product path uses 128-bit loads into four scalar float registers and four madd.s instructions per loop, with fallback for length/alignment checks. This is not a four-lane arbitrary float vector MAC. Fixed s16 public alias in this revision selects ae32 when enabled or ANSI, rather than blindly choosing an aes3 function. Other fixed/vector and FFT functions have their own dispatch. Verify actual assembly at linked callsite, input length/alignment, accumulator/scale, saturation, tail handling and error. No new upstream code copied.

HOST-REPORTED upstream [ESP-DSP benchmark table](https://docs.espressif.com/projects/esp-dsp/en/latest/esp32/esp-dsp-benchmarks.html), living page accessed 2026-11-28, reports 256-point float dot product 1047 ESP32 and 432 S3 cycles at O2; 1311 ANSI Xtensa, 1563 ANSI RISC-V. That table's exact build commit and target test conditions not verified against v1.6.0 source; classify separately from pinned source dispatch, not our physical result and not a C3 measurement. At 240 MHz 432 cycles converts to 1.8 us for that specific benchmark, not a DSP callback time. Report speed and error for matched dot, FIR, biquad, FFT and modal workloads, fixed/float/vector, with and without realistic service load. Use portable reference, long-state recurrence and spectral/aliasing tests; no generalization of dot product speed to a synth.

## RCA-005 — Scheduling measurement contract

DERIVED: block deadline T=B/Fs; at 48 kHz, 32/64/128/256 frames are 0.667/1.333/2.667/5.333 ms. At 240 MHz one core has 160k/320k/640k/1.28M nominal cycles before all service overhead and interference. A deadline miss must be measured with actual release-to-completion time and queue state. Compare isolated cycles and concurrent real wall-clock distributions; do not count busy waiting or blocking enqueue as arithmetic work. See RCM-002 for explicitly hypothetical voice counts, RCE-004 for matched scalar observations, and the physical plan.
