---
id: USB-DSP-PHYSICAL-001
version: 0.1.0
as_of: 2026-11-28
status: draft-hold
source_base: 768c0af7e81d6bbd490b41e8b4c214626e1087ec
---

# USB-DSP-PHYSICAL-001 — target DSP and capture-only instrument

This note adds target observations from one separately allocated ESP32-S3 SuperMini. It preserves the exact image and host API tested. It does not qualify the parallel FX or synth populations, full-duplex transport, USB MIDI, or every UAC host profile.

## USB-DSP-PHY-HW-001 — allocated target identity and safe state

**Class:** PHYSICAL-REPRODUCED. **Status:** PASS for chip/flash/PSRAM identification and private flash backup. **Date:** 2026-11-28.

The allocation was initially located on COM13 as an ESP32-S3 QFN56 revision 0.2, 40 MHz crystal, 4 MiB XMC quad flash and 2 MiB AP_3v3 embedded PSRAM. The 4 MiB original flash read was retained outside Git and its size/hash verified privately. Security inspection found secure boot and flash encryption disabled and ROM download recovery enabled. No unique silicon ID or private backup hash is published.

After the DSP run, the owner explicitly authorized the one-time `USB_PHY_SEL` eFuse change needed to route the shared internal USB PHY to USB-OTG for native UAC operation. A before/after raw comparison found only `USB_PHY_SEL` changed from 0 to 1; [efuse-delta.json](../../specimens/dsp/DSP-PHY-001/evidence/efuse-delta.json) contains only the field delta. Other security/recovery eFuses were not written. This one-way change is not reversible; rewriting the original flash does not restore the USB Serial/JTAG PHY selection. On 2026-11-28 the owner confirmed the board that had changed to boot mode was the allocated target. BOOT/RESET ROM USB-OTG download entry was physically verified, the 4 MiB XMC flash was identified read-only, and the known SYN-PHY-001 images were rewritten with verified image hashes. Windows returned the UAC endpoint and a new 5-second capture passed basic stereo/audio checks. The original private image restoration itself remains untested. See the [sanitized recovery record](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/rom-recovery-2026-11-28.json). Espressif documents eFuses as one-time programmable and documents the internal-PHY choice in the [ESP-IDF USB-OTG console guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/usb-otg-console.html) and [eFuse manager](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/system/efuse.html).

## USB-DSP-PHY-DSP-001 — physical DSP-03 execution

**Class:** PHYSICAL-REPRODUCED. **Status:** PASS for the recorded target harness; NOT-RUN under USB streaming. **Date:** 2026-11-28.

The exact accepted DSP-03 `qualify.cpp`, `kernels.hpp` and `s3_backend.hpp` sources were copied byte-for-byte from the mission base commit and executed at 240 MHz on CPU0. The target image used IDF 5.5.6, Xtensa GCC 14.2.0 and ESP-DSP 1.6.0. This differs from the accepted source's IDF 5.4.2 build pin and is recorded as a distinct target build. The raw console completed `SUMMARY,83,0` and `END`. Independent parsing validated 83 checks, 38 quality rows, 162 timing configurations, 101 repetitions per case, 16,362 raw paired time/cycle rows and 162 cycle summaries; raw quantiles matched summaries. Timer resolution is 1 µs; short timings are quantized.

Observed memory before the workload: 311,635 B free internal heap, largest free internal block 217,088 B, 2,095,000 B free PSRAM. The 32,768-element internal allocation case was skipped because the allocation was unavailable. No USB, radio, concurrency or audio stream ran during this benchmark.

Selected 512-frame results:

