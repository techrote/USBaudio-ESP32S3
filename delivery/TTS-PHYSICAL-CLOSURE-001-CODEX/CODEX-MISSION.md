# ESP32-S3 — TTS-PHYSICAL-CLOSURE-001 / LOCAL COMPLETION

**Execution:** Local Codex on the Windows owner computer with real USB/serial access.
**Principal repository:** https://github.com/techrote/USBaudio-ESP32S3
**Existing draft PR:** https://github.com/techrote/USBaudio-ESP32S3/pull/30
**Physical gate:** https://github.com/techrote/USBaudio-ESP32S3/issues/34
**Frozen qualified head:** `beb2ec2848fc8a38d6114e6a23272c74b08365f1`
**Tree:** `c9588ad33e058078e8e6457d195b7f980646cf16`
**Qualification:** https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46262599470 — six of six PASS.

## Objective and authority

Execute the remaining owner-hardware acceptance for MICROVOX and LPC-SPEAK, using the accompanying exact hosted firmware bytes and hosted native corpus. Software recovery is already complete; do not restart the TTS programme, rebuild merely for convenience, redesign the engines or implement the two successor engines. Continue working through local qualification and evidence packaging rather than stopping after writing a plan. Physical work is conditional on the actual device being available and on explicit, current, device-specific owner authorization. Preserve Draft/HOLD, do not merge/release. No write, reset, boot-mode entry, live USB experiment, driver modification, eFuse action or flash on any board without the applicable permission. Do not reuse historical COM numbers, board aliases or authorization from PR #28 or another mission. No unattended recovery action on other devices.

## 1. Preflight — no hardware mutation

Read START-HERE.md and qualification.json. Run `python .\tools\verify_package.py --extract .\verified-inputs` into a new directory (or verify an existing extracted set without silently overwriting it). Verify the package and inner checksums. Use the original artifact ZIPs; the native evidence ZIP is not firmware. Verify live state:

```powershell
$Repo = 'techrote/USBaudio-ESP32S3'
gh pr view 30 -R $Repo --json state,isDraft,headRefName,headRefOid,url
gh issue view 34 -R $Repo --comments
gh run view 46262599470 -R $Repo --json headSha,status,conclusion,jobs,url
gh api "repos/$Repo/git/commits/beb2ec2848fc8a38d6114e6a23272c74b08365f1" --jq '.tree.sha'
```

Inspect current ownership, comments and repository rules. If the live head has changed, freeze the supplied candidate as historical evidence; determine whether the owner still wants it or the new head, and never present old firmware as the current head. Do not collide with an active correction. Use isolated worktrees. In a local clone, with clean unrelated work left untouched:

```powershell
git fetch origin refs/pull/30/head
git worktree add --detach <NEW_TTS_SOURCE_DIR> beb2ec2848fc8a38d6114e6a23272c74b08365f1
# From that worktree:
git rev-parse HEAD
git rev-parse 'HEAD^{tree}'
```

`<NEW_TTS_SOURCE_DIR>` is a placeholder; substitute a fresh real path. Read AGENTS.md, docs/EXPERIMENTAL-LANES.md, docs/SPECIMEN-CONTRACT.md, docs/rag/README.md, docs/tts/PROTOCOL.md, docs/tts/QUALIFICATION.md, docs/tts/TTS-FOUNDRY-002-PHYSICAL-HANDOVER.md and the actual serial/corpus tooling. Check the host Python environment, pyserial, .NET 8 SDK, esptool version, free disk and existing recovery tooling. Do not install or change drivers. Use a scoped virtual environment if dependencies are needed; log versions. At least several GiB free is advisable because 30 minutes of stereo PCM16/48 kHz alone is 345,600,000 bytes per engine; raw + WAV + backups and retries need more. Preserve the two artifact archives and source receipt.

Prepare capture tooling from PR #28 strictly as a measurement utility, not as an implementation merge. Inspected tool reference: `12741dfa614b7adc75fc99dfcdf9fa002698ad8e`. Recheck the current PR #28 tool and compare if changed; record the actual exact measurement source chosen. Worktree example (substitute fresh path):

```powershell
git fetch origin refs/pull/28/head
git worktree add --detach <NEW_CAPTURE_TOOL_DIR> 12741dfa614b7adc75fc99dfcdf9fa002698ad8e
# In <NEW_CAPTURE_TOOL_DIR>\tools\usb_audio_capture:
dotnet restore --locked-mode
dotnet build --no-restore -c Release
.\bin\Release\net8.0-windows\UsbAudioCapture.exe --self-check
```

Inspect the tool's exact README/CLI and its self-check before use. Do not import unrelated R3 diagnostic firmware, frame-index assumptions or old board assignments. No active endpoint test yet without authorization.

## 2. Board identification and authorization gate

