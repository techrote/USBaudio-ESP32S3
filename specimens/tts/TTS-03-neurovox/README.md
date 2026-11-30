# TTS-03 NEUROVOX - Draft/HOLD
Frozen transport dependency: beb2ec2848fc8a38d6114e6a23272c74b08365f1, run 46262599470 6/6 PASS. No physical permission or execution. Hybrid learned acoustic parameter predictor, not full neural TTS.

Original synthetic teacher: hand-authored 40-phone spectral target table plus contextual interpolation and stress. No human recordings, downloaded weights or third-party dictionary. Training source, generated weights and receipt are original synthetic research material; intended for redistribution under CC0-1.0, subject to repository owner confirmation. Train/test exact phone triples disjoint, each slot covers all 40 phones; generalisation is held-out synthetic context only. Integer SGD; seed 19471 controls randomized identity permutation. Run node train.cjs --check. Static baseline uses same table and stress without context; randomized control permutes identities.

Candidate A: 41x4 INT16 weights, 328 B; B: 121x4 INT16, 968 B, sparse <=16 MACs per control frame at 200 Hz (~3200 MAC/s plus boundaries), no dense activation scratch or runtime model loader. Both candidate/control tables compiled into the research binary. Resonator coefficients updated every 240 samples and at phone boundaries; three recurrences, excitation and noise at 48 kHz. Target estimates are not measured timing. No PSRAM, network, external model loader, or claim of intelligibility. Model is immutable compile-time data.

Native: python specimens/tts/TTS-03-neurovox/qualify.py. Modes 0 contextual, 1 small, 2 baseline, 3 randomized. Firmware mode 0, standard protocol v2, proposed PID 80B3. Exact target timing, acceleration, USB lifecycle, human listening and physical qualification remain gates. No automatic merge or flash.


## Continuation: output conditioning
The learned renderer now applies a one-pole DC blocker and a smooth bounded output knee after the learned resonator mix. This is deliberately post-model conditioning: weights, teacher, training receipt and predictor arithmetic are unchanged. Native qualification requires learned-mode peak <0.90 and zero full-scale samples. The previous qualified head remains the comparison checkpoint; physical loudness/intelligibility remains owner-gated.