| Workload | p50 | Observed maximum |
| --- | ---: | ---: |
| float dot / unrolled / AES3 dot | 18 / 11 / 4 µs | 22 / 21 / 8 µs |
| Q15/Q30 dot | 25 µs | 30 µs |
| phase modulation direct / table | 862 / 772 µs | 873 / 790 µs |
| biquad DF2 scalar / AES3 | 69 / 37 µs | 76 / 44 µs |
| 32-mode AoS / SoA | 1,482 / 1,473 µs | 1,490 / 1,485 µs |
| 64-tap FIR scalar / unrolled | 1,134 / 675 µs | 1,149 / 685 µs |
| 512-point FFT including input copy, scalar / AES3 | 355 / 244 µs | 379 / 251 µs |
| 8,192-element dot, internal / PSRAM | 274 / 4,404 µs | 280 / 4,410 µs |

The table is target timing for the named harness only, not a guarantee or a complete block budget. At 8,192 elements the PSRAM dot-product median was about 16.1× the internal-memory median. Q15 was slower than float in the measured oscillator path. Rational tanh was faster than `libm` tanh but did not implement the same curve. See [the physical specimen](../../specimens/dsp/DSP-PHY-001/README.md), [raw target receipt](../../specimens/dsp/DSP-PHY-001/evidence/physical-dsp-r2.raw.log), [per-repetition CSV](../../specimens/dsp/DSP-PHY-001/evidence/physical-dsp-r2.csv), [validated summary](../../specimens/dsp/DSP-PHY-001/evidence/physical-dsp-r2-summary.json) and [selected measurements](../../specimens/dsp/DSP-PHY-001/evidence/selected-measurements.json).

## USB-DSP-PHY-UAC-001 — Windows shared-mode capture-only UAC2

**Class:** PHYSICAL-REPRODUCED. **Status:** r1 Windows 11 shared-mode capture PASS. Current r3 app-only reflash and `303A:8051` enumeration PASS; 13 independent short exclusive restarts PASS; two shared captures complete with level caveats; two five-minute exclusive runs complete but both report device-position gaps, so sustained exclusive sample-position continuity is FAIL (evidence-scoped). Shared-path continuity/scaling remains INCONCLUSIVE. **Date:** 2026-11-28.

Firmware specimen SYN-PHY-001 is an independent UAC2 capture-only instrument built with IDF 5.5.6, `usb_device_uac` 1.3.2, TinyUSB 0.19.0~3 and `cmake_utilities` 1.4.1. Its exact app image is 229,312 B, SHA-256 `a119d723aa9a879b30964af00a55c11ed30bd23e90f1c5f1d472b7c2a32eb443`. The descriptor source exposes one AudioControl interface and one capture streaming interface, stereo PCM16 at 48 kHz, alternate 0 idle and alternate 1 with asynchronous IN endpoint 0x81, 196-byte maximum packet. There is no host PCM playback, feedback endpoint, MIDI or HID interface in the descriptor. Windows admitted the USB device with its class driver and exposed an active stereo recording endpoint. The endpoint's PnP parent matched the allocated VID/PID tree; the unique USB serial/MAC is intentionally omitted.

The host was Windows 11 Pro build 26300. The independent NAudio 2.2.1 utility opened the exact endpoint in WASAPI shared mode without installing drivers or changing the Windows default device. Windows' shared mix format was stereo 48 kHz IEEE-float32. The utility also captured as PCM16 at the same sample rate.

| Trial | Shared-mode host result |
| --- | --- |
| Initial float capture | Requested 12 s; 12.02 s WAV; 1,202 WASAPI data events; finite stereo; peak L/R 0.212/0.214; RMS 0.0582/0.0576; no clipping, zero frames or adjacent repeats in this file. |
| Short PCM16 capture | Requested 8 s; 8.01 s WAV; 801 WASAPI data events; 384,480 frames; peak L/R 0.211/0.211; RMS 0.0575/0.0577; no clipping. |
| Repeated start/stop | Three independent 2 s shared-mode starts/stops: 201, 200 and 201 data events; each returned a WAV and no API error. |
| Sustained shared-mode capture | Requested 300 s; host elapsed 300.058 s; 30,003 data events; 14,401,440 frames, 300.03 s at 48 kHz; 57,605,760 PCM payload bytes; peak L/R 0.2283/0.2347; RMS 0.05840/0.05823; no clipping. |

