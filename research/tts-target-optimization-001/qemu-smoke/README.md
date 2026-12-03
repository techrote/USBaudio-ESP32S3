# ESP32-S3 QEMU renderer smoke test

This separate test image compiles the pinned PR #30 frontend, production engine, and specimen engine binding for Xtensa ESP32-S3. It omits TinyUSB, CDC, and the production UAC adapter. The image exercises TTS parsing, start, deterministic rendering, finite/bounded samples, exact expected frame count, end-of-utterance state, repeatability, and output invariance across 48-frame and irregular render chunks.

## Limits

PASS establishes only that this test workload ran and produced deterministic bounded output under Espressif's QEMU model. The [Espressif support matrix](https://github.com/espressif/esp-toolchain-docs/blob/main/qemu/README.md) lists USB and I2S as unsupported. The emulator therefore cannot qualify UAC enumeration, host transport, USB continuity, or audio playback. QEMU render duration is not a target performance measurement; even QEMU [`-icount`](https://www.qemu.org/docs/master/system/invocation.html) is not cycle-accurate. The [ESP-IDF QEMU guide](https://docs.espressif.com/projects/esp-idf/en/v5.5.6/esp32s3/api-guides/tools/qemu.html) documents the application run flow. No physical board is touched.

## Run

Install Espressif's QEMU package once, using the pinned ESP-IDF environment:

```powershell
$env:IDF_TOOLS_PATH = 'C:\Espressif'
. 'C:\Espressif\frameworks\esp-idf-v5.5.6\export.ps1'
python "$env:IDF_PATH\tools\idf_tools.py" install qemu-xtensa
. "$env:IDF_PATH\export.ps1"
```

The harness rejects any ESP-IDF checkout except v5.5.6 commit `880a203ae603d08a94d06aa01e0d6761958e5e9e` and the PR #30 reference rejects any source revision except `56f01b9a0a1a11b73469cc58bc196d736e70adf3`. Record `qemu-system-xtensa --version` with each archived run; the original qualification in `qemu-smoke-001` used Espressif's `9.2.2 (esp_develop_9.2.2_20260417)` build and remains pinned to its historical PR #30 revision.

For each engine/mode pair, set the profile environment and build in a fresh temporary directory:

```powershell
$project = (Resolve-Path 'research\tts-target-optimization-001\qemu-smoke').Path
$reference = (Resolve-Path 'C:\path\to\clean\PR30-reference').Path
$env:TTS_REFERENCE_ROOT = $reference
$env:TTS_ENGINE = 'microvox'        # or lpc-speak
$env:TTS_USE_Q15_TANH = 'OFF'       # or ON
$build = Join-Path $env:TEMP 'tts-target-optimization-001\qemu-smoke\microvox-float'
idf.py -C $project -B $build -D "SDKCONFIG=$(Join-Path $build 'sdkconfig')" build
idf.py -C $project -B $build qemu
```

Wait for `QEMU_TTS_SMOKE PASS` in UART output, then press `Ctrl+C` to stop QEMU. Repeat with the other engine/mode combinations. Keep each UART transcript with the exact build directory identity if archiving results.

The four configurations should remain independently identified: MICROVOX float, MICROVOX Q1.15, LPC-SPEAK float, and LPC-SPEAK Q1.15. Do not compare emulator elapsed time with earlier native-host timing or claim audio endpoint qualification from these runs.
