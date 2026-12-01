# PCM/WAV equality witness — Draft/HOLD

Additive response to the same-length rehashed WAV substitution demonstrated by the native interoperability fixture at 70a7437f0366cac81c04ff9ceb77cb831e9294c3. Population owns the recorder/normalizer; this does not modify them. Run on a stable, read-only evidence directory; no device access.

After separately running the pinned normalization adapter (759e8ce0204342494f00178772d65e3ea818c8a3), speech intake, binder, semantic and position-confidence checks, run:

    python wav_payload_witness.py recorder.json normalization-receipt.json speech.json speech-normalized.json

The new optional gate compares every submitted raw PCM byte with the WAV data chunk in bounded 1 MiB blocks, checks full WAV and raw SHA-256 against receipts, checks the original trace and normalized log/transcript hash bindings, and retains the original recorder verdict. Only conventional RIFF stereo 48 kHz PCM16, fmt size 16 or 18 (zero extension) followed immediately by one data chunk, is supported. Other WAV forms or metadata chunks are refused, not transcoded. Exact RIFF extent, block alignment and payload length required. Raw cap 512 MiB; actual complete normalized JSON file cap 32 MiB (includes all JSON syntax and STATUS rows, not just packet JSONL). This is a file-size gate, not a memory-usage guarantee or a predictor of maximum capture duration. Hashes do not establish capture origin. This witness does not replay normalization, authenticate enumeration/firmware, validate STATUS or packet semantics, establish clock alignment, or assert physical continuity. Run the existing gates separately. Success is PAYLOAD-EQUALITY-ONLY / physical HOLD. Failure exits nonzero. No output files are modified.

Reproduce synthetic regression:

    python -m unittest -v test_wav_payload_witness.py

Executed Linux Python 3.13.5 on 2026-12-01: 5/5 unittest methods, including 8 profile cases (four identity labels x two fmt sizes), 8 rehashed WAV mutation refusals, 3 raw mutation refusals, 12 binding mutation refusals, exact 32 MiB boundary admission, +1 byte refusal, duplicate JSON refusal and two actual subprocess CLI cases (success and rehashed substitution exit 2). Synthetic hash-linked receipts deliberately do not satisfy every separate pipeline gate. No full native recorder output or new physical specimen exercised; the preceding 20-case native interoperability receipt remains separate and immutable. Author evidence, independent review required.

Tested Git blobs: witness 061e3c03eafb7ce8e7d18b2be5333ea6f26dda08; test f6ba181e21e63b5b14b799a139fda9321128828b. No new firmware builds or repins. Physical streaming, deployment, release and independent acceptance remain HOLD.
