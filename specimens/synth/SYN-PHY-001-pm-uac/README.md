# SYN-PHY-001 — capture-only USB synthesizer variants

**Disposition:** r1, r2 and r3 are physically run capture-only instruments. On 2026-11-28, the allocated S3 was reidentified in ROM mode, the r3 application alone was reinstalled, and Windows enumerated the capture endpoint as `303A:8051`. Fourteen independent two-second exclusive restart captures passed (13 before and one after owner reconnect). Three five-minute exclusive captures completed; their device-position counters reported 2 gaps (480 frames each), 1 gap (2,880 frames), and 1 gap (480 frames), respectively; sustained exclusive continuity is **FAIL (evidence-scoped)** pending cause isolation. Two shared-mode captures completed without recorder errors; the shared PCM16 capture reached full scale in 17 samples and mix-format float peaked above unity, so shared-path scaling remains **INCONCLUSIVE**. The board is currently running r3 and the capture endpoint remains present. Draft/HOLD pending independent review.

This independent capture-only instrument occupies the synthesis/physical lane. It does not depend on TRN-01, edit PR #23, or replace the FX and synth population branches.

An optional shared-transport port is now available in PR #23: the original R1/R2/R3 renderers are exposed as independently buildable profiles on TRN-01. PR #28 pins that candidate as a submodule and rebuilds all three profiles in consumer CI; this does not replace the standalone SYN-PHY-001 firmware. See the [TRN-01 consumption record](../../../integrations/TRN-01-CONSUMPTION.md). The integrated profiles have not been physically qualified.

After the owner reported reconnecting and booting the board, one further five-minute exclusive run completed. It recorded a third device-position gap, one 480-frame jump at packet 9,453, despite zero WASAPI silent/discontinuity/timestamp flags and zero event timeouts. Independent analysis found finite, stereo, unclipped PCM at peak 0.83997 per channel. The 57.6 MB recording is retained as a ZIP whose member hash matches the source WAV. This reinforces the evidence-scoped sustained continuity failure; the gap cause remains unresolved. See the [third-run manifest](evidence/arcing-toaster-r3-reconnect-5min-exclusive-2026-11-28-manifest.json), [lossless archive](evidence/arcing-toaster-r3-reconnect-5min-exclusive-2026-11-28.zip), [capture receipt](evidence/arcing-toaster-r3-reconnect-5min-exclusive-2026-11-28.receipt.json), and [analysis](evidence/arcing-toaster-r3-reconnect-5min-exclusive-2026-11-28-analysis.json).

A later five-minute exclusive PCM16 capture used the corrected direct MTA WASAPI recorder from PR #28 source `e6af0a0e9e3dae131a68b920e48606b0d302b46b`. It recorded 14,401,440 frames over 300.03 seconds with zero WASAPI discontinuity/timestamp flags, device-position gaps/overlaps, buffer errors, event timeouts or host packet-service deadline misses. This was musical R3 output, so the frame-index/CRC oracle was not applicable: strict sample continuity is **NOT-RUN**, and this result does not erase or contradict the earlier position-gap observations. The current firmware image hash was not reread for this capture. See the [sanitized machine-readable record](evidence/physical/r3-corrected-recorder-exclusive-5min-20261128.json) and [Draft evidence release with the lossless FLAC](https://github.com/techrote/USBaudio-ESP32S3/releases/tag/untagged-5458f70d65298db8ac4f).

## Instrument

The 48 kHz engine renders eight simultaneous phase-modulation voices in a repeating four-chord score. The sections use different modulation ratios and depths; a 2,048-point sine table with linear interpolation, short 50 ms phrase attack/release ramps and per-voice stereo panning shape the output. The sum is bounded to ±0.55 before PCM16 conversion. The physical five-minute recording peaked at 0.228 L and 0.235 R (normalized), with 0.0584/0.0582 RMS and no full-scale clipping.

