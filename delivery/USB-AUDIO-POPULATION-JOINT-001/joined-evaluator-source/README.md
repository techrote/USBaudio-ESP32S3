# Joined evaluator source package - Draft/HOLD

Population #38 optional offline delivery, consuming Speech #39 tools from 373fc5644c021611356866b55871a7eeb4848653 without source changes. This is a source-only package, not a firmware population, Windows binary or physical acceptance. Source-stage.json retains the exact original recorder provenance. No universal firmware/host graph is imposed.

## Clean extraction
Use the exact delivery commit linked in #38, not a floating branch. From a local Git clone, use git archive --format=zip --output=evaluator.zip <exact-commit> delivery/USB-AUDIO-POPULATION-JOINT-001/joined-evaluator-source. Extract to a new directory outside the checkout and any inherited build configuration. Keep the package directory unmodified. Before executing any scripts, authenticate package-manifest.json SHA-256 and verify_package.py SHA-256 against the issue-linked handoff (trust anchor); hashes alone are not signatures. No CRLF transformation. The verifier rejects missing, extra, changed or case-colliding members, unsafe paths and symbolic links/reparse points. It assumes a stable private extraction, not concurrent adversarial mutation.

From the extracted joined-evaluator-source folder (Python 3.10+):
    python -B verify_package.py .
    python -B -m unittest -v test_verify_package

## Offline separate regression lanes
Use a disposable copy, not the authenticated extraction. Set PYTHONDONTWRITEBYTECODE=1 if desired; all receipts should go outside the package. Python and Node 18+ required. Each suite is distinct and may have its own supported scope.

In population/:
    python -B -m unittest -v test_normalize_trace test_recorder_consistency
In TTS-STATUS-SEMANTICS-001/ (sibling TTS-CAPTURE-RECEIPT-001/ must remain present):
    python -B bind_receipt.py selftest
    node semantics.cjs selftest
    node paired-fixture.cjs
    python -B recorder-interop-fixture.py ../population/normalize_trace.py
    python -B -m unittest -v test_wav_payload_witness
    python -B multiblock-interop.py ../population/normalize_trace.py wav_payload_witness.py

The historical paired regression intentionally retains the old substituted-WAV negative observation; the separate custody witness refuses substitution. Do not treat these as a single full pipeline acceptance or silently overwrite historical results. The combined paired/custody extension remains Speech-owned. Do not treat fixture labels as measured physical device identities.

## Native recorder
Copy recorder/ alone to a fresh Windows build directory, consult its README, verify source-stage.json hashes and run locked .NET 8 restore, Release build and hardware-free --self-check. No device listing, flashing, driver changes or streaming under this software gate. Native compile/self-check and actual NAudio format compatibility NOT-RUN here.

For private immutable real evidence (only separately owner-authorized acquisition), follow the original Population NORMALIZATION and RECORDER-CONSISTENCY docs and Speech TRACE-BINDING and WAV-PAYLOAD-WITNESS docs. Each stage preserves its own refusal and input identity. Do not manufacture STATUS, timestamps or packet rows. Strict recorder FAIL stays FAIL. The package has no upload/network/flash automation, and carries no physical/release or merge authorization. #34 remains the physical ledger.

Author package-verifier tests: 10/10 Linux Python 3.13.5 synthetic unittest methods; actual native Windows and complete extracted production Python execution NOT-RUN. Source files are byte-pinned. Independent review required.
