# USB-FX-POPULATION-001 — first effects population

**Draft / HOLD.** Six independent effects for one ESP32-S3 SuperMini at a time. Related [issue #24](https://github.com/techrote/USBaudio-ESP32S3/issues/24), lane [#3](https://github.com/techrote/USBaudio-ESP32S3/issues/3), implementation [PR #27](https://github.com/techrote/USBaudio-ESP32S3/pull/27).

Ordinary host playback → UAC2 OUT → local DSP → UAC2 IN → host recording. Defaults use 48,000 stereo PCM16 frames/s, internal RAM, no radio, no external ADC/DAC, no custom audio driver and no DAW plugin. A host application routes playback and capture as with a separate USB interface. Windows enumeration and successful streaming are **not** established by firmware compilation.

## Find an effect

| ID / source | Transformation | Presets 0 / 1 / 2 |
|---|---|---|
| [FX-05](../../specimens/fx/FX-05-stereo-delay/README.md) | Fractional stereo feedback delay, damping and cross-feedback; compact PCM16 histories | Stereo echo / Slapback / Evolving cross echo |
| [FX-06](../../specimens/fx/FX-06-orbit-modulation/README.md) | Three moving fractional taps per channel with stereo phase relationships | Orbit chorus / Metal ribbon flanger / Stereo drift vibrato |
| [FX-07](../../specimens/fx/FX-07-adaa-saturator/README.md) | Cubic saturation with first-order antiderivative anti-aliasing, drive, asymmetry and tone | Warm oxide / Split reed / Broken diode |
| [FX-08](../../specimens/fx/FX-08-resonant-filter/README.md) | Stereo TPT filtering with envelope and LFO cutoff motion | Velvet wah / Vowel orbit / Resonant scissors |
| [FX-09](../../specimens/fx/FX-09-fdn-reverb/README.md) | Eight-line normalized Hadamard FDN, diffusion, damping and stereo early reflections | short-room / wide-hall / glass-orbit |
| [FX-10](../../specimens/fx/FX-10-granular-cloud/README.md) | Overlapping grains, pitch/position scatter, reverse playback and captured freeze | pitch-cloud / reverse-mist / capture-freeze |

Each directory owns its engine, configuration, controls, tests and build. The transport copies are an explicit initial reuse choice; no specimen links another specimen or a common effects runtime. Native renderer/evidence tooling is optional. Existing FX-01…FX-04 proposals remain unchanged.

## Audition and artifact index

The `USB FX population qualification` workflow assembles **USB-FX-POPULATION-001-owner-delivery** only after three native configurations, six target builds, compiled descriptors and linked-callback checks pass at the same source commit. The [PR closure receipt](https://github.com/techrote/USBaudio-ESP32S3/pull/27) supplies exact run, artifact IDs and hashes.

Extract the artifact's inner `USB-FX-POPULATION-001.zip` and open `index.html`. It contains a dry source and eighteen preset auditions, per-effect buildable source, firmware, documentation, numerical results, raw native timings and machine-readable receipts. Ordinary WAV players can open the files directly. **Every WAV is a reproducible native/offline render, never a physical USB capture.** Compare at the same low playback volume; output levels differ by design.

`delivery.json` records exact source commit, application SHA-256, compiled target state sizes and independent gates. `SHA256SUMS` covers all packaged files except itself. Firmware folders preserve paths referenced by `flasher_args.json`, including bootloader and partition table. Packaging verifies those files exist but never flashes hardware.

The archive preserves the repository's `specimens/`, `tools/`, `research/` and `docs/` paths. The same native commands work from its extracted root. `source-manifest.json` binds every included source file to the declared commit; reproduction verifies these hashes and marks edited snapshots dirty. It takes precedence over any unrelated Git checkout surrounding the extraction directory. Assembly also verifies each ELF, configuration, dependency lock and disassembly against its receipt.

Target build receipts distinguish `source_files_modified` from `working_tree_dirty`: the latter can include untracked build/evidence output. Delivery requires unchanged tracked target source, validates the original binary checksums before moving any files, and binds the dry/preset WAVs to their generation/audition hashes.

The original dry demonstration has eight seconds of generated stereo plucks, bass, noise percussion and bell tones followed by eight seconds of exact silence. Impulses, stereo sweeps, silence, stereo sine and exact-bypass renders accompany it. Mathematical source material is CC0-1.0; no sampled recording is used.

## Native reproduction

Use Python 3.12, a C++17 compiler and NumPy 2.3.5 for WAV analysis. Tested compiler families are GCC 14 and Clang 18; receipts record actual versions, flags and host identities. Native DSP tests need no SDK, hardware, audio driver or HID package.

```sh
python -m pip install numpy==2.3.5
python tools/fx_population/run_native.py --compiler g++ --flags=-O2 --out /tmp/fx-native-new --audio
python tools/fx_population/run_native.py --compiler clang++ --flags=-O3 --out /tmp/fx-clang-new
python tools/fx_population/run_native.py --compiler clang++ --flags='-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer' --sanitizers --out /tmp/fx-sanitizers-new
python tools/fx_population/control.py --self-test
```

Use a new/empty output directory for every run. The runner refuses mixed receipts, records current failure state and publishes overall PASS only after its requested audition audit finishes. The local executor cannot finalize LeakSanitizer under ptrace; local ASan/UBSan explicitly used `ASAN_OPTIONS=detect_leaks=0`. Hosted Clang enables leak detection. No local leak-detection PASS is claimed.

For one engine, compile its `tests.cpp` directly. Separate `study.cpp` programs provide matched comparisons where useful; FX-09/10 include their specific comparisons in `tests.cpp`. Native programs allocate test vectors outside processing. Production `Engine::process` does not allocate.

Independent common checks exercise every PCM16 code in both channels through bypass, varying block boundaries, in-place operation, deterministic reset, silence and distinct presets. The frame-queue suite checks 66,064 assertions per adapter. Another 15-check suite compiles the **actual firmware callbacks** against host HAL doubles, with two additional captured-freeze reset checks for FX-10: it tests application adaptation, not TinyUSB/RTOS execution. Actual linked call sites are a separate target gate.

## Pinned target reproduction

| Dependency | Identity |
|---|---|
| ESP-IDF | v5.5.6, `880a203ae603d08a94d06aa01e0d6761958e5e9e` |
| Observed Xtensa compiler | ESP GCC 14.2.0, `esp-14.2.0_20260121`; exact version retained |
| `espressif/usb_device_uac` | 1.3.2; hash `68911d8cf5412a6620bcfe846ab97fdaecaa0718e31dbdbef87fa9e0b6fb5e26` |
| `espressif/tinyusb` | 0.19.0~3; hash `a40b7f67df6ac254a4afd96c6401cc56f2059ae747d6d7e66b568bca53ad0edc` |
| `espressif/cmake_utilities` | 1.4.1; hash `afc935d5a93cda71ce3223b817de128d07484439d585e6fe613bde820e17f36a` |
| Provisional descriptor/config lineage | TRN-01 / PR #23 at `4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073` |

After activating that IDF environment:

```sh
bash specimens/fx/FX-05-stereo-delay/firmware/build.sh
FX_PRESET=1 bash specimens/fx/FX-05-stereo-delay/firmware/build.sh
```

Each specimen has its own build entry point. Windows can use `firmware/build.cmd` from the pinned IDF prompt. Scripts compile only. The compiled assumptions are 4 MiB flash, standard application partition, 240 MHz CPU and no PSRAM. Physical capacity, board revision and hardware identity remain owner verification items.

The target audit extracts actual linked device/configuration/HID descriptors, endpoint relationships, PCM format, master-only controls, target `sizeof` values and FIFO constants. The 261-byte configuration has four interfaces. Audio OUT `0x01` and IN `0x82` admit 196-byte packets (49 stereo frames); feedback `0x81` is four bytes; optional HID status `0x83` admits 64 bytes. Nominal audio is 192 bytes per 1 ms USB frame in each direction. These compiled/arithmetic facts are not observed USB cadence or admission.

### Provisional transport differences

PR #23 and its branch are untouched. The population copies descriptor/config sources and preserves pinned component source bytes. Documented local adapter changes:

- Unique development identities `303A:80F5` through `303A:80FA` and specimen-prefixed MAC-derived serials. Laboratory identities, not production VID/PID allocations.
- Two compiled streaming-interface bookkeeping slots, matching the two audio streaming interfaces.
- Complete stereo-frame queues; trailing partial bytes, overflow and underflow are counted. Underflow is zero-filled. Capacity is 2,048 frames (42.667 ms), not a latency measurement.
- One capture task owns DSP/reset/control application, processing 48-frame blocks inside the component's 10 ms callback. One complete requested callback is primed before consumption.
- Stream alternates, mount/suspend/resume, preset/bypass/reset invalidate an epoch. Queues clear immediately; the capture owner clears DSP history. A changed epoch prevents publishing old results.
- Public application `tud_audio_set_itf_cb` and lowercase `tud_audio_set_itf_close_ep_cb` hooks call privately renamed component originals. **Private compile definitions only on the UAC component** rename these originals to `fx_component_set_itf_cb` and `fx_component_set_itf_close_ep_cb`. Source bytes remain unchanged. This avoids depending on GNU wrapping of TinyUSB same-translation-unit weak definitions.
- `audit_linkage.py` requires actual TinyUSB → application hook → component calls in each ELF disassembly. Symbol presence or native mocks alone are insufficient.
- Exact Q15 unity 32768 preserves all PCM16 codes; standard master gain ramps over 480 samples, mute is immediate. Optional HID feature report 1 selects preset/bypass/reset; input report 2 supplies status.

The component's own speaker/capture scheduling and pending buffers remain provisional. Local queue tests and linkage cannot prove every input frame survives RTOS/USB load, or eliminate all races in those component buffers. **Physical duplex integrity, stale-audio checks, drift and deadlines remain HOLD gates.** Integrating a physically accepted successor of #23 requires explicit source comparison, adapter review and requalification.

## Evidence and remaining gates

See [computational results](COMPUTATIONAL-RESULTS.md), [negative results](NEGATIVE-RESULTS.md), [independent reviews](reviews/) and the scoped [RAG note](../../docs/rag/FX-POPULATION-001.md).

Representations deliberately differ: PCM16 delay history, float modulation histories, small scalar nonlinear/filter state, float FDN delays, and PCM16 grain history with integer/Q25 read positions. No generic floating-point SIMD or target-speed claim is made. Native timing retains five measured repetitions after one warmup at 48-frame blocks, with median/p95/p99/maximum and raw outliers. It includes timer overhead and is neither S3 CPU utilization nor an embedded deadline estimate.

Physical enumeration, Windows routing, exact-bypass duplex, every effect under USB load, latency/drift, heap/stack margins, long-running continuity, start/stop/reconnect/suspend, preset/freeze transitions, recovery and subjective listening are **NOT-RUN**. PSRAM, multicore DSP and wireless work are neither required nor qualified.

Use the [owner guide](OWNER-EVALUATION.md) only after the separate transport mission releases a positively identified board and the owner authorizes the physical session. This delivery performs no merge, flash/reset, driver installation, wiring, eFuse change or cluster operation.