The autonomous score is deterministic after each stream starts. There is no note/control interface, preset selector, USB MIDI, host playback, or FX stage. Four repeating timbral sections are not user-selectable presets. No subjective listening assessment or independent sample-exact reference comparison was performed.

## R2 sound experiment — Fault Toaster

R2 is a separate, independently buildable sound revision. It retains the same capture-only stereo 48 kHz PCM16 USB profile and replaces the sustained chord pad with a short-note sequence over Cm(add9), Abmaj7, Fm9 and G7(b9). A quiet sub-bass drone supports the harmony; semitone error chirps resolve into each chord, with small metallic partials and brief quantized glitch bursts for the appliance-fault character. Output is bounded before PCM16 conversion. The sequence loops every eight seconds and starts when a normal Windows recording stream opens.

- Source: [firmware-r2](firmware-r2/); exact source hashes and effective configuration: [r2 source manifest](evidence/source-manifest-r2.json).
- Build: ESP-IDF 5.5.6, Xtensa GCC 14.2.0, O3; application binary **230,112 bytes**, with 78% of the 1 MiB app partition free.
- Flash bundle: [r2 ZIP](artifacts/syn-phy-001-uac-r2-fault-toaster.zip), [image and flash files](artifacts/syn-phy-001-uac-r2-fault-toaster/), [artifact manifest](artifacts/syn-phy-001-uac-r2-fault-toaster/artifact-manifest.json). Application SHA-256: `85eb6ead42e1caff531d643304d06cc92afa41e46e91961d9deb9fd2b8760b75`.
- Build receipt: [r2 build and gate status](evidence/r2-build-receipt.json).
- Physical qualification: r2 flash read-back and Windows UAC enumeration **PASS**. The USB product string is “SYN-PHY-001 Fault Toaster r2”; Windows exposes the ordinary **Microphone (Audio control)** capture endpoint. One 16.01-second sample and three repeated two-second start/stop captures returned valid stereo PCM16 WAVs without recorder errors. Analysis of the 16-second sample found finite, non-silent, unclipped audio.
- Five-minute shared trial: **PASS for capture completion**, not a guaranteed dropout-free stream. The host recorded 300.07 s and 14,401,440 stereo PCM16 frames; peak was 0.3414/0.3459, RMS 0.05393/0.05377, with zero full-scale clipped samples. Analysis found 2,809 all-zero frames (longest run 0.229 ms) and 181,791 adjacent repeated frames (longest run 0.229 ms). These short runs are not classified as USB dropouts; the WASAPI receipt has no device-side discontinuity counter, so continuity is **INCONCLUSIVE**.
- Audition: [16-second physical WAV](evidence/fault-toaster-r2-shared-16s.wav), [16-second analysis](evidence/fault-toaster-r2-shared-16s-analysis.json), and [five-minute lossless FLAC](evidence/fault-toaster-r2-shared-five-minute.flac). The FLAC decodes bit-exactly to the raw PCM retained outside Git; see [round-trip verification](evidence/fault-toaster-r2-shared-5min-lossless-verification.json), [capture manifest](evidence/capture-manifest.json), and [sanitized physical receipt](evidence/physical-receipt-r2.json).

Build r2 from the repository root using the same ESP-IDF PowerShell environment shown below, substituting `firmware-r2` for `firmware` in the `idf.py` commands. `sdkconfig.reference` preserves the exact generated configuration used for the packaged image.

## R3 sound experiment — Arcing Toaster in the Bath

R3 is a third, independent sound revision. It replaces the restrained plucked r2 phrase with a 195 BPM four-on-the-floor industrial sequence: hard-swept kicks, occasional sixteenth-note pickup kicks, snare and offbeat noise hats, stacked detuned saw bass, electrical arc bursts, and a short alarm that resolves its flat ninth into each minor-key bar. The loop moves through F minor, D-flat, E-flat and C7 flat-nine. A deliberately driven hard clip followed by six-bit amplitude quantization supplies the krach/zaag edge; the chord movement and resolving alarm keep a tonal thread through the distortion. USB remains capture-only stereo PCM16 at 48 kHz, with no host playback, MIDI, controls or effects stage.

