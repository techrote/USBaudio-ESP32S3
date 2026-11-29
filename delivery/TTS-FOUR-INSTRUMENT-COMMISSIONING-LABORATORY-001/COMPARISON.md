# Native evidence (not hardware)
17 common items per engine, 48 kHz PCM16. Analyzer sanity PASS: 500 Hz, 8 kHz and silence. FFT 2048 Hann, hop 1024, one-sided squared magnitude, pooled spectral power; median per-item above 4 kHz. Original RMS reproduced. Different centroid convention accounts for small prior-report differences.

LPC-SPEAK: source recurrence a_i=prev_i+k_m*prev_(m-i), synthesis y=excitation*gain-sum(a_j*history_j), internally consistent plus-sign denominator. Selected AA/IY/UW coefficients maximize static response at 24kHz. White impulse-spectrum >4k: 95.156%,96.766%,94.918%. Max pole radius across sampled interpolations among AA/IY/UW/S/PAU: 0.978285. This is subset/static stability evidence, not time-varying production proof. Sparse pulse excitation is broadband; no explicit high-pass/anti-alias filter in render loop. Derive coefficients from intended target-rate vocal resonances; test isolated production vowels, impulse/noise, fricatives, interpolation, spectral contrast, bounded state and controlled A/B before any change. Do not blindly flip signs or low-pass. No firmware correction or new CI initiated.

NEUROVOX binding uses NV_LEARNED, synthetic teacher integer parameter distillation. Native output explicitly clamps at +/-0.95; 19704 of 2953452 common corpus samples reach absolute >=0.94995. Small/static/random controls: 8224/42803/27279 respectively. No full-scale PCM clip. Pre-limiter and independent holdout diagnosis still open; no natural-voice claim.

POLYGLOT firmware uses shared frontend + compiled BASE; native Vesper/custom profile evidence retained but live CDC upload and language switching unimplemented. HOLD capability; separate bounded validation/transaction/supersession review if undertaken.

Original archives retained, no normalization of evidence. Separate audition set uses one pooled gain per engine to RMS .04; no clipping. No listening/intelligibility result or physical capture. No merge/release.
