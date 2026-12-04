# DSP-PHY-001 — physical ESP32-S3 characterization

**State:** target DSP and numerical qualification **PASS**; USB/audio-loaded benchmark **NOT-RUN**. This is an isolated exact-source execution of the accepted DSP-03 workload on the mission's ESP32-S3 SuperMini. It makes no claim about execution under USB streaming.

## Identity and build

`firmware/main/{qualify.cpp,kernels.hpp,s3_backend.hpp}` are byte-for-byte copies of `specimens/dsp/DSP-03-rag-s3-accel-001` at mission base commit `768c0af7e81d6bbd490b41e8b4c214626e1087ec`. The file and source-blob hashes are in [source-manifest.json](evidence/source-manifest.json). The accepted DSP-03 source pins IDF 5.4.2; this physically executed build used installed ESP-IDF **5.5.6**, GCC **14.2.0** (`esp-14.2.0_20260121`) and ESP-DSP **1.6.0** (`3a8bade3e4f702770cc8e9ff22329c803acea51b`). That SDK difference is part of the specimen identity.

The image was built for the identified ESP32-S3 rev 0.2 with 4 MiB XMC flash, 2 MiB AP_3v3 PSRAM, 240 MHz configured CPU and benchmark task pinned to CPU0. The original USB Serial/JTAG PHY profile was active for this run. `evidence/build-manifest-idf556-psram-r2.json`, `sdkconfig-idf556-psram-r2.txt`, `build-idf556-psram-r2.log` and `size-idf556-psram-r2.log` record the build. The [source manifest](evidence/source-manifest.json) binds both the copied accepted kernels and every project/configuration input. The raw console receipt is `evidence/physical-dsp-r2.raw.log`.

Build from a configured ESP-IDF PowerShell:

```powershell
$env:IDF_PATH = 'C:\Espressif\frameworks\esp-idf-v5.5.6'
$env:IDF_TOOLS_PATH = 'C:\Espressif'
$env:IDF_PYTHON_ENV_PATH = 'C:\Espressif\python_env\idf5.5_py3.12_env'
$env:ESP_DSP_PATH = 'C:\cyd-diviner\dependencies\esp-dsp'
$env:SDKCONFIG_DEFAULTS = ((Resolve-Path 'specimens/dsp/DSP-PHY-001/firmware/sdkconfig.defaults').Path + ';' + (Resolve-Path 'specimens/dsp/DSP-PHY-001/firmware/sdkconfig.psram-quad.defaults').Path)
. "$env:IDF_PATH\export.ps1"
idf.py -C specimens/dsp/DSP-PHY-001/firmware set-target esp32s3
idf.py -C specimens/dsp/DSP-PHY-001/firmware build
```

## Physical result

The raw device run ended with `SUMMARY,83,0` and `END`: 83 target numerical checks passed, zero failed. The independent parser validated **38 quality rows**, **162 benchmark configurations**, **16,362 paired raw timing/cycle observations** and 101 repetitions per case. Raw observations reconcile with the captured summaries. The receipt is categorized `PHYSICAL_TARGET_CAPTURE`, not host or simulated data. A 1 µs `esp_timer` resolution quantizes short rows; cycle counts were also captured.

| Baseline resource or condition | Physical result |
| --- | ---: |
| Configured CPU | 240 MHz, benchmark task on CPU0 |
| Internal free heap before workload | 311,635 bytes |
| Largest internal free block | 217,088 bytes |
| Free PSRAM | 2,095,000 bytes |
| Timer resolution | 1 µs |
| USB/audio streaming during benchmark | No |
| 32,768-element internal-RAM case | Skipped: allocation unavailable |

Representative 512-frame workload medians, with isolated observed maxima. These are kernel measurements, not a full audio-block budget.