- Source: [firmware-r3](firmware-r3/), independent of r1 and r2; exact source and configuration hashes are in the [r3 source manifest](evidence/source-manifest-r3.json).
- Build: ESP-IDF 5.5.6, Xtensa GCC 14.2.0, O3; application binary **231,376 bytes**, with 78% of the 1 MiB app partition free. Clean build: [log](evidence/build-uac-idf556-r3.log), [size report](evidence/size-uac-idf556-r3.log), [validated image info](evidence/image-info-uac-r3.log).
- Flash bundle: [r3 ZIP](artifacts/syn-phy-001-uac-r3-arcing-toaster.zip), [image and flash files](artifacts/syn-phy-001-uac-r3-arcing-toaster/), and [artifact manifest](artifacts/syn-phy-001-uac-r3-arcing-toaster/artifact-manifest.json). Application SHA-256: 58af75589c8ecd52ce49290006122030d4ebf1e3072cf0af528f170bab25b14c.

- Current physical installation (2026-11-28): read-only identification found the allocated ESP32-S3 in ROM mode on COM25, with revision 0.2, 4 MiB XMC flash and 2 MiB PSRAM. The existing partition table matched the r3 artifact; only the application at `0x10000` was rewritten. esptool reported “Hash of data verified”; after a deliberate watchdog reset, Windows enumerated the r3 device as `303A:8051` with **Microphone (Audio control)**. The bootloader and partition table were preserved; no eFuse was written. See the [post-reflash physical receipt](evidence/physical-receipt-r3-post-reflash.json).
- Restart qualification: [10 independent exclusive restart trials](evidence/arcing-toaster-r3-post-reflash-restart-batch-2026-11-28.json) passed before sustained runs, and [three more](evidence/arcing-toaster-r3-post-sustained-restart-batch-2026-11-28.json) passed after them. Each trial was a new capture process and returned 96,000 frames / 200 packets over 2.00 s, with zero silent packets, discontinuities, timestamp errors, device-position gaps, event timeouts or clipped samples. Per-trial WAVs, receipts and independent analyses are beside the manifests.
- After the owner reported reconnecting and booting the board, Windows again showed the `303A:8051` composite device and **Microphone (Audio control)**. A fresh independent two-second direct-exclusive capture returned 96,000 frames / 200 packets with zero WASAPI silent packets, discontinuities, timestamp errors, device-position gaps or event timeouts; the WAV was finite stereo and unclipped. This is one additional short trial after the earlier 13. Its analysis also records 4,991 zero-valued PCM frames, including a 39.146 ms longest run; these are retained as content-level observations and are not classified as transport dropouts. See the [reconnect receipt](evidence/physical-receipt-r3-owner-reconnect-2026-11-28.json), [WAV](evidence/arcing-toaster-r3-reconnect-2s-exclusive-2026-11-28.wav), [capture receipt](evidence/arcing-toaster-r3-reconnect-2s-exclusive-2026-11-28.receipt.json), and [analysis](evidence/arcing-toaster-r3-reconnect-2s-exclusive-2026-11-28-analysis.json).
- Shared-mode qualification: [two 16-second captures](evidence/arcing-toaster-r3-post-reflash-shared-captures-2026-11-28.json) completed without recorder errors. The shared mix-format float WAV peaked at 1.124/1.122; the requested shared PCM16 WAV reached full scale in 17 samples. The device-side shared discontinuity counter is unavailable, and Windows shared-path processing was not isolated. Direct-exclusive PCM16 restart captures peaked at 0.839966/0.839966 without clipping.
- Sustained exclusive qualification: a [300.01-second capture](evidence/arcing-toaster-r3-post-reflash-exclusive-5min-manifest.json) recorded 30,001 packets / 14,400,480 frames, with zero silent packets, discontinuity flags, timestamp errors or event timeouts, but two device-position gaps of 480 frames each. A same-configuration [300-second repeat](evidence/arcing-toaster-r3-post-reflash-exclusive-5min-repeat-manifest.json) recorded 29,997 packets / 14,398,560 frames, with zero host flags/timeouts and one 2,880-frame device-position gap. The lossless recordings, receipts and independent analyses are preserved in the linked archives. Treat long-run continuity as **FAIL (evidence-scoped)** until the device-position gaps are explained; no WASAPI dropout flag accompanied them.
- Earlier r3 captures and the prior direct-exclusive manifest remain preserved as historical evidence. Current board state and post-reflash tests are recorded separately so the older endpoint invalidation does not obscure the present enumeration.
- Build and image receipt: [r3 build receipt](evidence/r3-build-receipt.json). R3 MIDI and subjective listening evaluation are **NOT-RUN**. The original r2 firmware and physical recordings remain independently available.

