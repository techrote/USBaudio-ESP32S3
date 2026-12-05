# UTL-01 — Indexed USB audio sequence signal

**Status:** The immutable evidence snapshot used here is PR #75 head `afca8cacdade46f05e5607e9b9b59bf9499d90f7` against `main` `97c9d036da506c86df4f71d4beca2a2802865cba`. The host identity implementation source is `76c8bbc9d5210032a807a1a58c2953fc5dcfe5d3`; branch commits after that source update merge main and update evidence/docs. It joins the selected WASAPI capture and playback endpoint ContainerIds to the exact selected HID path's PnP ContainerId; friendly names do not establish identity. Local Windows offline tests passed **68/68** on the implementation source. The pinned PortAudio and ctypes ABI smoke passes on 64-bit Windows and explicitly does not open an audio stream or HID interface. Hosted checks at the evidence head passed **8/8**: UTL [run 47473146465](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473146465) (6/6) and RAG [run 47473146459](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473146459) (2/2). Target artifact [15911669921](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473146465/artifacts/15911669921) is 1,991,254 bytes; GitHub archive SHA-256 `d990d0f61c7beb1841de2475701f95052a3403b204e1b22d463afe795925b3d2`. All six inner manifest entries were rehashed and passed. The 226,560-byte app SHA-256 is `7419a03c5dcffaf1ab7522bf7ba72f0305068c7d6225a57c50786b3734401fe2`. The [evidence index](../../../evidence/UTL-01/README.md) records the component hashes. Physical Windows qualification remains **NOT-RUN**: the actual COM/SetupAPI identity join, UAC enumeration, streaming, lifecycle and recovery have not been exercised against a board. Keep Draft/HOLD until those gates and independent review are satisfied.

UTL-01 is an issue #7 diagnostic specimen for repeatable Windows capture and USB audio continuity checks. It is deliberately fixed to an ESP32-S3 USB Audio Class 2.0 profile at 48 kHz, stereo, PCM16. The firmware emits a deterministic sequence on the device-to-host recording endpoint and checks frames received on the host-to-device playback endpoint. It has no analog codec, Wi-Fi, DAW plug-in, or proprietary Windows driver. An optional vendor HID interface reports read-only playback-callback counters for qualification; the standard UAC audio endpoints do not require HID or the host utility.

## Signal and oracle

Each stereo frame carries a 28-bit modulo sample index. The low 14 bits occupy the left sample; the high 14 bits occupy the right sample. Both lanes use canonical signed PCM ranges. The right lane maps its 14-bit alphabet to `[-8192,-1] ∪ [1,8192]`, reserving exact `(0,0)` for USB startup silence without losing sequence values or adding a DC component. The generated signal peaks at 8192 PCM16 counts (−12.04 dBFS). The counter wraps every 93 minutes 12.405 seconds at 48 kHz; modulo direction is ambiguous for a gap or reorder of 46 minutes 36.203 seconds or more.

The oracle accepts only exact `(0,0)` startup frames, for at most one second, before synchronization. It reports that prefill explicitly. Other invalid PCM before sync fails; any invalid codeword after sync fails. The minimum required frame count applies to decoded indexed frames. A fixed 256-frame recent-sequence window distinguishes recovered late arrivals from unresolved missing frames; older arrivals remain conservatively classified as errors. The tracker distinguishes missing, duplicated, reordered, invalid, and overlong-prefill frames. It establishes relative continuity from the first valid sample; it cannot prove the absolute first sample or locate whether a loss occurred in the device, bus, host mixer, PortAudio, or recorder.

## Build the firmware

The independently buildable firmware pins the ESP-IDF source commit `880a203ae603d08a94d06aa01e0d6761958e5e9e` (ESP-IDF 5.5.6), `espressif/usb_device_uac` 1.3.2, and `espressif/tinyusb` `0.19.0~3` in `firmware/dependencies.lock` and `firmware/main/idf_component.yml`.

The build script applies a small, hash-checked overlay to the pinned UAC component. It advances each stream generation exactly once per TinyUSB AudioStreaming `SET_INTERFACE` change, before component activation or task wake-up. The microphone task passes its captured generation lease into the application, which rejects an old lease before it can consume a new stream's pending sequence reset or advance counters. The component also drops a block if stop/restart occurs while the application callback is running. The application resets its diagnostic state on the callback-owning task before processing a current-generation block. The overlay changes no descriptor, packet, feedback, or clock behavior; its exact source/header and patcher hashes are included in the build receipt.

The compiled UAC2 configuration is extracted from the ELF by the target audit. It checks the UAC2 interface protocol, alternate settings, endpoint ownership/counts/roles, PCM Type I subtype, channel map, 16-bit subslot/resolution, clock source, and exact endpoint packet sizes. The expected full-speed endpoints are playback OUT `0x01`, explicit feedback IN `0x81` (4 bytes), and recording IN `0x82`; each data endpoint allows 196 bytes per 1 ms service interval for a nominal 192-byte 48 kHz stereo PCM16 packet. This is compiled descriptor evidence; a USB protocol-analyzer capture is still a separate physical test.

With that ESP-IDF environment activated:

```powershell
.\specimens\utilities\UTL-01-sequence-signal\firmware\build.ps1
```

The generated app is a lab PID `303A:80FD` class-compliant UAC2 target with an appended vendor HID diagnostics interface. Its USB product and serial strings include a device-unique serial so Windows endpoint names can be associated with the explicitly selected HID path when the class driver preserves those strings. The HID report is optional and read-only. It generates the capture stream, checks host playback, records alternate-setting generations, and resets per-stream counters on restart. It uses the pinned stock component's transport/FIFO code plus the lifecycle overlay; it is not the TRN-01 patched transport. Callback counters describe application callback acceptance, not confirmed USB wire delivery.