The 5-minute analyzer found 672 all-zero frames in 14,401,440 total, split across 354 short runs (longest 0.208 ms), and 3,103 repeated adjacent frames (longest run 0.188 ms). These short events are consistent with the deliberate score attack and PCM quantization, but are not individually classified or a calibrated USB drop counter. No extended zero or repeated-sample span was observed. The WAV contains 30 ms more media than the requested 300 s; this is capture start/stop buffering, not proof of exact end-to-end latency. The physical PCM16 WASAPI recording was compressed to FLAC and decoded back to PCM; source and decoded PCM SHA-256 values and byte counts match exactly in [lossless verification](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/capture-shared-5min-lossless-verification.json). The original 57.6 MB WAV remains outside the Git worktree; the 15.97 MB FLAC is the downloadable repository artifact.

Spectrum windows in the initial capture show four distinct 1-second chord phrases with expected note-related peaks. Stereo correlation was 0.79 in the 8-second PCM16 capture and 0.78 over five minutes; the channels are not identical. The data demonstrates generated, changing stereo audio but is not a subjective listening assessment or sample-exact comparison against an independent render. See the [SYN-PHY-001 implementation and trial index](../../specimens/synth/SYN-PHY-001-pm-uac/README.md), [12-second float WAV](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/capture-initial-shared.wav), [8-second PCM16 WAV](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/capture-short-shared-pcm16.wav), [5-minute lossless FLAC](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/syn-phy-001-shared-five-minute.flac), its [WASAPI receipt](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/capture-shared-5min.receipt.json) and [analysis](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/capture-shared-5min-analysis.json).

## USB-DSP-PHY-UAC-EXCLUSIVE-001 — direct exclusive capture and endpoint invalidation

**Class:** PHYSICAL-REPRODUCED. **Status:** r1 `WasapiCapture` exclusive path failed to initialize; r3 direct `IAudioClient` exclusive capture initialized and produced audio. Older pre-reflash r3 work included an endpoint invalidation. The post-reflash r3 endpoint remained present through 13 short restarts and two completed five-minute captures; both long captures reported device-position gaps without WASAPI discontinuity flags. Long-run sample-position continuity is **FAIL (evidence-scoped)**. **Date:** 2026-11-28.

Windows reports a 10 ms default and 3 ms minimum device period. The endpoint's `IsFormatSupported` query reports 48 kHz stereo PCM16 and WAVEFORMATEXTENSIBLE PCM16 supported in exclusive mode, while 48 kHz float32 is not. The earlier NAudio `WasapiCapture` path returned HRESULT `0x80070057` before callbacks at 10 ms and 3 ms. The direct `AudioClient`/`IAudioClient` path initializes from an STA thread. On the current post-reflash app, 10 independent two-second captures before sustained testing and three more after two five-minute captures all returned 96,000 frames with zero WASAPI silent/discontinuity/timestamp flags, device-position gaps or event timeouts. Two 300-second captures then completed: the first recorded 30,001 packets/14,400,480 frames with two 480-frame device-position gaps; the repeat recorded 29,997 packets/14,398,560 frames with one 2,880-frame gap. Both had zero silent packets, WASAPI discontinuity/timestamp flags and event timeouts. The gap sizes and occurrence times differed; whether the counter reflects lost device samples or clock/host accounting remains unresolved. Sustained sample-position continuity is therefore **FAIL (evidence-scoped)**, despite successful capture completion. The `303A:8051` endpoint remained enumerated afterward. See the [first post-reflash 300-second archive and manifest](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/arcing-toaster-r3-post-reflash-exclusive-5min-manifest.json), [repeat archive and manifest](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/arcing-toaster-r3-post-reflash-exclusive-5min-repeat-manifest.json), [10-trial restart batch](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/arcing-toaster-r3-post-reflash-restart-batch-2026-11-28.json), [post-sustained restart batch](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/arcing-toaster-r3-post-sustained-restart-batch-2026-11-28.json), and the [pre-reflash exclusive manifest](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/exclusive-direct-capture-manifest-r3.json).

