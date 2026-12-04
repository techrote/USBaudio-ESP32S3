# TTS-04 POLYGLOT MACHINE — Draft/HOLD

POLYGLOT is an original, programmable phonology and vocal-instrument specimen in issue [#32](https://github.com/techrote/USBaudio-ESP32S3/issues/32) and PR [#36](https://github.com/techrote/USBaudio-ESP32S3/pull/36). It extends the software-qualified TTS transport dependency from PR #30 without changing MICROVOX or LPC-SPEAK.

The engine generates a 48 kHz mono voice from 24 additive harmonics, interpolated openness/frontness/rounding, voicing, amplitude, and an explicit phone plan. The original BASE-ASCII profile uses rough English-oriented rules and is not competent English TTS. Vesper is an invented phonology. Profile data, rules, and example text are original; no third-party dictionary, recorded speech, or copied speech corpus is used.

## Profile compiler and runtime

PGP1 profiles use a 12-byte header, up to 48 phone records and 64 grapheme/rule records, exact lengths, and CRC32 over the body. The compiler rejects duplicate JSON keys and unsupported or out-of-range fields. The runtime validates a complete candidate profile in temporary state and replaces the active profile only after a complete valid upload while idle. CRC detects accidental corruption; it is not authentication.

The target-side control extension is specimen-local:

- `PGBEGIN <bytes>` opens a bounded upload of 12 through `PG_BYTES` bytes.
- `PGDATA <hex>` appends at most 160 decoded bytes per command.
- `PGCOMMIT` validates the full PGP1 profile before activation.
- `PGABORT` discards an open upload.
- `PGSTATUS` reports the active profile and upload staging counters.
- `PGSAY <text>` uses the active profile’s grapheme rules.
- `PGPHON <tokens>` accepts the active profile’s explicit phoneme symbols.

The shared `SAY` and `PHON` commands keep their original common inventory and behavior after a custom profile is uploaded. A separate compiled-base engine handles those commands; `PGSAY` and `PGPHON` use the active custom profile. This costs additional static engine state, included in the firmware's `STATUS state_bytes` value. All commands start playback through the common transport ownership path, so PCM is tagged with the active session and utterance generation. A partial upload is abandoned when `CANCEL` or a CDC control-session change cancels the engine. Starting a shared or custom utterance during an open upload is rejected as `BUSY`. Profile replacement and playback are owned by the synthesis task.

The included Windows host uploader compiles and sends a profile through one explicitly selected CDC port. It requires protocol-v2 admission and matching completion IDs, checks every returned operation and byte count, bounds each read by the remaining command deadline, restores the port timeout, and stops without retrying or sending an abort command after an ambiguous exchange. A complete, matched device `ERR` is synchronized; only then may it send `PGABORT` to clear an open upload.

## Reproduce the software qualification

Use the pinned ESP-IDF 5.5.6 / TinyUSB 0.19.0~3 environment from the repository workflows. The firmware is ESP32-S3, no-PSRAM, and 48 kHz UAC2 capture plus CDC. Run from this directory:

```powershell
py -3.13 -B -m unittest -v test_upload_profile.py
py -3.13 -B qualify.py
```

The seven uploader tests cover successful transfer and exact acknowledgements, missing admission and mismatched completion IDs, a partial `OK` line, a response arriving after the deadline, a synchronized device error, and a wrong command response. `qualify.py` also runs the existing native renderer/reference checks and compiles the actual TTS transport adapter, POLYGLOT firmware binding, and synthesis engine together against host USB/RTOS doubles. That native witness covers custom utterance ownership, profile upload/commit and CRC refusal, Vesper phonology changing generated PCM, common SAY/PHON behavior after a distinct profile upload, and partial-upload cleanup after CANCEL, simulated DTR change, and USB disconnect/reconnect. These checks exercise production C logic with host doubles; they do not establish physical USB delivery or target runtime timing.

The exact-head workflow builds the no-PSRAM ESP32-S3 image and runs GCC, Clang, sanitizer, and Windows native qualification. Treat the resulting artifacts and hashes as the build receipt for that exact source commit. A green build or callback witness is not a physical audio result.

## Windows / device evaluation boundary

The base USB device descriptor defaults to VID/PID `303A:80C4`. `80C4` is a repository-local provisional identity, not an external vendor allocation. The shared target receipt checks the compiled application image for the expected device descriptor and authenticated UAC2+CDC configuration descriptor; use a receipt and firmware artifact from the same exact successful PR #36 workflow head.

Physical qualification is **NOT-RUN**. No physical upload, USB capture, Windows enumeration, human audition, target deadline, heap/stack, or intelligibility result is claimed by this specimen. Do not flash or select a device based on the provisional PID alone; follow the issue-specific owner evaluation plan above after the exact artifact and board are authorized.

Physical testing remains under issue [#34](https://github.com/techrote/USBaudio-ESP32S3/issues/34). Only after a specific board, firmware artifact, and test are authorized and positively identified:

1. Verify the selected Windows device and corrected VID/PID against the installed artifact; do not select by COM number alone.
2. With the already installed pinned `pyserial==3.5` dependency, upload the original Vesper profile without flashing firmware:

   ```powershell
   py -3.13 -B upload_profile.py --port COMx --timeout 2.0 profiles/vesper.json
   ```

3. Use the authorized persistent CDC control utility to issue `PGSTATUS`, `PGSAY kh`, `PGPHON KHA`, and `CANCEL`; retain the exact transcript and raw UAC capture under #34. `PGSAY kh` should resolve to the Vesper `KHA` rule; the result is a functional control check, not an intelligibility assessment.
4. Capture stereo PCM16/48 kHz from the selected UAC endpoint, verify continuity and profile identity, then repeat after cancel and USB reconnect. Record failures and partial evidence as such.

The upload is volatile and returns to the default compiled profile after reset. Do not install audio drivers, flash, reset, or change global Windows audio settings as part of the host-only checks. MIDI and live performance controls are not implemented. No target latency, CPU, memory, or speech-quality claims are made.