## Windows utility

Install the pinned host package on Windows:

```powershell
python -m pip install -r specimens\utilities\UTL-01-sequence-signal\host\requirements-windows.txt
```

List endpoints and select exact PortAudio device indices explicitly:

```powershell
python specimens\utilities\UTL-01-sequence-signal\host\utl01.py devices
python specimens\utilities\UTL-01-sequence-signal\host\utl01.py generate --output tx.wav --frames 48000
python specimens\utilities\UTL-01-sequence-signal\host\utl01.py analyze --input capture.wav --minimum-frames 48000
python specimens\utilities\UTL-01-sequence-signal\host\utl01.py diagnostics
python specimens\utilities\UTL-01-sequence-signal\host\utl01.py record --input-device 4 --duration 60 --output capture.wav --mode exclusive
```

Use `record --output-device N` for a duplex trial; the numeric indices must be copied from that host's `devices` output. Add `--diagnostic-serial UTL01-...` to explicitly select the matching HID device and require a fresh firmware callback receipt for duplex PASS. The product string carries the same serial for name-based endpoint association; if Windows omits it from either selected WASAPI name, HID status is stale/malformed, or the device is unavailable, duplex remains INCONCLUSIVE. `record` retains the generated source WAV by default for playback trials. The capture is checked against its RIFF `fmt` fields (including valid extensible PCM16), actual data length, complete stereo frames, sample sequence and PortAudio input overflow flags. Blocking `RawStream.write` exposes no output-underflow flag, so the receipt reports that field as unavailable; write exceptions are retained as stream errors. Duplicate/conflicting format chunks and unsupported PCM layouts fail. Each trial writes a JSON receipt beside the capture unless `--receipt` is provided. Capture, source and receipt paths must be distinct, including hard-link aliases. The analyzer refuses to write JSON over its input WAV. Published receipts omit the MAC-derived serial and redact it from endpoint names.

`shared` and `exclusive` select PortAudio's WASAPI settings. The recorder uses PortAudio blocking streams; it does not call `IAudioCaptureClient` directly, report WASAPI device-position gaps or discontinuity flags, or provide an independent WASAPI event-service trace. The receipt says those fields are unavailable. `stream.latency` and host-loop service samples are diagnostic estimates, not USB transfer or measured roundtrip latency. The service sample includes signal generation, blocking write/read and bounded evidence-queue handoff, but excludes asynchronous disk writes. See the [python-sounddevice stream API](https://python-sounddevice.readthedocs.io/en/latest/api/streams.html) for the input/output device-pair order, blocking read/write behavior and latency property semantics used here.

Capture-only PASS means the captured indexed signal was continuous and the host reported no PortAudio input overflow for the requested interval. Duplex PASS additionally requires fresh HID reports that bracket the stream, a matching active lifecycle generation, zero firmware sequence/alignment/deadline errors, an unsaturated counter set, and exact agreement between all accepted source indices and the transmitted sequence. This establishes callback-level acceptance only: it does not prove every audio OUT transaction succeeded on the USB wire. Serial-name endpoint association has not yet been observed on a physical Windows installation and therefore remains an explicit physical gate. No latency or loopback identity claim is made. Shared-mode PCM alterations are marked INCONCLUSIVE only when the exact oracle sees invalid codewords without a detected sequence gap, duplicate, reorder, or excessive prefill; those errors remain in the receipt.

## Tests and evidence state

Run host, descriptor-oracle and native checks from the repository root:

```powershell
python tools/utl01/run_host_suite.py --compiler clang++ --output evidence/local --source-revision <git-sha>
```

The native C++17 tracker test can be compiled with GCC or Clang using `-Wall -Wextra -Wpedantic -Werror`. It includes a forced stop/restart interleaving for alternate settings 1 → 0 → 1: an old callback lease must leave the new reset untouched, and the first accepted 480-frame block must begin at sequence zero. The Python suite covers WAV format/order/boundary and alias failures, corrupted/noncanonical samples, channel order, exact silence, startup bounds, missing/duplicate/reordered indices and out-of-window recovery. Descriptor-parser mutation regressions reject UAC1 protocol, packed 24-bit PCM, a false feedback endpoint, an undersized packet, inconsistent interface endpoint counts, and broken AudioControl terminal/clock references; `run_descriptor_tests.py` emits a machine-readable result. The target job checks the pinned lifecycle overlay's exact hashes, one increment per component and app stream per alternate-setting change, callback lease forwarding/order, idempotence and marker-only tamper rejection.

The local offline Python/descriptor suite passes 68/68. The Windows PortAudio export/ABI smoke passes and does not open streams or enumerate HID. The current target and compiler/sanitizer workflow results are indexed in the [evidence record](../../../evidence/UTL-01/README.md). The first HID target attempt failed at link on TinyUSB's required SET_REPORT callback; that failure is retained at [the CI evidence index](../../../evidence/UTL-01/README.md#failed-build-retained). Live Windows UAC enumeration, actual audio/HID ContainerId binding, endpoint format admission, playback/capture, full-duplex callback receipt, USB-wire descriptors, lifecycle recovery, clock drift, sustained operation, target CPU/timing and owner acceptance remain **NOT-RUN**. Do not infer physical qualification from compilation, synthetic files or mocked endpoint lookups.