## USB-DSP-PHY-UAC-R3-POSTFLASH-001 — current r3 reflash and physical trials

**Class:** PHYSICAL-REPRODUCED. **Status:** App-only reflash and Windows UAC enumeration PASS; 13 short exclusive restarts PASS; shared captures complete with PCM16 full-scale observations; two five-minute exclusive runs have recurring device-position gaps. **Date:** 2026-11-28.

After owner-directed replug, the mission board appeared in ROM as `303A:0009` on COM25. Read-only inspection confirmed ESP32-S3 rev 0.2, 4 MiB XMC flash, 2 MiB PSRAM and the expected `USB_PHY_SEL=1`; no eFuse was written during this reflash. The installed 3 KiB partition-table hash matched the r3 artifact. A read-only app check did not match r3, so the verified 231,376-byte r3 app (`58af75589c8ecd52ce49290006122030d4ebf1e3072cf0af528f170bab25b14c`) was written only at `0x10000`. esptool reported “Hash of data verified”; its close/reset operations emitted pySerial errors as the USB-OTG device detached, after which Windows enumerated `303A:8051` and **Microphone (Audio control)**. The [sanitized physical receipt](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/physical-receipt-r3-post-reflash.json) omits unique hardware identifiers.

The 10-trial restart batch and three post-sustained reopens each used a separate recorder process, WASAPI exclusive, direct `IAudioClient`, WAVEFORMATEXTENSIBLE PCM16, stereo 48 kHz, 10 ms period and two-second duration. All 13 returned exactly 96,000 frames / 200 packets, zero silent/discontinuity/timestamp-error/device-position-gap/event-timeout counters, finite non-silent stereo and no full-scale samples. The first short trial and the remaining nine produced two deterministic file hashes, reflecting capture phase in the autonomous sequence.

Two shared-mode 16-second captures completed with no recorder error. The 32-bit float mix WAV peaked at 1.124/1.122; the shared PCM16 WAV peaked at 1.0/1.0 with 17 samples at or above 0.999. Direct-exclusive PCM16 peaked at 0.839966/0.839966 with no clipped samples. Windows shared-path gain/processing was not isolated, so full-scale shared PCM16 samples are host-path observations rather than proof of synth-output clipping. Shared receipts have no device-side discontinuity counter.

The two new sustained exclusive runs completed with finite stereo PCM16. They recorded respectively 14,400,480 frames/300.01 s and 14,398,560 frames/299.97 s. WASAPI reported zero silent packets, discontinuity flags, timestamp errors and event timeouts. Its device-position counter nevertheless jumped twice by 480 frames in the first run and once by 2,880 frames in the repeat. The first and repeat gap timings/sizes differ. Preserve this as an evidence-scoped sustained continuity failure; run further clock/host instrumentation before claiming dropout-free audio. Both lossless WAV archives, independent analyses, exact hashes and receipts are in the linked manifests.

After the owner reported reconnecting and booting the board, PnP again showed the capture-only `303A:8051` composite device with the **Microphone (Audio control)** endpoint. A new two-second exclusive direct-client capture returned 96,000 frames / 200 packets, with zero silent packets, discontinuity flags, timestamp errors, device-position gaps or event timeouts. Independent PCM analysis found finite stereo, no clipped samples, 4,991 zero-valued frames and a longest zero run of 39.146 ms; the content-level zeros are preserved without claiming they are transport dropouts. This is the 14th clean short restart capture after r3 reflash. See the [reconnect receipt](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/physical-receipt-r3-owner-reconnect-2026-11-28.json), [raw WAV](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/arcing-toaster-r3-reconnect-2s-exclusive-2026-11-28.wav), [capture receipt](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/arcing-toaster-r3-reconnect-2s-exclusive-2026-11-28.receipt.json), and [analysis](../../specimens/synth/SYN-PHY-001-pm-uac/evidence/arcing-toaster-r3-reconnect-2s-exclusive-2026-11-28-analysis.json). The long-run device-position gaps remain unexplained.