### R3 deterministic continuity profile (experimental)

An opt-in `CONFIG_SYN_R3_DIAGNOSTIC_SEQUENCE=y` profile is defined in [Kconfig.projbuild](firmware-r3/main/Kconfig.projbuild) and [sdkconfig.diagnostic.defaults](firmware-r3/sdkconfig.diagnostic.defaults). It replaces only the musical capture renderer with a stereo PCM16 24-bit frame counter plus CRC-8; descriptors and the pinned Espressif UAC callback transport remain unchanged. The resulting full-range sequence must not be monitored audibly. The diagnostic image passed hosted target build and ELF checks in [run 46155420369](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46155420369), app SHA-256 `f554964c9f26b89aec1aeffbeda45bddf6348bfc3b5d3a56114d8112ea8971a1` (222,224 bytes), with a [hosted build receipt](evidence/r3-diagnostic-sequence-hosted-build-20261128.json). Physical sequence capture remains **NOT-RUN** pending positive ROM-mode mapping of the capture-only board; the default R3 musical build remains unchanged.

The Windows [capture utility](../../tools/usb_audio_capture/README.md) now has an opt-in sequence oracle and a strict continuity disposition. Its offline self-check injects one missing frame, a duplicate, a reorder, corruption, a channel swap and a truncated stereo frame. These are HOST tests; they do not establish the firmware image's physical continuity.

### Corrected-recorder thirty-minute capture

On 2026-11-28 the corrected direct-client exclusive recorder captured the Windows `Microphone (Audio control)` endpoint (`303A:8051`) for 1,800 seconds at PCM16 stereo/48 kHz with a requested 10 ms period. It recorded 86,406,720 frames in 1,800.14 seconds of WAV content. The host receipt reported no WASAPI discontinuity/timestamp flags, device-position gaps/overlaps, buffer errors, event timeouts or host-service deadline misses. The recorder's result is **RECORDING PASS; SOURCE CONTINUITY INCONCLUSIVE**: the musical R3 renderer was active, not the diagnostic frame-index/CRC profile. QPC packet timing is host event timing only. The lossless FLAC decodes byte-for-byte to the raw PCM; zero runs are unclassified musical content and are not treated as dropouts. The installed image hash was not reread.