Run `powershell -NoProfile -File .\tools\inventory.ps1` (read-only), or equivalent PnP/CIM queries. Record locally the actual USB/PnP parent path, device ID, present application and ROM ports, and physical correlation with the specific board the owner identifies. VID/PID alone is not identity when multiple boards exist. Keep full identifiers private. Ask the owner for explicit permission for this exact board and recovery/reset/read operations plus the intended MICROVOX and LPC-SPEAK installations; obtain separate permission if the second installation was not covered. Do not take this package or a historical assignment as consent. If no appropriate device is available, prepare all software/evidence scaffolding, report NOT RUN and stop at the hardware gate.

After permission to probe/reset, identify the chip and flash size using the board-specific ROM procedure and installed esptool syntax. Verify chip ESP32-S3, capacity >= actual 4 MiB baseline, security/encryption state and recovery path before writing. Record chip revision, flash capacity, USB IDs, sanitized alias, app and ROM ports, tool versions and exact commands. Avoid publishing MAC-derived serials. Preserve current firmware via read-only backup where feasible and authorized; confirm backup hash/readability and recovery procedure. If secure boot, flash encryption, inconsistent identity, unsupported flash size or uncertain restoration is found, HOLD; do not bypass security, erase flash, alter eFuses, install drivers or touch other devices. A different board or a lost physical correlation requires fresh authorization.

## 3. Install and evaluate each exact firmware, separately

Verify both artifact/archive hashes and each image again immediately before use. The verifier's `verified-preflight.json` supplies **review-only** command strings; replace `AUTHORIZED_ROM_COM` only with the explicitly authorized ROM port after confirming identity and installed esptool syntax. The frozen receipt is authoritative: `0x0` bootloader, `0x8000` partition table, `0x10000` app; DIO, 4MB, 80m; default reset / hard reset; no PSRAM. The bootloaders differ between engines; never mix files. Use exact tuple, no rebuild. If esptool major-version spellings differ, inspect `--help` and document equivalent flags. Do not silently change the tuple or settings. Retain actual commands, verification logs, hashes and readback where permitted. Reidentify after re-enumeration before opening ports/endpoints. Stop on mismatched descriptors or unrelated PnP parent.

Expected normal application enumeration: MICROVOX VID 303A / PID 80B1 / product `TTS-01 MICROVOX`; LPC-SPEAK VID 303A / PID 80B2 / product `TTS-02 LPC-SPEAK`. Both must provide UAC2 capture, 48 kHz stereo PCM16 and CDC control. Check exact endpoint ID and parent; do not capture the default microphone or select a duplicate by friendly name. Use `--list` and `--probe --device-id` only for the approved device, and keep the raw ID locally. The PR #28 capture utility supports exclusive direct-client PCM16, e.g. after selecting the exact authorized capture endpoint:

```powershell
$Capture = '<actual full path to UsbAudioCapture.exe>'
$Endpoint = '<exact approved private MMDevice ID>'
& $Capture --probe --device-id $Endpoint
& $Capture --device-id $Endpoint --mode exclusive --implementation direct-client --format pcm16 --buffer-ms 10 --seconds 15 --output .\evidence\short.wav
```

Run the recorder concurrently with the serial controller; capture must actually be streaming before issuing speech. Retain its receipts, raw PCM and WAV, not screenshots of meters. Prefer direct exclusive path for physical integrity; label shared-mode captures separately and record mix format/processing. Capture tool's strict source-sequence oracle is for an unrelated R3 diagnostic profile, not these speech engines; do NOT enable `--sequence-oracle true` on speech. Without sequence oracle, that tool's strict disposition may be INCONCLUSIVE even with no observed host anomalies. Report exact counters and source continuity separately; do not redefine INCONCLUSIVE as PASS. If WAV length or host packet counters show defects, preserve adverse evidence and investigate in scope.

## 4. Execute CDC/UAC acceptance campaign

Use the frozen repository `tools/tts/tts_serial.py` and a focused local harness as needed. Open ONE persistent CDC session during command/control/cancellation/corpus tests. One-shot serial invocations close DTR and can cancel the speech they just started. Do not use them for audio measurements or sustained playback. Record ASCII commands, monotonic send/ACK/terminal times, response IDs, error semantics and ordered partial input/TX behavior. The existing utility is a useful interactive controller, not a concurrent burst-pressure or synchronized audio latency measurement harness; implement the missing host-side measurement logic locally with explicit receipts. Keep source/candidate identities unchanged unless evidence proves a software defect. Document any host measurement code and versions.

Run both original eight utterances and the 17-item comparative corpus from `tools/tts/corpus.txt` and `tools/tts/comparative_corpus.json` (also bundled in corpus/). Apply per-item controls, reset defaults between cases, let each utterance finish, capture physical PCM separately with the exact item ID. Test SAY, PHON, RATE 50..200, PITCH -1200..1200, STRESS 50..200, VOICE 0..3, STATUS, CANCEL, HELP; invalid ranges, unknown command, malformed phonemes, unsupported input, overlong line, partial-line abandonment and burst pressure. A four-entry queue may drain concurrently: actually observe bounded BUSY with repeatable pressure, not assume five lines guarantee BUSY. Verify ACK admission and terminal reply correlation, absence of leaked stale replies, no dropped/truncated responses and matching settings. Preserve failures.

