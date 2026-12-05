# UTL-01 checkpoint — 5 December 2026

Disposition: **Draft/HOLD; physical testing stopped for the owner computer reboot.**
This checkpoint does not promote PR #75 or close issue #7. Earlier receipts retain
their original criteria and verdicts; later reassessments remain explicit.

## Implemented work

The source includes the generation-aware microphone handoff, frame-aligned bounded
playback queue, optional queue-diagnostic profile, and native exclusive event-driven
WASAPI renderer. Ordinary UAC audio operates without the host tool.

- The component speaker handoff reused a mutable buffer while notifying a task.
  The isolated queue overlay uses 11 generation-tagged packet slots of 196 bytes,
  retains ownership through the application callback, and counts full/stale/invalid chunks.
- The component compared microsecond timestamps to a documented millisecond setting
  using a factor of 100. The queue overlay corrects it to 1000. This does not by
  itself explain observed sequence reorders.
- Feature Report 3 adds queue/FIFO observations, callback counts/bytes and the first
  valid sequence mismatch. Report 2 periodic status remains available.
- The native renderer primes/writes complete WASAPI buffers from a monotonic source
  offset, verifies source/hash/frame count, and records host QPC event/service timing.
  Required drain wakes and an optional no-submit wait are accounted separately.
  Logging occurs after Stop; waits check the deadline and preserve failure stages.
- ID 3 localization requires ordered control GET_REPORT(Input 2), Feature 3, Input 2
  on a serialized handle. Delayed interrupt arrivals do not prove freshness.
- Strict full-source FAIL remains even when a target prefix passes. Invalid source,
  hash, event accounting, timing, status, identity and generation evidence fail or
  remain INCONCLUSIVE within their declared scope.
- Overlay tests now use a hash-pinned offline fixture with upstream provenance/license,
  replacing ignored managed_components dependencies. Hosted CI builds the baseline
  and both queue profiles, and runs the renderer self-test with SDK 10.0.402.
  New hosted results require verification after push; local success is separate.

## Physical results and boundaries

All observations belong to the firmware, endpoint, host path and workload in each
receipt. They do not qualify other instruments or transports.

| Experiment | Actual result |
|---|---|
| Hosted V5 capture only | 10 s/5 min scoped sequence passes; per-run provenance limits remain |
| Hosted V5 30 min capture | No internal sequence/device-position errors; frozen duration boundary FAIL by 6,229 indexed frames |
| PortAudio blocking/callback playback and duplex | Sequence failures despite some zero host fault counters |
| Earlier six-run drain sweep | Current prefixes: 3 PASS, 1 FAIL, 2 INCONCLUSIVE; full source 0/6 PASS |
| 7/7/1 ms optional-wait campaign | Host 3/3 PASS; target prefix 2/3 PASS; full source 0/3 PASS |
| Three post-reset 7 ms trials | Host 3/3 PASS; target prefix 3/3 PASS; full source 0/3 PASS |

The [post-reset campaign](../evidence/UTL-01/physical/queue-diag-id3-postreset-tailwait7-20261205/README.md)
kept one 487,200-frame stereo PCM16/48 kHz source, with a declared 482,400-frame
target and 4,800-frame guard. Requested/negotiated WASAPI period was 10 ms, buffer
480 frames, with two required drain wakes. Each audio/HID PnP ContainerId binding
was verified, and every direct control generation bracket was stable.

| Trial | Callback-indexed | Integrity | Requested 7 ms optional wait | Full source |
|---|---:|---|---|---|
| 1 | 487,140 | Zero errors; 60 source frames short at Stop | 5.575 ms, no event | FAIL |
| 2 | 487,335 | 135 post-target reorders | 9.960 ms, no event | FAIL |
| 3 | 487,335 | 135 post-target reorders | 9.937 ms, one event | FAIL |

The later first mismatches were expected 487,200 / received 486,240. Queue depth
returned to zero, byte/packet enqueue/dequeue totals balanced, and full/stale/invalid/
sampled FIFO-overflow counts were zero. These are application/host observations;
no USB wire or exact sample-presentation measurement was made. The sub-requested
5.575 ms wait remains unexplained. No reliable production drain rule, full-source
playback or full-duplex qualification exists.

## Startup anomaly interpretation

The recurring early field is first valid mismatch expected 960 / received 0,
callback 29, offset 0. Firmware records it only for valid decoded samples after
synchronization. It separately counts 960 invalid-codeword frames without locations.
The data cannot establish which error occurred first, an exact replay length,
or a host/firmware source reset.

The first three-wake run totals 2,559 mismatches / 1,599 reorders; the first
seven-millisecond run totals 2,998 / 2,038. Their common first tuple does not make
their totals interchangeable. Only the latter has the direct control bracket.
Queue prefill/high-water 960 is bytes (240 stereo frames / 5 ms), distinct from
960 invalid frames / 20 ms. Callback-byte residuals of 384 or 432 frames are
consistent with startup silence under stated accounting assumptions; these are
derived, not direct counters or causal proof.

The renderer source offset is monotonic. Queue FIFO ownership/generation checks
and balanced counters make simple queue overrun/stale reuse less likely. An RX
operation after more than 100 ms idle can clear the TinyUSB OUT FIFO without a
discarded-byte count. Ingress versus queue/callback attribution remains unresolved.
See the [per-receipt source review](../evidence/UTL-01/physical/queue-diag-id3-postreset-tailwait7-20261205/startup-anomaly-source-review.json).

## Firmware and board custody