See the [sanitized physical receipt](evidence/physical/r3-corrected-recorder-exclusive-30min-20261128.json), [lossless FLAC](https://github.com/techrote/USBaudio-ESP32S3/releases/download/untagged-5458f70d65298db8ac4f/r3-corrected-recorder-exclusive-30min.flac), [direct WASAPI receipt](https://github.com/techrote/USBaudio-ESP32S3/releases/download/untagged-5458f70d65298db8ac4f/r3-corrected-recorder-exclusive-30min.receipt.json), and [waveform analysis](https://github.com/techrote/USBaudio-ESP32S3/releases/download/untagged-5458f70d65298db8ac4f/r3-corrected-recorder-exclusive-30min.analysis.json). The earlier three five-minute position-gap results remain unresolved; this recording does not substitute for the sequence-oracle run.
## USB profile and implementation

| Property | Configured profile |
| --- | --- |
| Transport | Native USB full-speed, USB Audio Class 2.0 capture only |
| Direction | Device to host recording endpoint; no host PCM playback endpoint |
| Format | Stereo PCM16, 48 kHz; one isochronous asynchronous IN endpoint `0x81` |
| Endpoint maximum packet | 196 bytes, 1 ms service interval |
| Streaming interfaces | AudioControl plus capture streaming; alt 0 idle, alt 1 active |
| Other functions | No MIDI, HID, vendor, feedback or playback endpoint in descriptors |
| DSP/core layout | UAC TinyUSB task on CPU0; synthesis callback task on CPU1 |
| Clock | 240 MHz configured; measured on this board in DSP-PHY-001 |

The pinned Espressif UAC adapter is `usb_device_uac` 1.3.2 (source commit `58c2f852125cb1606c2137fc9b697efc3ce1c3d0`), TinyUSB 0.19.0~3 (`ab4a1817907ed865b10a712b5e03e5e0a9902df5`) and `cmake_utilities` 1.4.1. Exact component versions and package hashes are in [dependencies.lock](firmware/dependencies.lock). The registry UAC adapter compiles dormant speaker helper references even when speaker channels are zero; TinyUSB compile-time EP_OUT/feedback helpers are enabled for this adapter, but the actual descriptor contains no host OUT or feedback endpoint and `output_cb` is null. That library detail is not an advertised playback function.

The UAC callback generates 480 frames (10 ms of audio) per request into the component's buffer. TinyUSB services USB packets on CPU0. The application stores max callback cycles/us, late-block count and buffer errors in RAM, but this first UAC-only image has no USB diagnostic interface or deferred console retrieval. These device-side counters were therefore not read during the 5-minute run. The host recorder's WASAPI `DataAvailable` count is a Windows callback count and must not be misreported as the device DSP callback count.

## Build and exact image

- ESP-IDF **5.5.6**, Xtensa GCC **14.2.0** (`esp-14.2.0_20260121`).
- Target profile: identified ESP32-S3, 4 MiB quad flash and 2 MiB quad PSRAM configuration; configured CPU 240 MHz.
- App image size: **229,312 bytes**; app partition 78% free.
- Image: [syn_phy_001_capture.bin](artifacts/syn-phy-001-uac-r1/syn_phy_001_capture.bin), SHA-256 `a119d723aa9a879b30964af00a55c11ed30bd23e90f1c5f1d472b7c2a32eb443`.
- Complete [flash bundle ZIP](artifacts/syn-phy-001-uac-r1.zip), [bootloader/partition table](artifacts/syn-phy-001-uac-r1/) and [artifact manifest](artifacts/syn-phy-001-uac-r1/artifact-manifest.json).
- Source and artifact hashes: [source manifest](evidence/source-manifest.json), [artifact manifest](artifacts/syn-phy-001-uac-r1/artifact-manifest.json), [effective sdkconfig](evidence/sdkconfig-effective).
- [Shared/exclusive capture inventory](evidence/capture-manifest.json) and [public hardware/recovery receipt](evidence/hardware-receipt.json).
- [ROM recovery evidence](evidence/rom-recovery-2026-11-28.json) and [post-recovery 5-second capture](evidence/capture-rom-recovery-2026-11-28.wav), with its [receipt](evidence/capture-rom-recovery-2026-11-28.receipt.json) and [analysis](evidence/capture-rom-recovery-2026-11-28-analysis.json).
- Build receipt: [successful IDF 5.5.6 build](evidence/build-uac-idf556-r5.log), [size report](evidence/size-uac-idf556-r1.log), [image validation](evidence/image-info-uac-r1.log).

From an ESP-IDF PowerShell environment at repository root:

```powershell
$env:IDF_PATH = 'C:\Espressif\frameworks\esp-idf-v5.5.6'
$env:IDF_TOOLS_PATH = 'C:\Espressif'
$env:IDF_PYTHON_ENV_PATH = 'C:\Espressif\python_env\idf5.5_py3.12_env'
. "$env:IDF_PATH\export.ps1"
idf.py -C specimens/synth/SYN-PHY-001-pm-uac/firmware set-target esp32s3
idf.py -C specimens/synth/SYN-PHY-001-pm-uac/firmware build
idf.py -C specimens/synth/SYN-PHY-001-pm-uac/firmware size
```

The generated full `sdkconfig` and managed components are local build products and ignored; the tracked defaults and lock reproduce the pinned component graph. IDF's size report shows 16,384/16,384 bytes of IRAM in the configured image. Additional IRAM-resident code may require code/memory rebalancing. The 78% app-partition remainder is flash space, not execution or SRAM headroom.

The flashed image was built for `USB_PHY_SEL=1` on the dedicated board. The user authorized this one-time eFuse change after the original-flash backup and DSP benchmark; only that bit changed, as recorded in [efuse-delta.json](../../dsp/DSP-PHY-001/evidence/efuse-delta.json). eFuses are one-time programmable; rewriting flash does not undo the PHY routing. See the pinned [ESP-IDF USB-OTG console guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/usb-otg-console.html) and [eFuse manager](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-reference/system/efuse.html).

## Windows physical qualification

On Windows 11 Pro build 26300, the board enumerated as USB VID:PID 303A:8051 under the same private parent identity recorded before flashing. The installed Windows USB Audio class driver created the active capture endpoint **Microphone (Audio control)**. The endpoint PnP parent was checked against the allocated device; no unique USB serial or MAC is published. No Windows driver was installed and the system default audio device was not changed.

An independent [WASAPI endpoint recorder](../../../tools/usb_audio_capture/README.md) selected that exact active friendly name and captured the generated signal through shared WASAPI. The endpoint's shared mix format is WAVEFORMATEXTENSIBLE stereo IEEE-float32 at 48 kHz. A second capture requested stereo PCM16 through the Windows shared audio engine. Physical evidence:

| Trial | Result |
| --- | --- |
| Shared float WAV | 12.02 s from a 12 s request; 1,202 host data events; stereo, finite, no clip; peak 0.212/0.214; RMS 0.0582/0.0576. [WAV](evidence/capture-initial-shared.wav), [receipt](evidence/capture-initial-shared.receipt.json), [analysis](evidence/capture-initial-shared-analysis.json) |
| Shared PCM16 WAV | 8.01 s from an 8 s request; 801 host data events; 384,480 frames; peak 0.211/0.211; RMS 0.0575/0.0577; no clip. [WAV](evidence/capture-short-shared-pcm16.wav), [receipt](evidence/capture-short-shared-pcm16.receipt.json), [analysis](evidence/capture-short-shared-pcm16-analysis.json) |
| Repeated stream start/stop | Three separate 2 s captures, each stopped and reopened: 201 / 200 / 201 host data events; all returned nonempty WAVs without API error. [Receipts](evidence/) and `restart-trial-1.wav` through `restart-trial-3.wav`. |
| Five-minute shared capture | 300.058 s host time; 30,003 WASAPI data events; 14,401,440 frames at 48 kHz stereo PCM16 (300.03 s); 57,605,760 PCM bytes; peak 0.2283/0.2347; RMS 0.05840/0.05823; no clipping or recorder error. The compressed [FLAC](evidence/syn-phy-001-shared-five-minute.flac) decodes bit-exactly to the WAV PCM payload, verified by [SHA-256 receipt](evidence/capture-shared-5min-lossless-verification.json). Whole-file metrics are in [analysis](evidence/capture-shared-5min-analysis.json) and the [capture receipt](evidence/capture-shared-5min.receipt.json). |

The five-minute capture contained 672 all-zero frames over 14,401,440 (354 short runs; longest 0.208 ms) and 3,103 adjacent repeated frames (2,665 runs; longest 0.188 ms). There were no extended zero/repeat spans. The short runs are consistent with the deliberate score attack and PCM quantization, but they are not a calibrated USB-dropout marker and were not individually classified. The recorder receipt has no device discontinuity count, and the instrument's callback deadline counters remained unread. Therefore dropout-free audio continuity is **INCONCLUSIVE**, even though the five-minute WASAPI capture completed without a host API error. Media duration exceeded the requested five minutes by 30 ms, which reflects host capture start/stop buffering; end-to-end instrument latency was not measured. Four one-second score sections have distinct note-related spectral peaks in the first physical capture. Stereo correlation was 0.78–0.79, confirming nonidentical channels. No independent sample-exact reference or subjective listening evaluation was performed.

### Exclusive mode

The Windows endpoint mix and exact-format probe is recorded in [wasapi-endpoint-probe.json](evidence/wasapi-endpoint-probe.json): 10 ms default period, 3 ms minimum period; PCM16 and WAVEFORMATEXTENSIBLE PCM16 report exclusive-format support, while float32 does not. The original `WasapiCapture` utility returned `0x80070057` at both 10 ms and 3 ms; see [the failed receipts](evidence/). The lower-level `AudioClient`/`IAudioClient` path initialized and captured from an STA thread. Microsoft's [IAudioClient::Initialize documentation](https://learn.microsoft.com/windows/win32/api/audioclient/nf-audioclient-iaudioclient-initialize) recommends STA for first use of this interface on Windows 8 and later; the reason the earlier path failed was not separately isolated.

Direct exclusive capture is physically demonstrated. The earlier 240.15-second `AUDCLNT_E_DEVICE_INVALIDATED` trial is retained in the [pre-reflash manifest](evidence/exclusive-direct-capture-manifest-r3.json). After the current app-only reflash, 13 independent two-second restart captures passed; one more passed after owner reconnect. Three 300-second exclusive runs reported device-position gaps: two 480-frame gaps, then one 2,880-frame gap, then one 480-frame gap after reconnect. All three runs had zero WASAPI silent, discontinuity or timestamp flags and zero event timeouts. See the [third-run manifest](evidence/arcing-toaster-r3-reconnect-5min-exclusive-2026-11-28-manifest.json). This makes sustained sample-position continuity **FAIL (evidence-scoped)**, while the precise cause—device clock tracking, host scheduling, or audio-engine behavior—remains unresolved. The current endpoint remained enumerated after all runs. See the [post-reflash long-run manifests](evidence/arcing-toaster-r3-post-reflash-exclusive-5min-manifest.json) and [repeat](evidence/arcing-toaster-r3-post-reflash-exclusive-5min-repeat-manifest.json).

## Reproducible capture

Build the utility from `tools/usb_audio_capture` with .NET 8:

```powershell
dotnet restore --locked-mode
dotnet build --no-restore -c Release
.\bin\Release\net8.0-windows\UsbAudioCapture.exe --list
.\bin\Release\net8.0-windows\UsbAudioCapture.exe --probe --device "Microphone (Audio control)"
.\bin\Release\net8.0-windows\UsbAudioCapture.exe --device "Microphone (Audio control)" --mode shared --format pcm16 --seconds 300 --output .\capture.wav
```

The utility writes a WAV and a JSON receipt next to it, uses an exact unique active friendly-name match, and does not change the host default. For the five-minute capture analysis, install `tools/usb_audio_capture/requirements.txt` into a Python 3 environment and run `analyze_capture.py capture.wav --expected-seconds 300 --output analysis.json`.

To audition with an ordinary Windows recording app or DAW, select the **Microphone (Audio control)** capture input, set 48 kHz stereo where the application permits, and record. The instrument starts its deterministic chord score when the stream opens. No custom plug-in or driver is required. This behavior was qualified through the independent WASAPI utility; an ordinary DAW recording was not separately tested.

## Recovery and current board state

The last positively associated specimen state in the historical reflash receipt is SYN-PHY-001 r3 Arcing Toaster in the Bath, application SHA-256 `58af75589c8ecd52ce49290006122030d4ebf1e3072cf0af528f170bab25b14c`. The application at `0x10000` was the only flash region updated; the matching partition table and existing bootloader remain installed. esptool's write verification passed, and Windows enumerated `303A:8051` with **Microphone (Audio control)** after the deliberate watchdog reset. The endpoint remained present after 14 short exclusive reopens, two shared captures and three five-minute exclusive captures. See the [post-reflash physical receipt](evidence/physical-receipt-r3-post-reflash.json). The private, hash-verified 4 MiB original flash backup remains outside Git; restoration has not been physically exercised.

The 2026-11-28 30-minute capture selected `303A:8051` by Windows endpoint, but did not reread the installed firmware hash. In the latest PnP inventory, `303A:8001` playback/capture is present with separate `303A:1001` Serial/JTAG on COM23; `303A:8051` is absent. An earlier cable removal made COM23 disappear while `303A:8051` remained, which did not map the audio endpoint to a PCB. Read-only esptool probes on CH340 COM21 and COM24 identified ESP8266 chips, not ESP32-S3 targets. The physical board mapping remains unresolved; see the [current Windows inventory receipt](evidence/physical/current-windows-device-inventory-20261128.json). Do not infer either audio board's PCB identity from COM numbers alone.

ROM recovery was physically verified on 2026-11-28 after the one-way `USB_PHY_SEL` selection. The owner confirmed the board that changed from UAC to boot mode was the allocated specimen. BOOT/RESET produced the ESP32-S3 USB-OTG ROM downloader, and read-only flash identification confirmed the expected 4 MiB XMC flash. The board was reidentified after enumeration changed; the Windows port number was transient and must not be assumed. The bundled SYN-PHY-001 bootloader, partition table and application were then written with esptool's no-stub path and each image passed read-back hash verification. esptool's final watchdog-reset request returned a serial-port error as the device disappeared while returning to UAC; Windows then showed the recording endpoint again at the prior physical USB location. A fresh 5-second shared-mode capture and analysis verified active stereo audio after recovery. See the [sanitized recovery receipt](evidence/rom-recovery-2026-11-28.json). The private original flash-image restore remains untested. Restoring that image does not restore the eFuse value. Secure boot, flash encryption, USB disable and ROM recovery fuses remain unchanged.

After the owner again confirmed the ROM-mode device was the allocated board, read-only identification returned ESP32-S3 revision 0.2, 4 MiB XMC flash and 2 MiB PSRAM. On the same date the r2 bootloader, partition table and application were written with esptool 4.14.0 no-stub mode; all three read-back hashes passed. As in the r1 recovery, the final watchdog-reset request returned a pySerial error when USB detached. Windows then enumerated the same specimen as UAC2 at VID:PID 303A:8051, and the **Fault Toaster r2** product string and shared capture endpoint were present. The [r2 physical receipt](evidence/physical-receipt-r2.json) and four physical captures document the result. No eFuse or security settings were changed during this reflash.

After physically confirming the newly enumerated ROM port, the original full-flash image can be written back from the configured ESP-IDF Python environment. Substitute the reidentified port and the path from the private backup receipt:

```powershell
$romPort = 'COMxx'
$backup = '<private original 4 MiB flash image>'
python -m esptool --chip esp32s3 --port $romPort write_flash --flash_mode keep --flash_freq keep --flash_size keep --verify 0x0 $backup
```

This restore command has not been physically exercised. Read-back verification runs during flashing, but restoring this image leaves `USB_PHY_SEL=1` in effect.
The historical r3 **Microphone (Audio control)** endpoint was `303A:8051`; it did not expose its ROM COM port while UAC was active. The latest Windows snapshot instead shows `303A:8001` playback/capture plus the separate COM23 `303A:1001` Serial/JTAG device, with no `303A:8051`. A prior unplug observation removed COM23 but left `303A:8051` present, so the unplug did not identify which physical SuperMini was Board A or Board B. To return a positively identified specimen to ROM download mode, hold BOOT, tap RESET, release RESET, then release BOOT. Reidentify that specimen and its current COM number before flashing; COM25 was only the port observed during the historical install.