## USB-DSP-PHY-SYNTH-001 — sustainable observed synthesis workload

**Class:** PHYSICAL-REPRODUCED. **Status:** five-minute shared host capture completion PASS; dropout-free continuity INCONCLUSIVE; capacity limit NOT-RUN. **Date:** 2026-11-28.

The image generates eight simultaneous phase-modulation voices with four repeating chord/timbre sections, sine-table interpolation, 50 ms note attack/release, per-voice stereo panning and conservative bounded output. The 5-minute capture contains non-silent stereo content, under 0.235 full-scale peak per channel and no clipping. The analyzer found no extended zero or repeated-sample span, but short zero/repeated runs were not classified and are not a calibrated dropout measure. The receipt has no host discontinuity count; the app's callback count, maximum execution cycles/us and late-block counters were not retrieved. Dropout-free continuity is therefore INCONCLUSIVE. The app is configured 240 MHz, synthesis task CPU1 and TinyUSB task CPU0. The host recording establishes this exact workload was captured for five minutes; it does not measure the processing-time distribution or establish the maximum number of voices.

No built-in user control, preset selector, USB MIDI, host-input playback, effects processor or independently rendered golden sample is present. The exclusive result and missing callback telemetry constrain further capacity claims. ROM download recovery is now physically verified; original full-flash restoration and device-side callback telemetry remain outstanding.

## Decision notes for the parallel populations

- **Issue #24 / FX:** the target harness measured biquad DF2 AES3 at 37 µs median versus 69 µs scalar over the matched 512-frame target workload, and unrolled 64-tap FIR at 675 µs versus 1,134 µs scalar. Keep both optimizations as candidates only; these were isolated from UAC and do not establish FX deadline headroom. The 8,192-element PSRAM dot product took 4,404 µs versus 274 µs internal; do not put real-time hot state in PSRAM without a workload-specific physical A/B.
- **Issue #25 / synth:** phase-modulation table measured 772 µs versus 862 µs direct over 512 frames; the target float oscillator was twice as fast as the Q15 variant at 32 samples in this harness. The earlier 8-voice phase-modulation instrument uses the table and float accumulation. R3's industrial score starts reliably across 13 short exclusive reopens, but its two five-minute captures both reported device-position gaps. Treat the r3 result as demonstrated short/medium-duration output, not a dropout-free five-minute capacity claim; collect device callback and clock telemetry before recommending larger populations.

## Reproduction

- DSP target build/run and parser instructions: [DSP-PHY-001 README](../../specimens/dsp/DSP-PHY-001/README.md).
- UAC build and class-driver capture: [SYN-PHY-001 README](../../specimens/synth/SYN-PHY-001-pm-uac/README.md).
- Build the host tool: `dotnet restore --locked-mode; dotnet build --no-restore -c Release` in `tools/usb_audio_capture`.
- Enumerate explicitly with `UsbAudioCapture.exe --list`; probe only the named recording endpoint with `--probe --device "Microphone (Audio control)"`; capture through shared WASAPI with `--mode shared --format pcm16 --seconds 300`.
- Analyze a WAV with the pinned NumPy requirements and `tools/usb_audio_capture/analyze_capture.py`.

The current installed UAC image is `SYN-PHY-001` r3 (`58af75589c8ecd52ce49290006122030d4ebf1e3072cf0af528f170bab25b14c`). Windows currently enumerates its `303A:8051` capture endpoint. ROM download mode and app-only installation were physically exercised after the one-way PHY eFuse selection; the private original flash image remains hash-verified outside Git but restoration remains NOT-RUN. All private flash/eFuse dumps and unnecessary unique hardware identifiers remain outside the repository.
