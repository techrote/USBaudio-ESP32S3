# Multi-block normalization / WAV custody regression — Draft/HOLD

Executed 2026-12-01, Linux Python 3.13.5, against the actual source blobs recovered from immutable repository refs (direct Git DNS unavailable). This is additive; preserve previous full pipeline and custody receipts. From this directory:

    python multiblock-interop.py /path/to/normalize_trace.py wav_payload_witness.py

Adapter: Population commit 759e8ce0204342494f00178772d65e3ea818c8a3, delivery/USB-AUDIO-POPULATION-JOINT-001/recorder-trace-overlay/normalize_trace.py. Witness: Speech b8c9beafb7e94f47de05f152ac53942ffce465af. Script refuses dependency blob mismatch. Expected output: multiblock-receipt.json.

Four matched identity/length scenarios (not a Cartesian product), 1 MiB minus 4, exactly 1 MiB, 1 MiB plus 4 and 2 MiB plus 4 bytes. 2734 synthetic packet rows total. Actual adapter CLI writes log and receipt; custody CLI consumes that receipt. Independent Python wave readback and single-byte independently rehashed substitutions at first, last and first-block boundary bytes exercised. Four normalization successes, four custody successes, twelve custody refusals (20 subprocess invocations). Original adverse recorder verdict preserved. Two earlier larger campaign attempts timed out before producing complete receipts; no PASS counted for those. Final bounded four-case campaign completed.

Scope: synthetic PCM and identity labels; CDC is explicitly not a valid STATUS transcript. This is not an intake/binder/semantic/trust rerun, full four-engine firmware test, native recorder output, or physical proof. Continue full paired pipeline extension separately. The exact staged Population recorder DirectWasapiCapture.cs at 162f6ac1539e6253e534ac39f192558ea2a656ed, lines 284–289, writes the same captureStorage range to raw FileStream and NAudio WaveFileWriter; source-level compatibility expectation only. Native .NET/NAudio output and self-check remain NOT-RUN. No change to existing tools, firmware, artifact pins, or physical HOLD. Independent review required.
