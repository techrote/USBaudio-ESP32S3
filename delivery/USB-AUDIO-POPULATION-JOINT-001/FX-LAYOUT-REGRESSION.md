# FX layout regression and recorder export boundary — Draft/HOLD

Run `python -m unittest -v test_fx_layout_verify` beside the immutable verifier (Windows: `py -3 -m unittest -v test_fx_layout_verify`). The test constructs tiny synthetic ZIPs and patches pins only inside isolated test scopes. It does not substitute fixtures for actual build artifacts. The previous real archive observations and receipt digest are retained in FX-LAYOUT-VERIFY.md; the original full receipt was not available in this execution environment and has not been reconstructed.

The new fixture tests six independent profile layouts, 10 single-copy/manifest mutations, four matched flasher-argument mutations, a separate application-pin rejection and two outer/inner digest rejections. It also executes the verifier's complete run function against an isolated synthetic single-profile archive set. All five unittest methods passed on Linux Python 3.13.5.

## Recorder export gap

Read-only inspection of [DirectWasapiCapture.cs at exact #28 head](https://github.com/techrote/USBaudio-ESP32S3/blob/12741dfa614b7adc75fc99dfcdf9fa002698ad8e/tools/usb_audio_capture/DirectWasapiCapture.cs#L155-L237) establishes that GetBuffer exposes devicePosition, frames, flags and qpcPosition for each packet. The [receipt](https://github.com/techrote/USBaudio-ESP32S3/blob/12741dfa614b7adc75fc99dfcdf9fa002698ad8e/tools/usb_audio_capture/DirectWasapiCapture.cs#L329-L370) retains only aggregate counters and at most 100 discontinuity details. Historical aggregate receipts cannot be losslessly converted into full packet-position CSV; even a zero anomaly count does not supply packet boundaries. Do not synthesize a trace. The ordinary shared-mode recorder is not the same direct-client capture path.

Next bounded action: coordinate with #28 owner before a separate optional, bounded, preallocated trace export for the direct recorder; record rows only for delivered positive-frame packets, keep acquisition order, numeric flags and QPC position; write a sidecar after recording, never perform file I/O in the packet service loop. Trace overflow must mark export incomplete and prevent trace intake while preserving audio and adverse counters. Bind exported bytes and original receipt; Windows compilation and offline tests first, actual physical capture only by the owner. Speech trace semantics remain separately owned; coordinate schema rather than change TTS.

No original firmware, build archives, shared recorder source, or automation modified. Windows execution and physical streaming, deployment and release remain HOLD.
