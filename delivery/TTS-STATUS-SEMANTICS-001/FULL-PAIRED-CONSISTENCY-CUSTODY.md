# Coherent full paired recorder / STATUS / custody successor (Draft/HOLD)

This additive fixture extends immutable `full-paired-custody.py` (blob `3e57b6cbe00b2f2ffdc0166951faf8bfa17f1f88`). It retains the original six-packet positions, flags, integer clock conversion, valid synthetic STATUS and confidence assertions, but supplies zero bytes for the SILENT packet, correct historical recorder counters and a PASS recording disposition with a decisive **strict FAIL**. No owner capture, device, firmware or physical qualification is claimed.

## Executed subset

`coherent_paired_recorder.py` and `coherent-paired-recorder-receipt.json`: 20/20 controls in Linux Python 3.13.5 against exact Population blobs, reconstructed locally and checked with Git blob hashes. Four corrected identity labels, six packets and 48 frames each. CLI normalization, consistency, forged strict PASS, forged counter, independently rehashed nonzero SILENT and exact restoration checked. The receipt applies only to the recorder-side helper, not the complete successor.

## Reproduce

From this directory, with the original immutable Speech dependencies in their relative locations and a local directory containing Population's exact `normalize_trace.py` and `recorder_consistency.py` (source commit `162f6ac1539e6253e534ac39f192558ea2a656ed`, under `delivery/USB-AUDIO-POPULATION-JOINT-001/recorder-trace-overlay`):

```powershell
python coherent_paired_recorder.py <population-directory>
python full-paired-consistency-custody.py <population-directory>/normalize_trace.py
```

Both programs check source pins. The full successor is an implementation candidate **NOT RUN** in this invocation (local GitHub DNS unavailable; only the two Population source files reconstructed). It adds a consistency admission, strict verdict/counter refusal and complementary matching-but-nonzero-SILENT control to the original full paired test. Expected 48 controls (12 per identity); do not count as passed until actual execution. Existing semantic/custody and joined consistency receipts remain distinct historical evidence. Independently review the new candidate before incorporating into Population's next package. No changes to any prior fixture, firmware pin or Population-owned branch. Physical, deployment, release and independent acceptance HOLD.