| Kernel / comparison | Median | Observed maximum |
| --- | ---: | ---: |
| Float dot product | 18 µs | 22 µs |
| Unrolled float dot product | 11 µs | 21 µs |
| ESP-DSP AES3 float dot product | 4 µs | 8 µs |
| Q15/Q30 dot product | 25 µs | 30 µs |
| Phase modulation, direct | 862 µs | 873 µs |
| Phase modulation, table | 772 µs | 790 µs |
| Biquad DF2 scalar | 69 µs | 76 µs |
| Biquad DF2 AES3 | 37 µs | 44 µs |
| 32-mode AoS / SoA | 1,482 / 1,473 µs | 1,490 / 1,485 µs |
| 64-tap FIR scalar / unrolled | 1,134 / 675 µs | 1,149 / 685 µs |
| 512-point FFT + input copy, scalar / AES3 | 355 / 244 µs | 379 / 251 µs |
| 8,192-element internal / PSRAM dot product | 274 / 4,404 µs | 280 / 4,410 µs |

In this matched harness, the 8,192-element PSRAM dot product took about 16.1 times the internal-RAM median; it is evidence against putting latency-critical state in PSRAM on this board. AES3 and unrolled wins are specific to these kernels, dimensions, compiler and quality checks. Q15 was slower than float in the measured oscillator path. The rational tanh path was faster than `libm` tanh but implements a different transfer curve. See the selected and complete receipts rather than extrapolating these values to arbitrary instruments.

The benchmark image was replaced by SYN-PHY-001 before the UAC experiments. The final board currently runs the capture-only instrument. A later, separately authorized eFuse write changed only `USB_PHY_SEL` from USB Serial/JTAG to USB-OTG for the native USB audio experiment; the immutable delta receipt is [efuse-delta.json](evidence/efuse-delta.json). That one-time setting does not alter the recorded DSP results.

## Evidence and limits

- [Raw target capture](evidence/physical-dsp-r2.raw.log) — unmodified USB Serial/JTAG output.
- [Parsed rows](evidence/physical-dsp-r2.csv) — separate parser output, with per-repetition data.
- [Validated summary](evidence/physical-dsp-r2-summary.json) and [selected measurements](evidence/selected-measurements.json).
- [Build manifest](evidence/build-manifest-idf556-psram-r2.json) and [effective sdkconfig](evidence/sdkconfig-idf556-psram-r2.txt).
- [Physically executed application](artifacts/dsp-phy-001-idf556-psram-r2/dsp_phy_001.bin), [complete flash and debug bundle](artifacts/dsp-phy-001-idf556-psram-r2.zip) and its [artifact manifest](artifacts/dsp-phy-001-idf556-psram-r2/artifact-manifest.json). The bundle includes the exact ELF and linker map used to build the flashed image.
- [eFuse delta receipt](evidence/efuse-delta.json) — no raw fuse contents or silicon identifier.

The timer's observed maximum is not a guaranteed execution bound. There was no USB transport, concurrent core workload, radio load, cache stress, block-deadline scheduler, output capture or musical listening trial in this benchmark. Actual shared-mode UAC continuity is measured separately by [SYN-PHY-001](../../synth/SYN-PHY-001-pm-uac/README.md). No physical result here qualifies every DSP-03 algorithm or the FX/synth populations.

## Recovery

The board currently runs SYN-PHY-001. The current USB PHY eFuse is selected for USB-OTG. On 2026-11-28, the owner-confirmed BOOT/RESET sequence physically entered ROM USB-OTG download mode after this eFuse change; read-only flash identification and no-stub rewriting of SYN-PHY-001 were performed. Each image passed esptool read-back verification, and a fresh five-second Windows shared-mode recording endpoint capture succeeded after the board returned to UAC. The automatic watchdog-reset step reported a serial-port error as USB re-enumerated, after the writes and hash verification had completed. See the [sanitized recovery receipt](../../synth/SYN-PHY-001-pm-uac/evidence/rom-recovery-2026-11-28.json). The private original 4 MiB flash image remains outside the repository, and restoration of that original image has **not** been physically tested. Writing it back restores flash contents, **not** the one-time eFuse bit.
