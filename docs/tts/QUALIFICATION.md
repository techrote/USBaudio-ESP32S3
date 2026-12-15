# TTS-FOUNDRY qualification contract

## TTS-03 NEUROVOX identity gate

The candidate advertises VID/PID `303A:80C3`, a repository-local provisional lab identity. The shared target-receipt validator checks the compiled ESP32-S3 application image for exactly one matching device descriptor and the authenticated 211-byte UAC2+CDC configuration descriptor. The PR #35 workflow runs the receipt parser's positive and negative tests and produces a receipt from the exact firmware build. This does not establish an external USB allocation or on-wire enumeration. Physical qualification is **NOT-RUN**; keep the specimen Draft/HOLD until its separate physical and owner-acceptance gates are completed.

## Frozen TTS-FOUNDRY-001 baseline

The software-qualified predecessor remains source `e80988311bfea407d6890373a3244b7d446f9678`, hosted run `46186105911` (5/5 PASS). Its evidence must remain addressable even when PR #30 advances through corrective commits.

## Corrective software gates for TTS-FOUNDRY-002

Before another physical campaign:

1. Build the shared frontend and both portable synthesis cores with strict GCC and Clang.
2. Run deterministic, malformed-input, range, finite-output and bounded-state tests.
3. Run the production `transport_core` simulation for command admission/completion, queue pressure, overlong lines, partial CDC writes, session rotation, incomplete lines, old-session response rejection, utterance-generation invalidation and repeated wraparound.
4. Run the transport producer/consumer stress test under ThreadSanitizer in addition to the normal ASan/UBSan lane.
5. Verify the audio SPSC queue rejects both obsolete stream epochs and obsolete utterance generations without producer-side consumer-index mutation.
6. Render the common corpus with both engines and retain WAV hashes, peak/RMS, duration and host real-time factor.
7. Build each ESP32-S3 firmware with pinned ESP-IDF 5.5.6 / TinyUSB 0.19.0~3 and PSRAM disabled.
8. Derive the physical flash tuple from ESP-IDF `flasher_args.json`; do not treat unrelated compiler-probe `*.bin` files as firmware images.
9. Retain target binary hashes, sizes, exact source SHA, toolchain metadata and the copied offset-addressed flash tuple.
10. Validate the compiled application image contains exactly one expected VID/PID device descriptor and one authenticated 211-byte UAC2+CDC configuration descriptor. MICROVOX and LPC-SPEAK use provisional repository-local PIDs `80C1` and `80C2`; reject old `80B1`/`80B2` images. Treat a commented-out `CONFIG_SPIRAM` setting as disabled when checking the no-PSRAM profile.

The target-receipt validator has native negative tests for unexpected, missing, duplicate and truncated descriptors/configurations, unknown specimen names, and enabled versus disabled PSRAM settings. Fixture tests verify mapped flash-image offsets, sizes, hashes and copies, exclude an ABI-probe binary outside the mapping, and reject missing mapped images. The tool copies only entries named by `flasher_args.json`; the physical evaluation step must verify that the mapped tuple includes the images required for the identified board and operation. These software checks qualify receipt parsing only; they do not prove on-wire enumeration or external VID/PID allocation.

PR #36 POLYGLOT uses the shared validator's expected VID/PID `303A:80C4`; `80C4` is a repository-local provisional identity. Its workflow runs the descriptor and configuration negative tests and audits the exact compiled application image. TTS-04 physical qualification remains **NOT-RUN**.

## Lifecycle invariants

- Engine state has one owner: the synth/control task.
- Application audio has one producer and one USB consumer.
- Stream epoch invalidates PCM across UAC stop/start and suspend/resume.
- Utterance generation invalidates PCM across `CANCEL`, successful `SAY`/`PHON` replacement and terminating control-session changes.
- Session IDs prevent queued commands, completions, partial input and unsent application responses from crossing into an unrelated CDC session.
- The USB task owns the final transmit queue and retains bytes across partial TinyUSB CDC writes.
- A lifecycle cancellation request names the generation it targets; it may not cancel a newer utterance that overtook it.

## Physical gates — NOT RUN without issue-specific owner authorization

Authorization from another mission, board or historical COM number does not transfer. Reidentify the intended ESP32-S3 read-only and record its current USB/serial identity before any write.

For each exact MICROVOX and LPC-SPEAK binary on the authorized board:

1. Verify the `flasher_args.json`-derived app/bootloader/partition tuple and record the actual flash command plus read-back/provenance evidence where practical.
2. Enumerate the intended composite UAC2 capture + CDC device on Windows and record interfaces/endpoints.
3. Exercise `SAY`, `PHON`, settings, `STATUS`, `CANCEL`, malformed input, overlong lines and command-queue pressure through the delivered host utility.
4. Capture the common corpus from the actual UAC endpoint. Never substitute host-rendered PCM.
5. Measure first-audio latency, admission-to-completion latency, cancellation acknowledgement latency and host cancellation-to-silence latency. Preserve the distinction between application invalidation, TinyUSB/USB FIFO residency and already delivered host audio.
6. Measure packet continuity, short FIFO writes, underruns, target render timing distribution, render-budget utilisation, heap/largest block and both task stack high-water marks.
7. Exercise repeated phrase replacement, cancellation/restart, UAC alternate settings, disconnect/reconnect and suspend/resume. Confirm stale-session commands and stale-generation PCM do not escape.
8. Sustain actual device speech playback/corpus cycling for at least 30 minutes per engine where conditions permit, preserving failures rather than weakening the gate.
9. Retain original USB-captured WAV files. Automated transcription is an explicitly labelled proxy, not human intelligibility evidence.
10. Conduct separate listening assessment for pronunciation, consonant/vowel contrasts, diphthongs, pauses, stress, LPC interpolation stability, clipping and musical vocalisations.

## Comparative metrics

Report host and target scopes separately: source SHA, engine state bytes, firmware bytes/flash, heap and stack, render timing buckets and deadline misses, render-budget utilisation, first-audio latency, cancellation latencies, underflow/discontinuity counters, lifecycle/session counters and corpus-specific audition notes. Do not rank engines on throughput alone.

If physical access or specific board authorization is unavailable, the correct disposition is **software-qualified Draft/HOLD with physical gate outstanding**, not an inferred physical PASS.
