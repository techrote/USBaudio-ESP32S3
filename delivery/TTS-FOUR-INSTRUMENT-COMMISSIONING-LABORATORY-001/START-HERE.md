# TTS-FOUR-INSTRUMENT-COMMISSIONING-LABORATORY-001

**Software evidence PASS; physical NOT RUN; Draft/HOLD.** Scope extends the existing first-wave delivery without altering its source, artifact, firmware or physical issue ownership. No competing acceptance issue, no rebuild, no flashing, no merge/release. Existing issue [#34](https://github.com/techrote/USBaudio-ESP32S3/issues/34) remains the acceptance ledger.

## Delivery

The full Windows-oriented laboratory ZIP was delivered as an attachment in the commissioning conversation, SHA-256 `833adfd3326099d1929c119218c4a970f7ac01dabcf0edb99dec7beeb4d27d69` (53,367,035 bytes). Source-only companion ZIP SHA-256 `5ade4a1089a93407f6177ca2a3a6613b6a8a04efa4ba6c9e34ff6c1c00d791d1` (51,036 bytes). These are conversation attachments, not Actions artifacts; this branch stores the durable custody manifest, original input reconstruction helper and commissioning handover, not the complete attachment or all its source. Retain local copies.

The original first-wave package remains pinned to [artifact 15319981077](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46284660192/artifacts/15319981077), SHA-256 `2578cbfc49095002e3b39f7dc3a0c3e8ecef287032af60e6a0007881e82383e8`.

Seven original source-pinned archives are listed in manifest.json. Exact-head qualification: first wave 6/6, NEUROVOX 5/5, POLYGLOT 5/5. Downloaded all seven and checked archive digests plus all twelve receipt-selected flash images and 150 receipt-referenced original WAVs in the commissioning session. The two later archives omit source.txt; their exact source identity is in GitHub run metadata and inner receipt. All four have ESP32-S3, 4 MiB DIO 80 MHz, no PSRAM, pinned ESP-IDF 880a203ae603d08a94d06aa01e0d6761958e5e9e and GCC 14.2.0.

## Reconstruction

Extract the source-only attachment into a fresh directory. From its root, use the sibling fetch_inputs.py from this repository (same directory as manifest.json) to obtain the seven exact input ZIPs from authenticated GitHub CLI. No rebuild or substitute archives. Then run `python tools/lab.py verify`, `python tools/test_lab.py`, `python tools/analyze.py` (numpy), and `python tools/lpc_diagnosis.py` to reproduce the source kit evidence. Artifact retention is finite. The reconstruction helper is new, not yet executed against GitHub CLI; the actual archived bytes were separately verified in-session. No packaging CI claim is made.

## Windows sequence

The complete attachment contains START-HERE.md, tools/lab.py, tools/inventory.ps1, tools/commission.py, tools/measure.py, manifest.json, corpus/comparative_corpus.json, templates/authorization.example.json, templates/gates.csv, original native/target archives and separate level-matched WAVs. Run from the root with Python >=3.10.

    python tools/lab.py verify
    python tools/lab.py list
    python tools/lab.py prepare TTS-01-microvox "review MICROVOX"
    powershell -NoProfile -File tools/inventory.ps1 -Output "inventory private"

Prepare only emits review-only argv with an invalid ROM COM placeholder. Inventory only queries Windows PnP/CIM. Before any ROM probe, boot/reset, flash, CDC open, suspend or device experiment obtain explicit owner permission for the exact current physical board and action, verify actual flash capacity/security and preservation requirements. Never infer permission from an earlier COM number or the authorization template. No auto-flash in this kit. Use predecessor recovery guide and exact receipt tuple, read back where permitted, and freshly correlate after re-enumeration. No unrelated device mutation.

With separately authorized selected board, install local dependencies pyserial, sounddevice and numpy. Confirm UAC2 endpoint and CDC belong to the same physical device via fresh Windows PnP ContainerId and exact USB serial/VID/PID. VID 303A, PIDs 80B1, 80B2, 80B3 and 80B4. PortAudio index/name is not an independent endpoint-ID mapping, so local operator must verify it and HOLD if ambiguous. No default-input or shared-mode fallback. Fill private authorization template, including exact firmware hash and allowed test, only with owner approval.

    python tools/commission.py audio-list
    python tools/commission.py run TTS-01-microvox --authorization "private authorization.json" --confirm "BOARD LABEL" --test quick --output "capture MICROVOX quick"
    python tools/measure.py "capture MICROVOX quick"
    python tools/commission.py run TTS-01-microvox --authorization "private authorization.json" --confirm "BOARD LABEL" --test corpus --output "capture MICROVOX corpus"

Repeat with exact specimen ID and fresh authorization. Windows live code remains unexecuted; local review required before device I/O. One persistent CDC session per campaign, protocol v2 ACK+completion, original PCM16 stereo 48k WASAPI exclusive requested, raw capture plus metadata, events, block timestamps. Capture timing is provisional host timestamp mapping, not bus tracing. Quick/corpus only; sustained streaming-to-disk endurance and automated disconnect/queue/alt-setting tests still require local implementation and physical review. Complete >=1800 s per specimen where practical; exact elapsed, samples, counters and adverse events. No host RTF substitution for embedded CPU; CPU percentage unavailable on frozen transport unless independently measured. Use predecessor physical mission and existing issue #34. Record original real capture separate from native WAV, private IDs redacted. No physical gate promotion.

## Software evidence and open gates

Host verifier and ten regression tests passed in Linux container (including spaces in paths, wrong target, corrupt digest, absent device, wrong endpoint, unapproved capture and v2 response matching; synthetic capture witness). Windows-specific PnP/PortAudio, exact physical capture, board recovery, lifecycle, endurance and independent QA NOT RUN. No firmware changed. No corrective successor automatically created. See native-summary.csv and COMPARISON.md.