| Profile | Bytes | Exact artifact |
|---|---:|---|
| Conservative hosted V5 | 226,976 | [Hosted package](../evidence/UTL-01/target-v5-hosted/README.md) |
| Core 1 scheduler control | 226,976 | [Core 1 package](../evidence/UTL-01/target-speaker-core1/README.md) |
| Playback queue | 227,936 | [Queue package](../evidence/UTL-01/target-speaker-playback-queue/README.md) |
| Queue + ID 3, installed Sharpie | 229,824 | [Diagnostic package](../evidence/UTL-01/target-speaker-playback-queue-diag/README.md) |

Installed app SHA-256:
900d1805e38ea842f01a93d76e0cdd760ca576ff32a0cdea94d43dcf382b2916.
Sharpie was app-only written at 0x10000 and fully read back before these runs.
Later trials inherit prior readback provenance; no immediate pre-trial flash reread
occurred. Included bootloader/partition artifacts were not written. Pins: IDF 5.5.6
at 880a203ae603d08a94d06aa01e0d6761958e5e9e, UAC 1.3.2, TinyUSB 0.19.0~3;
target receipts retain compiler/tool identities.

The last [read-only state](../evidence/UTL-01/physical/queue-diag-id3-postreset-tailwait7-20261205/final-device-state.public.json)
found Sharpie playback/capture/HID present, playback inactive, queue empty.
This records pre-reboot state, not present enumeration. Blankie was not accessed
for these trials. COM16/COM27 belong to another task. No board action is pending.
Private identifiers, flash backups/readbacks and private host receipts stay local.

## Evidence recovery

The draft release retains 41 lossless WAVs, 709,552,226 logical bytes, as a
245,419,673-byte ZIP. SHA-256:
386e62bb1c73dcced8ac736ad47f847fa11a178643a056542ecded0a40013d63.
The [manifest](../evidence/UTL-01/physical/wav-evidence-archive-20261205.json)
records every path/length/hash and GitHub asset ID/API URL. The draft requires
authenticated repository access. Older assets and local RAW/private files remain.

From repo root, with GitHub CLI authenticated:

~~~powershell
gh release download utl01-host-path-evidence-2026-12-05 --repo techrote/USBaudio-ESP32S3 --pattern utl01-physical-wav-evidence-20261205.zip --dir out/utl01-recovery
python tools/utl01/verify_evidence_archive.py --archive out/utl01-recovery/utl01-physical-wav-evidence-20261205.zip --manifest evidence/UTL-01/physical/wav-evidence-archive-20261205.json --restore-to .
~~~

Omit --restore-to to verify only. The tool verifies the archive and every entry
before restoring, rejecting escaping/duplicate paths, bad lengths/hashes and
conflicting existing files. PCM can be extracted for reanalysis; RAW byte identity
must be checked independently. Large WAVs remain outside Git; small firmware
packages and sanitized receipts remain in Git.

## Validation and resume

Earlier receipts record 111 specimen tests and 43 renderer assertions passing.
The [publication offline receipt](../evidence/UTL-01/checkpoint-20261205/offline/offline-tests.json)
adds fixture/archive checks without changing historical counts. Archive verification
checked all 41 WAV hashes. Negative tests cover wrong archive/entry hashes,
traversal, duplicate manifest paths and preserving conflicting local files.
New hosted statuses are recorded separately after push.

Keep hardware idle across reboot. Re-enumerate by the owner physical label and
private mapping when physical work resumes; COM/endpoint indices can change.
The next causal discriminator is an isolated bounded first-64 RX/callback trace:
FIFO bytes before/after clear and discarded count, ingress chunk sequence/invalid
data, then callback identity and tracker expected-before/after. Read it after
streaming through paged Feature requests with no audio-path formatting, allocation
or waits. Measure trace overhead before drawing timing conclusions.

Still open: startup cause, full-source drain/stop, repeated starts, sustained
playback/duplex, reconnect/suspend/recovery, duration/clock policy, lower-buffer
stability, wire evidence and roundtrip latency. Prefix passes do not clear these.

## Wider repository work

The fresh read-only audit found 26 open issues and 18 open Draft PRs; main was
3f659e7 (Campaign 022 merge). No implementation has all promotion gates proven.
Software follow-up candidates: PR #23 base conflicts, parent-first #30/#35/#36
reconciliation and CLU-05 #49 conflicts. Respect the owner freeze on #42: do not
recreate expired inputs or trigger a new campaign before its qualified handoff.
Keep every issue and PR acceptance requirement intact.

## Publication closeout

The source and physical record were pushed in d8e6d082. Hosted checks then
exposed Windows CRLF conversion of the pinned helper, missing .NET in the IDF
container, incompatible runtime selection, and a self-test that assumed the
Windows Stopwatch tick frequency. Follow-up commits preserve LF and exact
artifact bytes, permit an installed newer runtime for offline self-tests, express
clock tests in Stopwatch.Frequency units and explicitly skip native CLI execution
when no SDK exists. Portable Python checks still execute; Windows explicitly
requires the native renderer self-test. No audio streaming behavior or installed
firmware was changed by these corrections.

The [publication receipt](../evidence/UTL-01/checkpoint-20261205/publication.json)
records the negative CI evidence, actual local counts, clean-checkout proof,
18 exact artifact rehashes and the successful authenticated download/verification
of all 41 WAV entries. A closeout run's final status is recorded in PR #75 and the
separate draft-release asset named utl01-publication-hosted-results-20261205.json.
Pending status in a committed receipt is its creation-time state, not a PASS.
