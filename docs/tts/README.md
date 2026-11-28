# TTS Foundry

`TTS-FOUNDRY-001` is an issue-scoped embedded speech lane for ESP32-S3. It deliberately compares multiple synthesis strategies under a common bounded text/phoneme test fixture without establishing a repository-wide speech runtime.

Initial candidates:

- **TTS-01 MICROVOX** — procedural source/filter speech using hand-authored formant targets and generated excitation.
- **TTS-02 LPC-SPEAK** — predictive all-pole synthesis driven by hand-authored reflection-coefficient frames and interpolated excitation parameters.

Both cores are portable C11, deterministic, allocation-free after state creation, and independent of USB. The common `support/tts-frontend` is a controlled comparison fixture: bounded English-oriented normalization/G2P plus explicit phoneme input. Future engines may replace it.

The target adapter in `support/tts-uac-cdc` exposes generated speech as class-compliant UAC2 capture at 48 kHz stereo PCM16 and accepts bounded text/control commands over CDC. The DSP task renders ahead into epoch-tagged 1 ms packets; the USB ISR only drains complete packets. No PSRAM is required by the default configuration.

No claim of naturalness or intelligibility is made from host regression tests. Human audition and physical target continuity require separate evidence.
