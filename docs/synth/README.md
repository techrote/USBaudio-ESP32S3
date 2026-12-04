# USB-SYNTH-POPULATION-001 — first instrument collection

**Draft / HOLD.** Six independent synthesis implementations, six separate ESP32-S3 firmware projects, and two USB build profiles per project. This collection belongs to [issue #25](https://github.com/techrote/USBaudio-ESP32S3/issues/25), preserves the family identities in [lane #4](https://github.com/techrote/USBaudio-ESP32S3/issues/4), and is delivered in [PR #26](https://github.com/techrote/USBaudio-ESP32S3/pull/26).

The engines produce stereo audio locally. Their USB interface is an ordinary UAC2 recording endpoint, at fixed 48 kHz and PCM16. When the host opens its recording stream, the default firmware starts a deterministic demonstration and cycles through patches every 24 seconds. Standard USB MIDI is an independently built experimental profile. The default UAC-only firmware remains useful without control software.

**Physical USB enumeration, Windows admission, capture continuity, sustainable ESP32-S3 polyphony and composite MIDI operation remain NOT-RUN.** Neither connected SuperMini was accessed. The separate USB-UAC-001R transport work and effects lane were not modified. Build evidence is recorded separately from hardware evidence in the [qualification record](QUALIFICATION.md).

## Choose an instrument

| Identity | Instrument and source | Independent architecture | Patches | Configured capacity |
| --- | --- | --- | ---: | --- |
| SYN-01A | [Copperline](../../specimens/synth/SYN-01A-subtractive/) | Two oscillators with polyBLEP saw/pulse options, resonant TPT lowpass, amplitude/filter ADSRs, LFO | 5 | 8 voices |
| SYN-01B | [Prismatic](../../specimens/synth/SYN-01B-wavetable/) | 32-bit fixed-point phases, original signed-16-bit spectral tables, seven harmonic banks, interpolation and morphing | 5 | 8 voices |
| SYN-02A | [Phase Garden](../../specimens/synth/SYN-02A-phase-garden/) | Four operators and four phase-modulation routings, interpolated sine, feedback, operator envelopes | 5 + sine reference | 6 voices / 24 operators |
| SYN-03A | [Modal Glass](../../specimens/synth/SYN-03A-modal-glass/) | Complex damped resonators, material-dependent partial distributions, SoA object state | 5 + one-mode reference | 4 objects / up to 64 modes |
| SYN-03B | [String Field](../../specimens/synth/SYN-03B-string-field/) | Passive fractional-delay strings, phase-corrected loop tuning, pick excitation, body coloration | 5 | 6 strings |
| SYN-04A | [Seed Choir](../../specimens/synth/SYN-04A-seed-choir/) | Seeded cellular/probabilistic event population exciting three-partial recursive oscillators and colored breath noise | 4 | 8 grains / 24 oscillators |

These are compiled configuration limits, **not measured sustainable target polyphony**. Each engine owns its oscillator or feedback structure, allocator, envelopes, presets, sequencing and state. There is no shared voice engine, patch graph, preset schema or modulation matrix. Each specimen opts into a small USB/PCM adapter; its native synthesis implementation has no dependency on another specimen.

## Audition without a board

Download the `synth-audition-31-presets` artifact from the qualification run linked in [QUALIFICATION.md](QUALIFICATION.md). Extract the whole archive, then open **index.html** in Firefox or another ordinary browser. The collection contains 31 stereo WAV files, each 24 seconds: 29 musical patches and two numerical reference patches. Select a patch in an instrument card, then press play. One card plays at a time; there is no autoplay. Individual WAVs open directly in a media player as well.

These are **native/offline renders from the actual engine sources**, not USB captures. The package includes the source commit, per-file hashes, exact seed, render settings, numerical test receipts and independent PCM analysis. Original conservative levels are retained, so compare timbre with awareness that the patches have different loudness. No subjective listening evaluation is claimed.

Reproduce from repository root in a Linux/POSIX environment with GCC and Python 3;
Windows users can use WSL for this native runner. Opening the downloaded audition
collection does not require a compiler:

```sh
python3 -m pip install -r tools/synth/requirements.txt
python3 tools/synth/run_native.py --compiler gcc --flags=-O2 --out out/native --audio --benchmark
python3 tools/synth/audio_analysis.py --input out/native
python3 tools/synth/make_audition.py --input out/native --out out/audition --zip out/audition.zip
```

The renderer also repeats a complete preset with 47-frame and 128-frame blocks and requires identical PCM. Full numerical suites exercise each engine's own independent references and lifecycle. The audio audit separately decodes every WAV, verifies its hash/container/format, and checks bounded peak, RMS, DC and clipping. Its spectral centroid, rolloff and high-frequency energy characterize those performances; they are not substitute aliasing or THD measurements.

## Build one firmware independently

Use **ESP-IDF 5.5.6**, exact commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`. Each firmware directory contains its dependency lock. TinyUSB is **0.19.0~3**, registry component hash `a40b7f67df6ac254a4afd96c6401cc56f2059ae747d6d7e66b568bca53ad0edc`. Hosted builds check both identities. The build assumes 4 MiB flash, 240 MHz CPU and internal RAM; PSRAM is disabled. No radio stack or analog hardware is required.

For example, from the repository root in an activated IDF shell:

```sh
bash specimens/synth/SYN-01B-wavetable/firmware/build.sh uac
# Separately compiled, experimental composite variant:
bash specimens/synth/SYN-01B-wavetable/firmware/build.sh midi
```

In a Windows ESP-IDF PowerShell environment:

```powershell
& .\specimens\synth\SYN-01B-wavetable\firmware\build.ps1 -Profile uac
```

Replace that one specimen directory to build another. A build does not flash anything. The `uac` and `midi` profiles use separate build directories and sdkconfig files. Standard GitHub-hosted Linux runners compile all twelve combinations, extract their actual ELF descriptors, validate endpoint/class topology and package the results. Every package includes application BIN/ELF/MAP, bootloader, partition table, sdkconfig, dependency lock, generated flashing arguments, source identity, hashes, size report and relevant dependency licenses. No installed IDF runtime or local board is assumed for native numerical tests.

## Perform with the optional MIDI profile

Only cable 0, **MIDI channel 1**, is admitted. This is ordinary USB MIDI 1.0; it does not require a DAW plugin. In a host application, send notes to the board's **MIDI output destination**, while recording audio from its UAC input. The firmware consumes MIDI sent from the host. Its composite descriptor also includes a MIDI IN endpoint, but the instrument does not generate an outgoing MIDI performance. Device and host class admission must still be physically evaluated.

| Message | Behavior |
| --- | --- |
| Note On / Note Off | Play the selected engine; velocity zero is Note Off. First live Note On fades out the demo, then starts live playing. |
| Program Change | Select preset by zero-based index, modulo that engine's preset count. Stop automatic patch cycling and retain the current demo/live mode. Engine changes occur after a short fade; following note events retain order. |
| CC 120 or 123 | Transport panic: stop demonstration/live voices and discard queued old note commands. |
| CC 119, value 0 | Restart the selected preset's deterministic demo without automatic preset cycling. |
| CC 119, nonzero value | Restart deterministic demo with 24-second preset cycling. |
| Other CCs | Forwarded to the selected engine; see its README for sustain, brightness, modulation, density or material controls. |

Pitch bend, pressure, SysEx, MIDI clock synchronization and multi-channel performance are not implemented in this first profile. Unsupported/malformed packets are rejected. A bounded 64-event queue and a maximum 16 incoming packets per polling iteration limit work. Overflow requests panic so a dropped Note Off cannot leave a sustained voice. There is no sample-accurate USB MIDI timestamp claim; host scheduling, endpoint service, the PCM queue and handover fades contribute latency.

Each capture start, reopen or active-stream resume restarts the currently
selected preset's demo with automatic patch cycling, even if the previous
stream was in live mode or had been panicked. The first new Note On returns to
live playing. Within an unchanged stream, panic leaves the demo disabled until
CC119 or a lifecycle restart; fresh Note On events can still play live.

## Transport and memory choices

The original TRN-01 source inspected was PR #23 at `4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073`. It was build-qualified but physically unqualified at inspection. No code on its active branch was changed. This collection uses an isolated TinyUSB capture-only adapter, with an explicitly different scheduling contract: generated sample time follows host IN service, 48 stereo sample frames per 1 ms USB packet. It has no independent ADC/I2S sample clock to reconcile. Its UAC2 clock is fixed at 48 kHz and declared synchronized to USB SOF. Microsoft documents support for synchronous IN and fixed-frequency clocks; this is an implementation basis, not proof of this firmware's Windows admission.

| Resource | UAC only | UAC + MIDI |
| --- | --- | --- |
| Configuration descriptor | 145 bytes, 2 interfaces | 245 bytes, 4 interfaces |
| Active non-control endpoints | `0x81` synchronous isochronous IN, 192 bytes/ms | Same UAC IN plus `0x02` bulk OUT and `0x82` bulk IN, 64 bytes each |
| PCM bytes per second | 192,000 | Same, plus event traffic |
| Conservative DWC2 FIFO screen | 140 / 256 words | 156 / 256 words |
| Playback audio / feedback endpoint | None | None |
| UAC software FIFO | 768 bytes | 768 bytes |
| Producer packet queue | Eight complete 192-byte packets plus epoch tags | Same |

FIFO numbers are derived from the identified TinyUSB allocator and include a conservative 14-word DMA metadata reservation. Actual register allocation and bus admission are NOT-RUN. The descriptor validator checks actual linked bytes, including stereo FL/FR maps, zero-bandwidth alternate, clock/terminal paths, PCM format, master-only volume/mute and the separate MIDI function/jack graph. Negative mutations verify that structural mistakes are rejected.

At stream startup, TinyUSB can schedule initial zero-length IN transfers before
the audio-completion ISR fills its FIFO. These ZLPs are distinct from full
192-byte packets containing zero samples. The ISR is the FIFO's sole writer;
the interface-setting task does not prefill it concurrently. Initial-ZLP
acceptance and time to the first full packet remain physical Windows startup
qualification gates.

One DSP task owns all engine state; the audio transmit interrupt callback transfers complete already-produced packets or counted zero packets on underflow, rather than synthesizing in the callback. Stream epochs reject queued audio from an older open/suspend/reconnect generation. Output conversion handles nonfinite samples and caps the final value at 0.8 full scale. Master volume/mute are smoothed. Preset/demo/live transitions use bounded fades. The PCM queue permits approximately 8 ms of producer look-ahead, before stack and host buffers; **this is not measured end-to-end latency**.

Firmware includes separate counters for isolated render time, event handling, transitions, lifecycle reset and full producer work. Instrument event preparation can be significant, especially modal coefficient generation and string excitation. Sustainable capacity must be judged with full event bursts and USB traffic, not only the sample kernel. Actual on-target counters, interrupt timing, heap/largest block and stack watermarks have not been observed. Native ABI state sizes and target linker-map resources are reported separately.

## Comparisons and retained limitations

Meaningful comparisons include naive versus polyBLEP saw against a finite Fourier reference; wavetable lower-sample/floor lookup versus linear interpolation; actual PM sine tables of 256, 1024 and 4096 points versus libm; a matched 64-mode AoS/SoA recurrence; and fractional versus integer-delay string tuning. Results, exact scopes and limitations belong in [the scoped research note](../rag/SYNTH-POPULATION-001.md). Small-table error failures and local sanitizer-environment failures are retained.

Native timing is a host observation. Compiler vectorization, host SoA speed and requested voice counts do not establish S3 speed or polyphony. Capacity CSVs retain requested notes, active voices before/after, block size, rendered duration, repetitions and timing tails. Requested counts above an engine's capacity exercise stealing; decaying voices can finish during a trial. The adjacent-clock calibration records observer overhead without subtracting it from raw render times. Different algorithms or patches are not ranked as equivalent quality. No S3 SIMD, multicore DSP acceleration, PSRAM speedup, USB capture reliability, wireless expansion or physical listening claim is made.

The next gate is [owner physical evaluation](PHYSICAL-EVALUATION.md), after USB-UAC-001R releases an identified board. Keep this candidate Draft/HOLD until that evidence is reviewed. No automatic merge.
