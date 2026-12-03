# TOP-01 — Packed and padded 24-bit stereo UAC2

**Issue:** [USB-TOPOLOGY-001 (#2)](https://github.com/techrote/USBaudio-ESP32S3/issues/2)  
**Candidate:** TOP-01  
**Disposition:** four local firmware profiles build and pass compiled-descriptor checks; physical Windows admission is not yet run.

## Hypothesis

A full-speed ESP32-S3 UAC2 device can carry 48 kHz stereo PCM in both true three-byte packed-24 and four-byte 24-in-32 formats. Packed-24 reduces the format-dependent endpoint payload and most audio-buffer storage by 25%; fixed ring-generation and control metadata remain constant. The matched sequence profiles let the same channel-unique frame-index workload verify both byte layouts; actual Windows admission and channel mapping still require physical qualification.

This is an independent USB topology specimen. It uses the pinned Espressif UAC/TinyUSB components and does not depend on TRN-01 firmware at runtime. The `padded24` build is the matched 24-in-32 descriptor control. The `*-sequence` builds emit a bounded, deterministic, channel-unique capture signal in the selected slot layout. The default loopback builds route received playback frames to capture and emit silence on underflow.

## Transport budget

The device is full-speed. Its interval is 1 ms; its maximum data packet allows one extra stereo sample frame to cover cadence tolerance.

| Format | Bytes per sample slot | Nominal bytes per direction per 1 ms | Maximum packet per endpoint | Aggregate nominal PCM payload |
| --- | ---: | ---: | ---: | ---: |
| Packed 24-bit stereo | 3 | 288 | 294 | 576 kB/s (4.608 Mbit/s) |
| 24 valid bits in 32-bit slots | 4 | 384 | 392 | 768 kB/s (6.144 Mbit/s) |

The maximum packet uses the pinned TinyUSB sizing rule, `floor(rate / 1000) + 1` sample frames. The explicit feedback endpoint is 4 bytes, so maximum isochronous payload is 592 bytes per frame for packed-24 and 788 bytes for padded-24. Both data endpoints remain below the 1,023-byte full-speed isochronous endpoint limit.

The corrected pre-build gate accounts for the pinned TinyUSB endpoint FIFOs, the component's double capture staging and playback scratch arrays, the 1,024-frame PCM ring and its generation tags, TinyUSB's aligned DWC2 linear packet buffers, audio control/feedback, and shared EP0/DWC2 setup buffers. The component scratch arrays are sized to their actual callback maxima: one half-interval playback prime and two full-interval capture blocks. At the current 10 ms worker intervals, packed-24 accounts for 27,876 bytes and padded-24 for 35,748 bytes of explicit USB/audio arrays. The earlier 15,846/21,128-byte calculation omitted the component staging arrays, ring tags, DWC2 linear buffers, and control storage; that calculation is superseded. The current 40 KiB project storage guard leaves about 5.1 KiB below the padded-24 profile, but excludes task stacks, allocator metadata, UAC structure fields, and unrelated firmware allocations. It is a scoped design budget, not a whole-device RAM measurement.

The device profile is fixed at 48 kHz. The budget gate models the pinned FreeRTOS `pdMS_TO_TICKS()` conversion and rejects both zero-tick capture delays and intervals whose requested duration does not match the resulting tick cadence (for example, 11 ms becomes one 10 ms tick at 100 Hz). The qualified 10 ms interval maps exactly to one tick. The patched UAC playback restart timeout converts its configured millisecond value to microseconds before comparing it with `esp_timer_get_time()`.

The gate also rejects profiles above the 1,023-byte per-endpoint protocol limit or the project's conservative 900-byte aggregate isochronous payload budget. The aggregate and storage limits are project design gates, not USB specification or whole-chip RAM limits.

These calculations and descriptor checks do not prove host admission, bus scheduling, FIFO continuity or stable full-duplex operation.

## Build

Pinned target: ESP-IDF 5.5.6 (`880a203ae603d08a94d06aa01e0d6761958e5e9e`), `espressif/usb_device_uac` 1.3.2, and `espressif/tinyusb` 0.19.0~3. The project selects the component's explicit `24-bit in 24-bit slot (packed)` Kconfig option for TOP-01; the 24-in-32 control is a separate build profile.

From `firmware/` in a Windows ESP-IDF 5.5.6 environment:

```powershell
cmd /d /c build.cmd packed24
cmd /d /c build.cmd packed24-sequence
cmd /d /c build.cmd padded24
cmd /d /c build.cmd padded24-sequence
```

After ESP-IDF resolves the selected Kconfig, the build script checks the profile and runs `firmware/tools/check_transport_budget.py` before compilation. It then extracts device/configuration descriptor bytes from the ELF and writes a receipt containing source, ELF, application, lock, descriptor and transport-budget hashes. It never flashes a device.

The linker memory numbers below come from ESP-IDF 5.5.6 `esp_idf_size` reports against each exact `.map` file. They describe link-time sections; runtime heap after TinyUSB/UAC initialization and task-stack use must be measured on the board.

| Profile | Application binary | DIRAM used / remaining | IRAM used / remaining |
| --- | ---: | ---: | ---: |
| `packed24` | 212,400 B | 74,767 / 266,993 B | 16,384 / 0 B |
| `packed24-sequence` | 209,344 B | 74,391 / 267,369 B | 16,384 / 0 B |
| `padded24` | 209,984 B | 79,855 / 261,905 B | 16,384 / 0 B |
| `padded24-sequence` | 209,312 B | 79,863 / 261,897 B | 16,384 / 0 B |

All four builds consume the full configured 16 KiB IRAM region. This leaves no link-time IRAM headroom for additional IRAM-resident code in these profiles; the DIRAM remaining value is not runtime free heap.

## Host oracle

`host/packed24_oracle.py` generates the same low-level, channel-unique 24-bit test sequence as the firmware and checks raw interleaved stereo captures for sample loss, duplication, reordering, corruption, channel swaps and truncation. Use `--slot-bytes 3` for packed-24 or `--slot-bytes 4` for left-justified 24-in-32. It also compares frame-aligned source and capture bytes exactly for either layout. The sequence is a diagnostic signal; disable host monitoring while capturing it.

The firmware loopback keeps complete stereo frames in a bounded SPSC ring. Each frame carries a lifecycle generation; stale frames from a previous stream are discarded, overflow drops newest frames, and underflow is zero-filled and counted. It accepts no partial 6-byte packed stereo frames.

## Qualification status

The four pinned build profiles, application binaries, raw descriptor outputs, corrected transport-budget reports, linker memory totals, and hash-bound receipts are indexed under `evidence/build/`. Offline checks currently comprise 21 host-oracle tests and 25 firmware-tool tests. The hosted offline workflow must pass on the final source revision. Compiled descriptor bytes are ELF evidence, not a USB wire capture. Physical Windows endpoint enumeration, host format admission, channel-map check, WASAPI streaming, latency measurement and cable recovery remain NOT-RUN.

Re-run and retain the offline results from the repository root with:

```powershell
python specimens/usb-topology/TOP-01-packed24/firmware/tools/run_offline_tests.py
```

The command writes per-suite logs and a machine-readable receipt under `evidence/tests/`.

## Windows owner qualification procedure

TOP-01 includes a Windows capture-only WASAPI CLI with explicit MMDevice selection, a format probe, shared-mode diagnostics, and event-driven exclusive capture that retains raw PCM plus WAV and a receipt. Build and use it as documented in [the Windows capture tool README](host/windows_capture/README.md). It does not drive playback and therefore cannot, by itself, establish render support, duplex identity or roundtrip latency. Do not use the Windows default endpoint, shared-mode conversion, serial PCM, or software monitoring as evidence for byte-exact PCM24 identity.

1. In Device Manager, choose **View → Devices by connection**. Locate the connected USB composite audio device and record its device instance ID and container ID. Confirm the render and capture endpoint child devices belong to that same container. PowerShell can list endpoint instance and container IDs with:

   ```powershell
   Get-PnpDevice -PresentOnly -Class AudioEndpoint | ForEach-Object {
       $endpoint = $_
       $container = Get-PnpDeviceProperty -InstanceId $endpoint.InstanceId -KeyName DEVPKEY_Device_ContainerId -ErrorAction SilentlyContinue
       [pscustomobject]@{ Name = $endpoint.FriendlyName; InstanceId = $endpoint.InstanceId; ContainerId = $container.Data }
   } | Format-Table -AutoSize
   ```

   Friendly names and COM numbers can be reused and are not device identity. If the connection is ambiguous, observe the PnP tree while reconnecting only the candidate device's cable.
2. Select the capture endpoint explicitly in the WASAPI tool. Request 48,000 Hz, two channels, and the profile-specific PCM24 layout in exclusive mode. Record the endpoint ID privately, accepted sample format, channel count, negotiated buffer/period, and any conversion or enhancement setting reported by the tool. Do not enable monitoring while testing.
3. Install no image for this procedure unless the owner has separately approved the specific device and write. If approved, use the exact profile binary and SHA-256 in its build receipt; keep the previous recovery image and do not write eFuses, a bootloader, or a partition table for this specimen.
4. For `packed24-sequence`, capture 480,000 stereo frames from the device's capture endpoint (10 seconds at 48 kHz) as raw packed PCM24. The sequence starts at frame index zero when the capture alternate setting becomes active; its left and right channels carry different halves of the frame index. Save the raw capture without WAV headers, channel remapping, gain, or format conversion, then check it with:

   ```powershell
   python specimens/usb-topology/TOP-01-packed24/host/packed24_oracle.py verify-sequence capture-packed.raw --start-index 0 --frames 480000 --slot-bytes 3
   ```

5. Repeat with `padded24-sequence`, retaining the four-byte left-justified subslots, and use `--slot-bytes 4`. Preserve each raw file and JSON report. For loopback profiles, generate the host source, render it through the selected playback endpoint, and capture the paired recording endpoint in the same PCM24 mode. For example:

   ```powershell
   python specimens/usb-topology/TOP-01-packed24/host/packed24_oracle.py generate-sequence source-packed.raw --frames 480000 --start-index 0 --slot-bytes 3
   python specimens/usb-topology/TOP-01-packed24/host/packed24_oracle.py verify-identity source-packed.raw capture-loopback.raw --slot-bytes 3
   ```

   Preserve the source and capture files. A converted float or 32-bit capture is a different test and must not be described as byte-exact PCM24 identity.
6. Repeat capture start/stop at least 20 times. Then unplug and reconnect the tested device and repeat the deterministic capture. Record failures as well as passes; distinguish host position gaps from decoded frame-index loss. Retain the Windows event/period data and the exact binary identity with each receipt.
7. For recovery, first disconnect and reconnect the ordinary USB cable and inspect the same PnP container. If the app is not enumerating, use ROM download recovery only on the positively identified board: hold BOOT, tap RESET, release BOOT. Return to the app by releasing BOOT and tapping RESET. Reflash only with explicit owner authorization for that device, the exact approved image and a known recovery path; restore the prior approved image if needed.

The sequence frames are deliberately low amplitude, but keep host monitoring disabled to avoid acoustic feedback. Compiled descriptors and local oracle results do not establish Windows admission, actual channel mapping, stable streaming or USB-wire delivery.
