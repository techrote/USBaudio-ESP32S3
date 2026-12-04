# USB-INSTRUMENT-RENAISSANCE-001 — additive native studio

Experimental / Draft/HOLD. Source intake: main 596ad69bb15f0238dc2642229acbdc3f1fc816cf (Campaign 016).
Comparison question: can the existing independent engines form one useful
desktop instrument with bounded stereo effects without requiring changes to
their DSP, firmware, USB identities or independent ownership?

## Native behavior

Six original synth engines are linked from their existing C sources, with
compile-time symbol renaming only; their global state remains independent.
All original native preset names are discovered from the engines. No browser
or substitute sound engine. Four original PCM16 stereo effects are available
in fixed order: FX-08 -> FX-07 -> FX-06 -> FX-05. Each has three presets
and an exact disabled path. An input-only graph route accepts stereo PCM16
without quantization when unity gain and effects disabled. Mixed input is
not currently wired to a live audio-input device in the studio.

Only one graph and one active synth per process; a single serialized owner
must perform configuration and processing. No dynamic graph allocation,
locks or file I/O in render. 48/96/192-frame blocks at 48 kHz; generation
fencing rejects stale MIDI and rendering. MIDI channel 1, Note On/Off,
velocity-zero, CC and panic. Donor CC support differs by engine. CC1,
CC7, CC64, CC71 and CC74 are sent unchanged; unsupported controls may be
ignored by donors. FX preset changes and instrument changes are not claimed click-free.
Independent pre-FX gain and 0–8x post-FX trim have bounded per-frame ramps.
Separate pre/post clip counters do not replace donor internal limiter diagnostics.
Native speech is added at the input of the graph (additive mix, no automatic
synth attenuation); use the gain controls for headroom.

All synth and four effect states are resident; this is a deliberate desktop
comparison, not a claim that the aggregate fits S3 SRAM. Target selection
must eliminate unused engines and measure state, stack and deadline cost
before selecting any embedded graph. No USB descriptors, firmware,
transport or speech-worker source changed. No new USB PID assigned.
No remote compute or radio required. FX-09/10/11, live input, arbitrary routing, NEUROVOX, POLYGLOT and hardware-control mode are deferred, not simulated. Save/Load setup persists a validated versioned local instrument/patch/gain/modulation/trim/FX file (explicit replacement of instrument-setup.txt). Speech text is not persisted. Source rights follow the existing repository donors; no additional third-party DSP copied.

## Vocal component
MICROVOX and LPC-SPEAK are original procedural/predictive implementations consumed from the immutable PR #30 head 9cd0da547a74dfa92235605954a102ef903cb6e7, with the original frontend, by exact Git blob copy. See speech-donor/PROVENANCE.md. UI submits at most one asynchronous generation job, text or phoneme input capped at 95 chars and six seconds, pitch +/- 1200 cents; the worker returns bounded PCM and the audio-service owner mixes only matching generation/serial results. Panic/restart discard obsolete results. No synchronous TTS in the block renderer. The two engines remain independent; human intelligibility and target resource/deadline behavior are not qualified.

## Build and evaluate

From this directory, with CMake >=3.20, GCC/G++ or compatible compiler:

    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build --config Release
    ctest --test-dir build -C Release --output-on-failure

Linux: build/instrument-evaluate benchmark or audition AUDITIONS.
Windows (MinGW-w64): build/InstrumentStudio.exe and
build/instrument-evaluate.exe (for multi-config builds, see Release/).
Native executable has no dependency on an attached ESP32-S3.
Windows desktop uses waveOut shared system playback, not WASAPI exclusive
or S3 transport. MIDI input uses WinMM channel 1, with separate local and MIDI note ownership.
The MIDI endpoint is closed, pending short messages discarded and reopened
on engine/patch restart. Panic clears synth and effect tails in the graph;
already queued playback can still be audible for up to its queued duration.
GUI scheduling is
best-effort, not a target deadline witness. Audio is stopped and queued
buffers discarded before engine/preset changes. Recording retains at most
30 seconds of generated PCM in pre-reserved memory, not a device-loopback
capture. No host driver installation.

Test output records actual graph execution, all donor presets, every
PCM16 input code and four effect families with three presets each.
Each synth patch is compared against its direct donor rendering, with exact
dry PCM comparison and 48/192-frame partition identity required.
Benchmark reports 512-block distributions for six engines, 1/2/4 ms
blocks, requested 1/4/8 notes and dry versus four-effect chain. It includes
conversion and graph diagnostics but not OS audio I/O. Audition produces original short chord performances, dry and two-effect variants with explicit 4x post-trim, and eight text/phoneme/pitch voice WAV files. Tests include voice generation bounds, determinism, pitch contrast, invalid input, graph input and setup roundtrip.

## Evidence boundary

At source publication the new graph is IMPLEMENTED / NOT-RUN until an
actual build and test receipt exists. Historical donor qualification is
not this integration's qualification. Windows interactive listening, device MIDI/UAC, human speech intelligibility and S3 target build/timing remain NOT-RUN. Do not install or flash
firmware, alter eFuses, access serial ports, merge or change existing
physical assignments. The existing evaluator #42 remains untouched.

Physical next campaign (separate owner approval): establish bounded
single-engine target footprint; allocate a new repository-local identity
with active owners; verify compiled descriptors and pinned target image;
then test enumerated MIDI/UAC, exclusive and shared audio, exact continuity
oracle, block timing under USB load, generation/CC120/123/reconnect/suspend,
and recorded musical response. No automatic installation or flash.

## Selected S3 compile candidate

The separate embedded/ project compiles only Phase Garden and the compact FX-08/07 chain without PSRAM, with a reusable bounded graph and finite diagnostic app. It has no USB descriptors, hardware I/O or assigned PID. Its native test is independent of the six-engine desktop graph. The exact pinned ESP-IDF build emits size reports and image hashes; no physical execution or UAC claim. See embedded/README.md.
