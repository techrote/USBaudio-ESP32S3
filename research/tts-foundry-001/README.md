# TTS-FOUNDRY-001 research record

Issue: #29. Branch: `tts/tts-foundry-001`. Final disposition is Draft/HOLD.

The first comparison holds the text/phoneme plan, 48 kHz output profile, host corpus and bounded transport policy constant while changing the synthesis mechanism. MICROVOX uses explicit resonant formants; LPC-SPEAK uses an interpolated stable all-pole filter derived from reflection coefficients. Parameter tables are original and do not derive from recorded speech corpora.

Initial host tests are intended to establish determinism, memory safety and computational feasibility only. They do not establish physical ESP32-S3 timing, USB continuity or speech intelligibility. NEUROVOX remains feasibility-first until target memory/compute measurements justify a learned model; POLYGLOT MACHINE is a later performance-language lane.
