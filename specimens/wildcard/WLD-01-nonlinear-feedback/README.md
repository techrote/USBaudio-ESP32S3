# WLD-01 — Knotfield nonlinear feedback instrument

**State:** host implementation and deterministic witness; Draft/HOLD. Physical USB audio and ESP32-S3 execution are NOT-RUN.

Knotfield is a self-contained stereo feedback instrument for exploring a short, struck noise burst through four cross-coupled delay loops. It renders a PCM16 WAV directly on the host. It has no USB, driver, network, analog audio, or firmware dependency; this specimen is intended to provide a useful audible WLD-01 implementation and a reference behavior that can inform a later embedded port.

## Signal and safety contract

- Four delay lines use 48 kHz reference lengths 1783, 2267, 2837 and 3433 samples. Their greatest common divisor is 1, reducing shared periodic repetition. Other supported rates scale these lengths by integer rounding.
- The lines are mixed through a normalized 4×4 Hadamard matrix. Feedback is globally bounded to 98%.
- A one-pole damping stage controls the returned signal. The nonlinear path blends a bounded rational soft saturator with clipped linear feedback. The matching linear control uses the same seed, input, loop state and parameters with only saturation blend set to zero.
- `pluck` is seeded noise with a linearly decaying 1–100 ms envelope. `noise` is a constant-level seeded burst for the selected duration. `impulse` is a one-frame deterministic stereo-symmetric strike.
- All signal-path values are signed Q15 integers; final stereo PCM is signed little-endian 16-bit. Output is limited to ±26214 (80% of positive PCM16 full scale), and output gain cannot exceed 40%.
- Feedback cannot exceed 98%. The engine scans internal delay/filter state after excitation; when every value is at most 64 Q15 counts it clears and latches to exact silence. This defines a deterministic finite tail; the latch is a noise-floor policy, not an analog decay claim.
- `mute()` immediately clears state and emits exact zero. This hard mute may click if used on a nonzero sample; it is an explicit stop control, not a click-free envelope. `trigger()` clears prior state and restarts the selected deterministic excitation.

This is a batch renderer, not a live instrument interface. Parameters are selected per render. Its hard limits are conservative digital numeric bounds; listen at a low host volume.

## Run and test

Requires Python 3.13 or newer and the standard library only.

From this directory:

```powershell
python -B -m unittest discover -s . -p 'test_*.py' -v
python -B render.py
python -B verify_render.py `
  --receipt evidence/wld01-knotfield-seed42-4s.json `
  --expected examples/wld01-knotfield-seed42-4s.wav `
  --generated examples/wld01-knotfield-seed42-4s.wav
```

Example renders:

```powershell
python -B render.py --excitation pluck --excitation-ms 100 --seed 42 --output examples/pluck.wav --receipt evidence/pluck.json
python -B render.py --excitation impulse --feedback 98 --damping 100 --output examples/impulse.wav --receipt evidence/impulse.json
python -B render.py --excitation noise --mute-at-ms 1500 --output examples/noise-muted.wav --receipt evidence/noise-muted.json
```

Useful controls are `--excitation {noise,impulse,pluck}`, `--seed`, `--feedback` (0–98), `--damping` (1–100), `--saturation` (0–100), `--output-gain` (0–40), `--excitation-gain` (0–100), `--excitation-ms` (1–100), `--sample-rate` (8–96 kHz), `--seconds` (1–30), and `--mute-at-ms`. The receipt includes output hashes, signal metrics, a matched linear comparison and a maximum-feedback tail probe. Wall time is host Python render time only; it is not a firmware execution-time or audio-device latency measurement.

## Qualification scope

The committed example is stereo PCM16 at 48 kHz, 192,000 frames / 4 seconds. The verifier recomputes the nonlinear render, its matched linear control, the comparison metrics and the tail probe, then checks the committed and newly generated WAV hashes and PCM bytes. Unit tests cover bounded output, deterministic seeds, nonlinear separation, the pluck envelope, maximum feedback tail handling, mute/retrigger, and invalid parameter rejection.

See the [machine-readable host receipt](evidence/wld01-knotfield-seed42-4s.json) and [WLD-01 research note](../../../../docs/rag/WLD-01-NONLINEAR-FEEDBACK.md). Host execution is not a target or physical audio qualification. No USB enumeration, DAW routing, ESP-IDF build, firmware artifact or physical board trial is claimed.
