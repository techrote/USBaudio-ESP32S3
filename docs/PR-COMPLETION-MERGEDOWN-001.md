# PR completion and mergedown epic

**Snapshot date:** 2026-12-04

**Repository:** `techrote/USBaudio-ESP32S3`

**Default branch at snapshot:** `main` at [`09c8351f25dd70d5349a8b0076b2c46757a4d366`](https://github.com/techrote/USBaudio-ESP32S3/commit/09c8351f25dd70d5349a8b0076b2c46757a4d366)

**Disposition:** active completion plan; no open PR was merge-ready at this snapshot.

**Inventory scope:** captured immediately before opening PR #51. It covers the 16 then-open specimen, implementation and delivery PRs; #51 is this documentation-only ledger and is intentionally excluded from that frozen inventory.

This ledger gives the open pull requests a shared completion order while preserving the repository's independent specimen model. It is a dated status record, not a requirement to merge every candidate or turn every specimen into a common platform.

## Decision rules

The current [development instructions](../AGENTS.md) and [specimen delivery contract](SPECIMEN-CONTRACT.md) govern promotion:

- Keep implementation PRs Draft/HOLD until the owner has reviewed them and their applicable physical gates have passed. A green build, a `MERGEABLE` API value, a staged asset, or a host simulation is not physical acceptance.
- For each proposed merge, refresh `main`, the PR head and base, current checks, review submissions, review threads and dependency branches. A stale green run is not evidence for a newer head.
- Preserve independent implementations and historical evidence. Resolve conflicts through ordinary non-rewriting branch updates; do not force-push or discard a donor branch's unique evidence.
- When a PR meets its specimen-specific gates and the owner has accepted it, merge it in dependency order. A clean GitHub mergeability flag is necessary but not sufficient.
- Mark each gate `PASS`, `FAIL`, `INCONCLUSIVE`, `BLOCKED` or `NOT-RUN`, with the exact source, firmware, host, board and workload where relevant.

## Current repository disposition

At the snapshot, GitHub reports **16 open PRs and all 16 are Draft**. There are no submitted PR reviews and no unresolved inline review threads. Several conversation comments still request independent review or owner evaluation. Eight PRs are reported as conflicting with their base. The main-based PRs other than #23 have not been refreshed to the current `main`; their recorded base snapshots predate later merges. PR #49 is also behind the current `main` even though its base snapshot is newer than the November 28 baseline.

The latest exact-head run for #23, [TRN-01 run 47239384799](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47239384799), has completed successfully (12/12 checks). Its exact-head [RAG run 47239384823](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47239384823) passed 2/2 checks, and [WLD-01 run 47239384866](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47239384866) passed 1/1 check. All 15 exact-head checks across the three workflows pass. These are software workflow results; physical gates remain independently recorded in the PR and specimen evidence.

No open PR was merge-ready. The best immediate completion target is #23 because it is synced to current `main` and its exact-head hosted checks now pass; remaining work is its physical/owner acceptance and an accurate PR-record refresh. Other clean branches still have explicit owner or physical gates. Conflicting branches need a fresh integration before their checks can be relied on.

## Open PR inventory

`Exact-head checks` refers to hosted Actions for the exact SHA shown in the second column. Missing means no exact-head workflow was returned at this inventory; it does not mean a failing workflow. Mergeability is GitHub's branch-conflict status only.

| PR / candidate | Head SHA | Base / current relation | GitHub mergeability | Exact-head hosted checks | Completion blocker and next action |
|---|---|---|---|---|---|
| [#23 TRN-01 UAC2 stereo duplex](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `6874cc227493` | `main` at snapshot SHA `09c8351f25dd` | mergeable; checks pass | [47239384799](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47239384799) passed 12/12; [47239384823](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47239384823) passed 2/2; [47239384866](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47239384866) passed 1/1 | Keep HOLD for the recorded USB continuity, lifecycle/recovery, shared-mode, on-wire descriptor, DAW and owner acceptance gates. A locally built Report 5 caller-boundary diagnostic is being reviewed on a separate uncommitted branch; it is not present at this PR head and has no hosted or physical qualification yet. |
| [#28 USB-DSP physical qualification](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `12741dfa614b` | `main`; older transport pin | conflicting | [46212088312](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46212088312), [46212088149](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46212088149) passed on this head | Reconcile the consumed TRN-01 revision after #23 stabilizes. The 30-minute host recording is not source-sample continuity proof; retain the sequence diagnostic and physical continuity gate. |
| [#26 USB synth population](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | `31fe3e363f74` | `main`; old base snapshot | conflicting | no exact-head workflow returned | Treat as a donor lane for cumulative #38. Refresh base and run the current integration checks before promotion; do not merge merely to make the PR count smaller. |
| [#27 USB FX population](https://github.com/techrote/USBaudio-ESP32S3/pull/27) | `4ea56d24711a` | `main`; old base snapshot | conflicting | [46108323073](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46108323073), [46108323068](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46108323068) passed on this head | Preserve as a donor to #38. Refresh against current `main`, resolve integration issues, and apply candidate-specific qualification. |
| [#30 TTS Foundry](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `56f01b9a0a1a` | `main`; base conflict; parent of #35/#36 | conflicting | [47117974931](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47117974931), [47117974998](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47117974998) passed on this head | Decide whether to promote the foundry as an independently accepted specimen. Resolve current-base integration and the issue-specific physical authorization before presenting it as a qualified target. |
| [#35 NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | `2000f4209cae` | stacked on `tts/tts-foundry-001` (#30) | mergeable | [46506949573](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46506949573), [46506949484](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46506949484) passed on this head | Keep stacked until #30's base decision is made. Apply the same target-identity and physical review requirements; CI does not qualify speech behavior on hardware. |
| [#36 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | `0ef7203aee4f` | stacked on `tts/tts-foundry-001` (#30); includes merged #45 | mergeable | [47199862062](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47199862062), [47199862035](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47199862035) passed on this head | Keep stacked with #30. [A top-level conversation comment](https://github.com/techrote/USBaudio-ESP32S3/pull/36#issuecomment-7393067797) says #45 corrects a fixture test, while a separate scoped finding reports unchanged production binding and upload state that can persist after cancel. Complete corrective owner work and independent review before #43 consumes a corrected donor. |
| [#37 population audition collection](https://github.com/techrote/USBaudio-ESP32S3/pull/37) | `ddcbcdc7338e` | `main`; separate delivery-only audition archive | mergeable | no exact-head workflow returned | The frozen archive is not replaced by #38's source-convergence tree. It still lacks independent review and owner audition. Decide whether to retain/revalidate it or use a separately verified delivery successor; do not infer its package is subsumed by #38. |
| [#38 population source convergence](https://github.com/techrote/USBaudio-ESP32S3/pull/38) | `a2a1e172adaf` | `main`; integration target for #26/#27; explicitly not mainline promotion | conflicting | [46411226009](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46411226009), [46411226081](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46411226081), [46411226046](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46411226046) passed on this head | The [exact-head author audit](https://github.com/techrote/USBaudio-ESP32S3/pull/38#issuecomment-7278647948) reports 18/18 distinct VID:PID pairs. Detached merge-tree preview `d5817b73ce0902f95e9e549c29cc5bd518beec10` resolves two catalogue conflicts only; it has no checks or review. Adopt that exact tree only if still current, then run cumulative CI and independent review. Do not attribute downstream USB-ID collision findings to #38 without evidence. |
| [#40 conditioned NEUROVOX identity](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `f57f61dd077c` | `main`; independently scoped conditioned candidate | mergeable | [46805251615](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46805251615) passed on this head | Complete owner audition and relevant physical speech evaluation; keep host-conditioned outputs distinct from target-generated results. |
| [#42 joint conditioned evaluator](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | `09cd50842882` | stacked on `delivery/joint-recovered-002-windows` | mergeable | [46826679052](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46826679052) passed on this head | Frozen 003 archive and offline Windows admission pass; this still does not establish physical USB/streaming acceptance. Keep the delivered package frozen. Receipt schema-2 and self-contained per-profile guide improvements belong to the next bounded delivery batch in #43. |
| [#43 speech commissioning prep](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | `6e5ed2c74e35` | stacked on #42's `delivery/joint-conditioned-003` | mergeable | no exact-head workflow returned | Live PR head lacks the tested detached serial-deadline fix `20751d35b0c920a4877d3e0804d5ffe03f000ee5` and its exact-head CI. Integrate the fix, regenerate/review assets against the changed POLYGLOT donor, execute Windows/PySerial, and build a reproducible final archive. |
| [#44 TOP-01 PCM24 profiles](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | `ddbe645b5b35` | `main`; old base snapshot | conflicting | [47037951814](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47037951814), [47037951829](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47037951829) passed on this head | The owner comment records USB PID `303A:80A1` colliding with SYN-01A. Reconcile the identity and recorder/provenance findings against the exact candidate, refresh base and repeat current checks before any physical admission. |
| [#46 TTS target optimization](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | `2ac966eeea7d` | `main`; independent of live #30 source pin | mergeable | [47134087068](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47134087068), [47134086930](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47134086930) passed on this head | Current head includes STATUS v2 counter-consistency checks and actual-parser negative tests. Host/QEMU and target-image build evidence do not establish S3 timing, continuity or physical speech; complete the separately authorized physical comparison. |
| [#47 CMP-01 CDC FIR compute](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `e3c3ca50e8a1` | `main`; old base snapshot | conflicting | [47034637333](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47034637333), [47034637547](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47034637547) passed on this head | Refresh and rerun. Physical USB CDC traffic, enumeration, reference-checked results and recovery remain NOT-RUN; owner must identify/authorize the board before writes. |
| [#49 CLU-05 direct S3 USB RPC](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `a69391e953a7` | `main`; its recorded base snapshot predates #50 | conflicting | [47225572216](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47225572216), [47225572245](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47225572245) passed on this head | Refresh against current `main`, which already contains #50, then rerun. Physical connector/role and VBUS admission, direct RPC, disconnect recovery and performance remain NOT-RUN. Do not infer audio offload from the software slice. |

### Recent merged changes

These are already present in the current `main` history and are not pending work in this ledger:

- [#39 TTS USB identity](https://github.com/techrote/USBaudio-ESP32S3/pull/39) merged to `main` at `7b7b08bf95e3`.
- [#48 DSP-03 capture integrity](https://github.com/techrote/USBaudio-ESP32S3/pull/48) merged to `main` at `7defa0f781ef`.
- [#50 WLD-01 nonlinear feedback host specimen](https://github.com/techrote/USBaudio-ESP32S3/pull/50) merged to `main` at `09c8351f25dd`.
- [#45 TTS-04 native fixture correction](https://github.com/techrote/USBaudio-ESP32S3/pull/45) is merged into the POLYGLOT branch, not directly into `main`.
- [#41 joint recovered 002 Windows admission](https://github.com/techrote/USBaudio-ESP32S3/pull/41) is merged into its delivery branch, not directly into `main`.

## Recommended completion and mergedown order

### 1. Close the transport foundation

1. Record the completed exact-head #23 software results (12/12 TRN-01, 2/2 RAG, 1/1 WLD-01). Continue with its outstanding physical and owner acceptance gates. Report 5 is a separate, optional telemetry follow-up in a local candidate; it is not a #23 acceptance gate. If adopted, describe it as caller-boundary elapsed time that includes preemption, not exclusive CPU time or proof that an isochronous packet reached the host.
2. Complete remaining #23 owner/physical gates with a source-indexed deterministic workload, exact installed-image identity, lifecycle/reconnect trials and explicit shared-mode interpretation. Keep the conservative qualified profile distinct from optimization experiments.
3. Once #23's owner and physical gates pass, merge it to `main`; then update #28 from the exact merged transport using a non-rewriting merge commit, or create a successor branch if conflicts make that clearer. Require the sequence oracle to distinguish actual missing/duplicate/reordered samples from host recorder position metadata before closing #28.

### 2. Promote independent compute specimens only on their own terms

Refresh #47 and #49 against current `main`, resolve their conflicts and rerun exact-head CI. Execute their physical USB pathways only with an identified board and the relevant owner authorization. Keep CDC compute (#47) and host/worker RPC (#49) as separate candidates; neither is a USB Audio Class device, and neither proves real-time audio offload.

### 3. Integrate population sources without merging donors blindly

Use #26 and #27 as the source donors for #38. Update the live #38 branch with a non-rewriting merge commit from current `main`, or create a successor branch if conflicts make that clearer; rerun cumulative build, descriptor, package and regression checks, and preserve the independent donor branches. The current exact-head author audit found 18/18 distinct VID:PID pairs; do not import unrelated downstream collision findings into this lane. Track #37's frozen audition archive separately because #38 is source convergence and does not subsume that delivery package; neither package constitutes physical firmware qualification.

### 4. Close TTS source and delivery stacks

Resolve #30's current-main conflict and establish the foundry's target/physical disposition. Then qualify #35 and #36 against the chosen base in dependency order; retain #45's merged fixture correction in the POLYGLOT lineage. Keep #40's conditioned identity profile independently attributable. For #46, distinguish host and QEMU speed/accuracy results from ESP32-S3 runtime and physical speech evidence. For #42/#43, merge the delivery stack in dependency order only after the current live asset builder, receipts, Windows checks and owner guide are complete.

### 5. Reconcile format expansion

Refresh #44 only after its USB identity and Windows recorder findings are traced to exact sources and binaries. Repeat compiled descriptor and physical format admission for the exact candidate; do not infer PCM24 support from profile build success.

## Merge checklist

Before any open PR is marked ready or merged, record all of the following in its description and specimen record:

1. Exact PR head SHA, current target SHA, merge base and dependency PRs.
2. Exact-head hosted and local checks, with result artifacts and their identities.
3. Independent review disposition and review-thread state.
4. Specimen-specific physical/owner gates, their evidence, exclusions and any NOT-RUN scope.
5. USB identity/profile collision check where applicable.
6. Build and install provenance, recovery instructions and safe owner steps.
7. Catalogue and RAG updates that make no broader claim than the evidence.
8. Merge order and post-merge exact-base validation plan.

The current snapshot has no open PR satisfying all of these conditions. Keep them Draft/HOLD and continue the completion sequence above; do not convert branch mergeability into a release claim.