Test repeated SAY/CANCEL/restart (at least ten measured trials when practical), replacement while active, CDC close/reopen, partial input before close, USB unplug/replug with owner assistance as needed, suspend/resume, and UAC alternate setting transitions. Control-session replacement should terminate old utterance, commands and replies; stream epoch transitions should pause/resume the utterance with old application PCM invalidated. Verify freshly enumerated ports and endpoints after every physical transition. If the Windows host cannot exercise a particular transition, mark NOT RUN with reason.

Measure first-audio latency, admission/terminal latency and cancellation-to-silence separately. Use a shared monotonic timeline or a calibrated conversion between serial-controller timestamps and WASAPI packet/sample timestamps. Do not compare arbitrary independently chosen clock origins or equate WAV file write time with sample acquisition. Retain raw timestamps and calibration uncertainty; if sample-to-host alignment is unavailable, mark absolute physical latency INCONCLUSIVE. Define onset/silence thresholds and hold duration explicitly, retain waveform/samples and distinguish naturally silent phone/pause segments. Terminal CANCEL means old application-queue PCM invalidated, not recall of TinyUSB/host-buffered samples. Measure endpoint silence; separately report STATUS cancel_app_max_packets and estimated host buffer contribution with uncertainty. Do not treat FIFO capacity as measured cancellation latency.

Snapshot STATUS before/after each trial and at regular intervals during endurance. Record deltas (allow for counter rollover): underflows, fifo_short, stale_audio, audio_push_fail, completion_fail, busy, line_long, stale_cmd/resp/tx, render_calls, render_total_us, render_max_us, render_over_1ms and timing buckets, heap_free, heap_largest, stack_synth, stack_usb, clips. Separate deliberate invalidation during transitions from unexpected steady-state failures. Heap/stack units must follow actual ESP-IDF API semantics. Record packet/frame counts, WASAPI positions/flags/errors, actual duration, silence and source continuity limits. Do not claim USB packet loss from PCM silence alone. Report target deadlines and memory independently of host RTF.

For each engine attempt >=30 minutes of real streaming and sustained corpus cycling, with one persistent control session, real UAC capture, periodic telemetry and commands completing at bounded intervals. Segment if necessary with explicit reasons; record any gaps and do not call segmented capture continuous. Use unmodified 48 kHz stereo PCM16 and preserve raw WAV/PCM with SHA-256; retain long files locally or in approved artifacts, not automatically in Git. Both engines together require at least 60 minutes of actual endurance; do not shorten and relabel. Report partial duration/remaining gates if time/device availability prevents completion.

## 5. Owner listening and completion evidence

Ask the owner to audition both native and separately labeled physical recordings. Record listener/test conditions, intelligibility of ordinary utterances and contrasts, pronunciation issues against plans, musical-vocalisation usability, naturalness and preferences separately. A transcription proxy, if used, is not human acceptance. Do not invent listening results or recommend promotion solely from host PASS. Keep the final firmware installed only as the owner chooses; if restoration is requested and safe/authorized, verify it and report the final state.

Use `templates/physical-receipt.json` for each engine/trial and `templates/gates.csv` as a live matrix, starting with physical gates NOT RUN. Create an evidence directory outside the repository containing inventory (private), sanitized identity, authorization note, firmware and capture hashes, actual flash logs/readbacks, raw WAV/PCM and capture receipts, command/telemetry/timing logs, comparison summary, human audition notes, adverse trial ledger and final installed firmware. Record tool/source/binary identities. For every gate use PASS / FAIL / INCONCLUSIVE / NOT RUN with linked evidence and limitations. Retain adverse results rather than discarding retries. Verify all output checksums. Provide a small owner-audition ZIP and a full physical-evidence manifest/ZIP or approved storage location with links; do not publish raw private hardware IDs, unnecessary serials or oversized audio to Git. Record concise sanitized receipts in issue #34 and PR #30; don't close #34 if any required physical gate remains open. Leave PR #30 Draft/HOLD and do not merge, release or mark Ready. If an actual firmware defect emerges, diagnose and propose a narrowly scoped correction on the existing lineage only after checking active owners; requalify changed exact source before flashing it. Do not rerun historical passing CI unnecessarily. Keep NEUROVOX/POLYGLOT MACHINE as independent research lanes; no changes to those PRs.

Return final per-engine software, physical, endurance and human listening dispositions, remaining owner actions, exact links/hashes, and deviations from this contract. No simulated, native or historical recording may be represented as this mission's physical evidence.