# PR completion and mainline mergedown roadmap

**Campaign 022 baseline snapshot:** 2026-12-05 03:55 UTC (before this docs update)
**Repository:** [`techrote/USBaudio-ESP32S3`](https://github.com/techrote/USBaudio-ESP32S3)  
**`main` at snapshot:** [`97c9d036da506c86df4f71d4beca2a2802865cba`](https://github.com/techrote/USBaudio-ESP32S3/commit/97c9d036da506c86df4f71d4beca2a2802865cba)
**Disposition:** 26 issues remain open and there are 18 open PRs. All 18 are Draft; none has a formal review. No implementation PR currently meets its declared promotion gates. Docs-only [PR #77](https://github.com/techrote/USBaudio-ESP32S3/pull/77) merged at the observed main commit. [PR #75](https://github.com/techrote/USBaudio-ESP32S3/pull/75) and [PR #56](https://github.com/techrote/USBaudio-ESP32S3/pull/56) have recent exact-head software updates, but still lack their declared physical gates. Full observed snapshot: Campaign 022 below.

This is a point-in-time roadmap. It extends the historical [completion epic](PR-COMPLETION-MERGEDOWN-002.md) and [execution log](PR-COMPLETION-EXECUTION-LOG.md); it does not replace their dated evidence. Continue to follow [AGENTS.md](../AGENTS.md), the [specimen contract](SPECIMEN-CONTRACT.md), the [experimental lanes](EXPERIMENTAL-LANES.md), and the [RAG evidence contract](rag/README.md). Preserve independent specimens and their provenance; mainline promotion does not imply physical qualification or product release.

## Current refresh — Campaign 022

Observed **2026-12-05 03:55 UTC**, from GitHub's open PR and issue lists. Main is `97c9d036da506c86df4f71d4beca2a2802865cba`, created by the docs-only merge of PR #77 at 03:19 UTC. GitHub reports 26 open issues, 18 open PRs, all 18 Draft, zero formal reviews, and zero implementation PRs at their declared merge gates. The exact current PR head SHAs and hosted check rollups are:

| PR | Exact head | Target | Merge state / checks | Declared outstanding gate |
|---:|---|---|---|---|
| [#23 TRN-01](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `de329ba75690a458665346fe577f6964ec9a8bb9` | `main` | CLEAN; 29/29 pass | Shared-mode exact identity remains FAIL; on-wire descriptors, playback-only, lower-period stability, reconnect/suspend, DAW and review gates remain open. |
| [#28 physical DSP](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `f41c01f99d222a64e9f796e941a689893aad07e1` | `main` | DIRTY; 24/24 pass | Source-sample continuity remains unqualified; resolve base conflicts, run sequence oracle and physically qualify integrated instruments. |
| [#30 TTS baseline](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `9cd0da547a74dfa92235605954a102ef903cb6e7` | `main` | CLEAN; 13/13 pass | Issue #34 authorization, physical UAC/CDC, continuity, target telemetry and speech evaluation. |
| [#35 NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | `e5ec776d9f228ddb354f2be55443012bb80c658a` | `tts/tts-foundry-001` | DIRTY; 12/12 pass | Reconcile the child branch with current #30 parent; identity and physical USB qualification remain open. |
| [#36 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | `9cf3a27f339a610c6cf8199ad30b7e34394253a8` | `tts/tts-foundry-001` | DIRTY; 15/15 pass | Reconcile parent/conflicts, PID and custom-profile upload; physical USB and audition remain open. |
| [#40 conditioned NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `140b9323b881315cde23c1f59add45ee4a0c5e14` | `main` | CLEAN; 1/1 pass | Physical install, enumeration, capture/timing/audition and VID/PID allocation. |
| [#42 joint evaluator](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | `2a6959dd90ea772fccf9b1cd34c354d1bdabd4d5` | `delivery/joint-recovered-002-windows` | UNSTABLE; 0/2 pass, 1 failed, 1 skipped | Exact-input failed before assembly: pinned Actions artifact `15574660659` is expired/HTTP 404; Windows admission was skipped. Do not substitute different input bytes. Owner audition and review remain pending. |
| [#43 speech staging](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | `9867776a619e0cfb6d8f3e5236b4b42bc40b5f15` | `delivery/joint-conditioned-003` | CLEAN; no checks | Regenerate/review against the current POLYGLOT donor, add exact-head checks, then complete delivery admission and owner gates. |
| [#44 TOP-01 PCM24](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | `ddbe645b5b358f1de144f44bcc3efcf56756f742` | `main` | DIRTY; 4/4 pass | Resolve conflict/identity issue; physical PCM24 format, channel, continuity and recovery tests. |
| [#46 TTS optimization](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | `2ac966eeea7d19b5004e43e7ae35765a14459c6a` | `main` | CLEAN; 16/16 pass | Board timing, memory, latency and continuity for issue #33 remain NOT-RUN. |
| [#47 CMP-01 CDC FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `12a464370b7341068b12a0c87fbe769dcdb53e53` | `main` | CLEAN; 5/5 pass | Physical CDC enumeration/traffic, exact output, reconnect and target-versus-host performance remain NOT-RUN. |
| [#49 CLU-05 RPC](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `3f4620fed5816b73c82348ab6de5d547fc02162e` | `main` | DIRTY; 6/6 pass | Resolve conflict; connector/power admission, physical two-board RPC, recovery and endurance remain NOT-RUN. |
| [#56 synth panic barrier](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `0488446fa963a6fe1bf121922995bd93302f65b9` | `main` | CLEAN; 18/18 pass | Hosted ThreadSanitizer covers the panic publisher/consumer interleaving. Physical USB/MIDI stop/reopen, lifecycle, target timing, owner acceptance and formal review remain NOT-RUN. |
| [#65 FX-11](https://github.com/techrote/USBaudio-ESP32S3/pull/65) | `127714016f82ad1d19eb7ea072cba811483a0ba3` | `main` | CLEAN; 15/15 pass | Physical endpoint/duplex, recovery, target timing and owner acceptance. |
| [#66 DSP FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/66) | `73e4cfa3c11b7c54bad0b36c9ce07c1bb258a90a` | `main` | CLEAN; 5/5 pass | Physical S3 execution and USB-loaded DSP timing/lifecycle. |
| [#73 Renaissance](https://github.com/techrote/USBaudio-ESP32S3/pull/73) | `f10bdead87a2678cf3753cd5de7b4d475d3bd6fa` | `main` | CLEAN; 23/23 pass | Selected S3 image has no USB initialization or UAC descriptors and is not a flash candidate; physical integration and interactive audition remain open. |
| [#74 FX-12](https://github.com/techrote/USBaudio-ESP32S3/pull/74) | `f0a5157225e9c3c35cb000af8b03143a821ce040` | `main` | CLEAN; 21/21 pass | Physical UAC streaming, identity, lifecycle/recovery, useful gate processing and review. |
| [#75 UTL-01](https://github.com/techrote/USBaudio-ESP32S3/pull/75) | `6e4e6d718666c7a2430633c2c1823550bb9e521b` | `main` | CLEAN; 9/9 pass | Physical Windows PnP binding, UAC enumeration, streaming/continuity, recovery, latency and owner acceptance. |

“CLEAN” describes GitHub structural mergeability only; it does not mean current-base synchronization, formal review or acceptance. Check counts are exact-head rollups observed at this snapshot. The #75 source/tool/evaluator runs offline; the #56 ThreadSanitizer run proves only its tested host interleaving. Neither proves device behavior. PR #42's failure was independently inspected: the required artifact had expired, so the workflow did not reach its assembler or Windows job.

### Current merge decision and work order

No implementation PR is ready to merge under its own stated gate. The latest completed merge is docs-only PR #77; it did not change firmware. This owner request authorizes merging completed work once exact-head checks, applicable acceptance evidence, clean integration, independent review and the PR's disposition agree. It does not authorize marking physical gates complete from CI or merging every green Draft automatically.

1. Finish and review this bounded docs-only campaign; merge it after its own hosted checks pass. It changes no implementation gate or issue state.
2. Reserve #56 as the closest code-level corrective candidate. Run the stated device stop/reopen, MIDI/lifecycle and target-timing gates, then obtain formal review before marking ready.
3. Qualify #23's exact transport head before using it as evidence for #28; resolve #28's dirty base, run the indexed-source oracle and physically test each integrated instrument image.
4. Reconcile TTS children #35/#36 against #30, obtain issue #34 authorization, and run physical capture/audition before treating #40/#46/#43 as promotable.
5. Resolve #44/#49 structural conflicts and #42's expired exact input without substituting different bytes. Add exact-head checks and regenerate #43 only after its donor is accepted.
6. Keep #47, #65, #66, #73, #74 and #75 on their specimen-specific physical/test paths. Serialize shared catalogue/RAG edits and rerun all consumers after each source merge.

No board was accessed for this documentation snapshot. No issue was closed.

## Historical refresh — Campaign 021

At **2026-12-05 03:01 UTC**, GitHub reported 26 open issues and 18 open PRs; all 18 PRs were Draft and **zero formal review submissions** were present. Main was `c1460f645814a6bdd661bf61ae7bbdcd62abe27a`. Main is unprotected and has no required check rules, so clean structural mergeability and green CI do not enforce independent review, owner acceptance, or physical gates. The complete exact-head/base SHA, CI, review, structural state and gate inventory is in [Campaign 021](PR-COMPLETION-MERGEDOWN-002.md#portfolio-mergedown-audit--2026-12-05-0301-utc); the compact view below summarizes it.

| PR | Checks | Target relationship / state | Declared remaining gate |
|---:|---:|---|---|
| [#75 UTL-01](https://github.com/techrote/USBaudio-ESP32S3/pull/75) | 9/9 | Main current; clean | Windows UAC/HID enumeration, physical ContainerId join, playback/capture, duplex continuity, lifecycle, latency and owner acceptance NOT-RUN. |
| [#74 FX-12](https://github.com/techrote/USBaudio-ESP32S3/pull/74) | 21/21 | PR branch 6 commits behind current main; clean | Physical UAC streaming, identity, lifecycle, target latency and useful gate processing: NOT-RUN. |
| [#73 Renaissance](https://github.com/techrote/USBaudio-ESP32S3/pull/73) | 23/23 | PR branch 6 behind; clean | Selected S3 build has no USB initialization/descriptors and is not a flash candidate; physical USB admission: NOT-RUN. |
| [#66 DSP FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/66) | 5/5 | PR branch 11 behind; clean | Target execution, USB-loaded DSP timing and physical lifecycle: NOT-RUN. |
| [#65 FX-11](https://github.com/techrote/USBaudio-ESP32S3/pull/65) | 15/15 | PR branch 11 behind; clean | Windows endpoint/duplex, recovery, target timing and owner acceptance: NOT-RUN. |
| [#56 synth panic fix](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | 17/17 | PR branch 9 behind; clean | USB/MIDI stop/reopen and target timing: NOT-RUN; concurrent scheduler/TSan evidence absent. |
| [#49 CLU-05 RPC](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | 6/6 | PR branch 9 behind; clean | Connector/power admission, physical RPC, recovery, endurance and target usefulness: NOT-RUN. |
| [#47 CMP-01](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | 5/5 | PR branch 9 behind; clean | Physical CDC traffic, exact output, reconnect/recovery and target-vs-host timing: NOT-RUN. |
| [#46 TTS optimization](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | 16/16 | PR branch 63 behind; clean | Issue #33 board timing, memory, latency and continuity: NOT-RUN; authorization pending. |
| [#44 TOP-01 PCM24](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | 4/4 | PR branch 63 behind; DIRTY | Resolve conflict and identity issue; physical PCM24 format/channel admission and continuity: NOT-RUN. |
| [#43 speech staging](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | No checks | PR head 2 commits behind delivery base; that base is current #42 head; clean | Regenerate/review against corrected #36 donor; exact-head package and Windows checks: NOT-RUN. |
| [#42 joint evaluator](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | 0/2 pass; 1 failed, 1 skipped | Delivery branch; structurally clean | Exact-input check FAIL; Windows admission check SKIPPED; owner audition and formal review PENDING. |
| [#40 conditioned NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | 1/1 | PR branch 27 behind; clean | Physical install/capture/timing/audition: NOT-RUN; VID/PID allocation pending. |
| [#36 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | 15/15 | TTS parent divergence; DIRTY | Reconcile overlaps and PID/custom-profile upload; physical USB/audition: NOT-RUN. |
| [#35 NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | 12/12 | TTS parent divergence; DIRTY | Reconcile parent/base and conflicts; identity/physical qualification: NOT-RUN. |
| [#30 TTS baseline](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | 13/13 | PR branch 21 behind; clean | Issue #34 named-board authorization pending; physical UAC/CDC, continuity, telemetry and speech evaluation: NOT-RUN. |
| [#28 physical DSP](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | 24/24 | PR branch 21 behind; clean | Historical sample-position gaps unresolved; sequence oracle and integrated physical trials: NOT-RUN. |
| [#23 TRN-01](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | 29/29 | PR branch 9 behind; clean | Shared-mode PCM identity: FAIL; on-wire descriptors, lower-period, playback-only, recovery and DAW gates remain open/NOT-RUN. |

“Clean” means GitHub's structural merge state only. It is not an acceptance decision. The exact heads, target refs and review counts are in Campaign 021's linked inventory. The **narrowest software-only candidate is #56**; it is not merge-ready under its declared lifecycle gates. ThreadSanitizer is a disclosed PR evidence gap, not a stated issue #25 gate. Physical USB/MIDI stop/reopen, target timing, owner acceptance and review remain outstanding, and issue #25 stays open.

## Merge-down dependency order after declared gates are met

1. Resolve structural debt first: sync stale-base PRs to their current targets, resolve #44/#35/#36 DIRTY states, repair #42's failed check, add exact-head checks for #43, then re-run affected consumer workflows.
2. If #56 is accepted as a separate software-only corrective patch, merge it before dependent #73 synth requalification; keep issue #25 open and lifecycle/target gates NOT-RUN.
3. Qualify #23's transport before using it as evidence for #28. Then execute #28's indexed-source oracle and integrated R1/R2/R3 trials; each image requires its own physical receipts.
4. For TTS, qualify #30's finite baseline under #34 owner authorization; then reconcile and qualify child #35/#36. #35 is a donor for #40 and #30 is a comparison for #46. #43 waits for both its #42 delivery parent and a reviewed #36 donor.
5. Keep delivery #41 → #42 → #43 separate from mainline firmware promotion. #41 is merged on the delivery branch; #42 and #43 have their own Windows package/admission/review gates.
6. #44, #47, #49, #65, #66, #74 and #75 are otherwise independent. Serialize changes that touch shared catalog/RAG files and rerun exact-head consumers after each merge.

All portfolio implementation PRs remain **Draft/HOLD**. There is no automatic merge recommendation. None has both its own acceptance evidence and a formal review, and issue #34 still requires owner authorization before a device-specific TTS physical trial.

## Historical refresh — Campaign 017

At 2026-12-05 00:53 UTC, GitHub reported 26 open issues and 18 open PRs; every open PR was Draft. Main is `6009f0a760acd726994510044abbfee9615907ad`, containing the #72 merge. The current exact head/base/check table for all 18 PRs is maintained in the [Campaign 017 ledger addendum](PR-COMPLETION-MERGEDOWN-002.md#campaign-017--hac-001-checkpoint-merged-utl-01-candidate-opened).

The most actionable current candidate is [#75 UTL-01](https://github.com/techrote/USBaudio-ESP32S3/pull/75), head `5b68f6651be825a8045e749ca36ca651b69baceb`, based on this main. Its exact-head suite passed 9/9; the hosted target artifact [15904514667](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47456738335/artifacts/15904514667) is receipt- and checksum-verified, with application SHA-256 `1e9fd1c399c585cd9a1318f794741a5ffab4005f1de8fec9545a7402eb88d8fb`. Local target build, compiled descriptor audit, 33 Python tests, 8 descriptor mutation tests and native C++ lifecycle/codec tests also pass. Physical enumeration and all streaming/lifecycle/latency gates remain NOT-RUN, so #75 remains Draft/HOLD. Issue #7 remains open.

PR #72 merged only the bounded offline HAC-001 research checkpoint; see the [merge evidence](PR-COMPLETION-MERGEDOWN-002.md#mainline-and-bounded-merge). The fresh portfolio audit found no other PR ready to merge. PR #42 remains frozen with a failing check; #35, #36 and #44 have DIRTY merge states; #43 has no checks and depends on the frozen/unfinished speech delivery chain. Older exact-head software checks do not erase stale-base or physical acceptance gates.

## Observed GitHub state

The portfolio table below is the original 2026-12-04 15:25 UTC snapshot at main `c3cc225d`; it is retained as historical evidence and is superseded for live heads/bases by Campaigns 016 and 017. Campaign 016 records the prior 15-PR head/base inventory; Campaign 017 records the current 18-PR inventory. A clean merge state or successful check rollup is not a review, owner acceptance, or physical pass.

For this 15:25 historical PR table, the head/base IDs, merge-state results, and status-check rollups are the values observed at that snapshot. `SUCCESS × N` means GitHub returned N successful check statuses and no failing, pending, or cancelled status in that rollup. `No checks` means no rollup was returned. The “main drift” values are read-only GitHub compare results from `main` at `c3cc225d` to each PR head at the 15:25 snapshot; they show commits in that mainline absent from the head, not estimated effort to sync. The delivery PRs intentionally target their stack branches rather than `main`.

| PR | Candidate | Exact head SHA | Exact base | Merge state | Current check rollup | Observed blocker or next gate |
|---:|---|---|---|---|---|---|
| [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | TRN-01 UAC2 stereo duplex | `d96922b5d094ab527d80287c895b27d9fb47ebb6` | `main` @ `f50f4a41523d1362558897cb1106779282301f1d` | CLEAN | SUCCESS × 16 | Base predates current `main`; compare shows current main has 10 commits absent from this head. Strict shared-mode identity still FAILS; on-wire descriptor capture, lower-period stability, playback-only, reconnect/suspend, DAW routing, Report 4/5 physical telemetry, and review/owner acceptance remain open. |
| [#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | USB-DSP-PHYSICAL-001 / capture-only instrument | `f41c01f99d222a64e9f796e941a689893aad07e1` | `main` @ `c3cc225d5517b4f4b63c520efaf030b985abd843` | CLEAN | SUCCESS × 24 | Current base. Earlier long capture evidence does not establish source-sample continuity: sequence-oracle trial and integrated R1/R2/R3 physical qualification/lifecycle remain open. |
| [#30](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | TTS-FOUNDRY-001 baseline | `9cd0da547a74dfa92235605954a102ef903cb6e7` | `main` @ `c3cc225d5517b4f4b63c520efaf030b985abd843` | CLEAN | SUCCESS × 13 | Current base. Issue #34 still requires device-specific owner authorization, physical UAC/CDC and audio continuity, target telemetry, and speech evaluation. |
| [#35](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | TTS-03 NEUROVOX | `e5ec776d9f228ddb354f2be55443012bb80c658a` | `tts/tts-foundry-001` @ `fa5b4801d87c66283bc707193cb4f1a1eb24753f` | DIRTY | SUCCESS × 12 | Stacked on an older #30 parent point; current #30 head is `9cd0da547a74dfa92235605954a102ef903cb6e7`. Reconcile the parent/base and conflict state. No physical USB, capture, runtime, continuity, or audition evidence. |
| [#36](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | TTS-04 POLYGLOT MACHINE | `9cf3a27f339a610c6cf8199ad30b7e34394253a8` | `tts/tts-foundry-001` @ `fa5b4801d87c66283bc707193cb4f1a1eb24753f` | DIRTY | SUCCESS × 15 | Stacked on the same old #30 parent point. The current body still reports colliding PID `303A:80B4`; identity overlay is not applied to this specimen. Resolve base/conflicts, custom-profile upload and commissioning; physical USB/control/audio/timing and audition remain NOT-RUN. |
| [#40](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | Conditioned NEUROVOX identity | `140b9323b881315cde23c1f59add45ee4a0c5e14` | `main` @ `21ec077427e4faac0a88d757763e86d1d671fb52` | CLEAN | SUCCESS × 1 | Current main has 6 commits absent from this head. Exact image replay and descriptor audit pass in the PR record; physical install/enumeration, capture/CDC, timing, owner audition, external VID/PID allocation, and artifact-specific review remain open. |
| [#42](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | Joint conditioned evaluator 003 | `09cd5084288240b6d7f3a1cf3109ccc4c14dec3c` | `delivery/joint-recovered-002-windows` @ `3f5ab9f6316c9c8376398720fd710d018e3597ca` | CLEAN | SUCCESS × 2 | Delivery stack based on merged #41, not a mainline source PR. Current 003 Windows admission, owner audition, and independent review remain required; the earlier Windows pass applies to 002 only. |
| [#43](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | Speech commissioning staging | `9867776a619e0cfb6d8f3e5236b4b42bc40b5f15` | `delivery/joint-conditioned-003` @ `09cd5084288240b6d7f3a1cf3109ccc4c14dec3c` | CLEAN | No checks | Delivery-only child of #42. Local session/package/receipt suites are recorded, but exact-head GitHub checks are absent. Final regeneration/review against the changed #36 POLYGLOT donor is NOT-RUN; the separate PySerial loopback witness is outside this PR. |
| [#44](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | TOP-01 packed/padded PCM24 | `ddbe645b5b358f1de144f44bcc3efcf56756f742` | `main` @ `768c0af7e81d6bbd490b41e8b4c214626e1087ec` | DIRTY | SUCCESS × 4 | Current main has 42 commits absent from this head. Resolve reported USB identity collision and branch conflict; physical format admission, endpoint/channel mapping, continuity, reconnect, and suspend remain NOT-RUN. |
| [#46](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | TTS target optimization 001 | `2ac966eeea7d19b5004e43e7ae35765a14459c6a` | `main` @ `768c0af7e81d6bbd490b41e8b4c214626e1087ec` | CLEAN | SUCCESS × 16 | Current main has 42 commits absent from this head. Host parser/build results do not provide S3 render time, memory margin, first-audio latency, sustained continuity, reconnect, or target speech evidence. |
| [#47](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | CMP-01 bounded CDC Q15 FIR | `b91372650fd82ca0dc42013eea415141fc005477` | `main` @ `4476b2fc3605492c15f4eaef1be1ddb310f6a157` | DIRTY | SUCCESS × 5 | Current main has 31 commits absent from this head. Resolve conflict and refresh checks; physical CDC enumeration/traffic, exact output, reconnect/recovery, and target-vs-host performance remain NOT-RUN. |
| [#49](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | CLU-05 direct USB bulk RPC | `81d821481a576e209dcde0f84568093e87cfcfbd` | `main` @ `c3cc225d5517b4f4b63c520efaf030b985abd843` | CLEAN | SUCCESS × 6 | Current base. Connector/role and VBUS/current/backfeed admission, two-board enumeration/RPC, disconnect recovery, endurance, target runtime comparison, and independent review remain NOT-RUN. No firmware was flashed. |
| [#56](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | Synth panic barrier lifecycle fix | `a4172f9dce47f3ecb9899326d1e7e08ca6d2475b` | `main` @ `c3cc225d5517b4f4b63c520efaf030b985abd843` | CLEAN | SUCCESS × 17 | Current base. Narrow source/regression correction is software-qualified; physical USB/MIDI stop/reopen, target timing, true concurrent scheduling/TSan coverage, owner acceptance, and independent review remain open. |

GitHub's `DIRTY` state indicates a conflict condition; the file-level conflict list was not retrieved here. A stale base is a sync/check obligation, not evidence that source changes are incorrect.

## Open issue inventory and PR relationships

All issue IDs below were returned as OPEN by the live issue list. “No direct PR” means no currently open PR is the direct implementation candidate; merged source, historical evidence, or adjacent tools do not close the issue. Issue acceptance bodies remain authoritative.

| Issue | Current open PR / related mainline evidence | Remaining scope or dependency |
|---:|---|---|
| [#1 USB transport](https://github.com/techrote/USBaudio-ESP32S3/issues/1) | #23, #28 | #23 transport acceptance; #28 must retain its source-index/sequence-oracle boundary. #28 consumes transport evidence, but each physical result must match the exact image tested. |
| [#2 USB topology](https://github.com/techrote/USBaudio-ESP32S3/issues/2) | #44 | Resolve identity, base conflict, exact Windows channel/format admission, and physical continuity. |
| [#3 DAW FX](https://github.com/techrote/USBaudio-ESP32S3/issues/3) | No direct open PR; source population integrated by merged #38 | Issue remains open for scoped actual USB effect qualification and owner curation. |
| [#4 DAW synth](https://github.com/techrote/USBaudio-ESP32S3/issues/4) | #28, #56; synth source integration is in merged #38 | Qualify the corrected/current integrated profile and lifecycle; do not transfer one specimen’s result to the population. |
| [#5 DAW compute](https://github.com/techrote/USBaudio-ESP32S3/issues/5) | #47 | Resolve stale/conflicting base; establish physical CDC operation, reference equality, recovery, and matched local-vs-device performance. |
| [#6 DAW plugin](https://github.com/techrote/USBaudio-ESP32S3/issues/6) | None | No open implementation PR. |
| [#7 USB utilities](https://github.com/techrote/USBaudio-ESP32S3/issues/7) | Tools related to #23/#28; no standalone appliance PR | Choose a finite utility specimen and close remaining continuity uncertainties. |
| [#8 DSP alternatives](https://github.com/techrote/USBaudio-ESP32S3/issues/8) | Related physical DSP evidence in #28 | No open matched streaming-load comparison PR. |
| [#9 PC-hosted USB clusters](https://github.com/techrote/USBaudio-ESP32S3/issues/9) | None | Independent of S3-hosted cluster work; no open implementation PR. |
| [#10 Embedded bridges](https://github.com/techrote/USBaudio-ESP32S3/issues/10) | None | Optional independent lane; no open implementation PR. |
| [#11 Local analog](https://github.com/techrote/USBaudio-ESP32S3/issues/11) | None | Optional codec/DAC lane; no open implementation PR. |
| [#12 Wild-card](https://github.com/techrote/USBaudio-ESP32S3/issues/12) | WLD-01 in merged #50 | The issue remains open for broader population scope; no open implementation PR. |
| [#13 Specimen qualification](https://github.com/techrote/USBaudio-ESP32S3/issues/13) | Cross-cuts #23, #28, #49 and this roadmap | Continue independent artifact/evidence review; do not infer qualification from CI or source integration. |
| [#14 Embedded USB cluster](https://github.com/techrote/USBaudio-ESP32S3/issues/14) | #49, M0 issue #15 | #15 is the first executable cluster slice. This is an issue milestone, not a global code prerequisite for unrelated specimens. |
| [#15 Direct S3-to-S3 RPC](https://github.com/techrote/USBaudio-ESP32S3/issues/15) | #49 | Physical connector/power admission precedes connection; then prove actual RPC, recovery, sustained behavior, and useful target performance. |
| [#16 Hub scaling](https://github.com/techrote/USBaudio-ESP32S3/issues/16) | None | Later cluster milestone; no current PR. |
| [#17 Stateful remote compute](https://github.com/techrote/USBaudio-ESP32S3/issues/17) | None | Later cluster milestone; no current PR. |
| [#18 Distributed audio](https://github.com/techrote/USBaudio-ESP32S3/issues/18) | None | Later cluster milestone; no current PR. |
| [#19 Windows cluster workbench](https://github.com/techrote/USBaudio-ESP32S3/issues/19) | None | Later cluster milestone; no current PR. |
| [#24 FX population](https://github.com/techrote/USBaudio-ESP32S3/issues/24) | Source integrated by merged #38 | Keep the umbrella open until its finite physical FX population slice and owner decision are recorded. |
| [#25 Synth population](https://github.com/techrote/USBaudio-ESP32S3/issues/25) | Source integrated by merged #38; #28 and #56 are related follow-ups | #56's fix needs its own USB/MIDI lifecycle acceptance; integrated profile qualification remains separately gated. |
| [#29 TTS foundry](https://github.com/techrote/USBaudio-ESP32S3/issues/29) | #30, with successors #35/#36 | Decide and physically qualify the baseline before treating stacked successors as independently promotable. |
| [#31 NEUROVOX feasibility](https://github.com/techrote/USBaudio-ESP32S3/issues/31) | #35, #40 | #35 branch parent/conflict must be resolved; #40 must sync and complete physical/owner gates. |
| [#32 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/issues/32) | #36, commissioning package #43 | #36 parent, PID, uploader, and physical gates first; regenerate #43 against the accepted current donor. |
| [#33 TTS target optimization](https://github.com/techrote/USBaudio-ESP32S3/issues/33) | #46 | Current-head target timing/memory/continuity data on an authorized identified board is required. |
| [#34 TTS physical qualification](https://github.com/techrote/USBaudio-ESP32S3/issues/34) | Candidate inputs #30/#35/#36/#40/#46; delivery #42/#43 | The delivery archive or a CI build is not a physical result. Use the issue as the single physical acceptance ledger with exact board, image, host, capture and owner authorization. |

### Dependency graph from current bases and PR descriptions

- **#23 → #28 evidence lineage:** #28 is a physical/capture successor that consumes the TRN-01 transport lineage. Refresh donor/source identities before any cross-PR qualification. This is not an instruction to merge #23 automatically or to treat #28's recorder result as source-sample continuity.
- **#30 → #35/#36 stacked source branches:** both child PRs currently target `tts/tts-foundry-001` at `fa5b4801…`, while #30 is now at `9cd0da54…`; GitHub reports both children DIRTY. Decide the #30 baseline, then retarget or sync each child and rerun its consumers before promotion.
- **#41 → #42 → #43 delivery stack:** #41 is merged on its delivery branch; #42 targets that branch and #43 targets #42. Keep this as a delivery chain, not a mainline firmware dependency. #43's current-donor package is downstream of #36 being resolved.
- **#38 → #56 corrective source:** #38 is already merged on current main; #56 addresses a reported synth-adapter lifecycle regression in that population. It does not close issue #25 by itself.
- **#14 → #15/#49 → #16–#19:** issue sequencing is M0 then later cluster milestones. This does not block independent FX, synth, TTS, transport, or topology work.

## Promotion standard: Draft/HOLD → ready for owner review

For each PR, first complete only the gates applicable to that specimen. Promotion requires a current, auditable decision record, not a common architecture:

1. **Exact branch and source identity:** head, intended base, donor pins, changed files and artifact/source hashes are current and documented. Reconcile stale bases and every `DIRTY` conflict without dropping unrelated evidence. Recheck GitHub merge state after the update.
2. **Software evidence:** run the PR’s exact-head required jobs and relevant consumers; keep failures and NOT-RUN explicit. A green rollup is build/host evidence only. If only documentation changes, run the repository’s relevant documentation/RAG checks.
3. **Independent review:** obtain and resolve formal review for the current diff. None was submitted on any open PR at this snapshot.
4. **Applicable physical evidence:** only after the owner authorizes an identified board and recovery plan. Match tested board, firmware image, USB identity, host, workload and raw receipt to the candidate. Resolve explicit FAIL/INCONCLUSIVE cases or obtain an explicit owner-approved rescope; do not relabel them PASS.
5. **Finite issue acceptance and owner decision:** name the finite slice being accepted, evidence/denominators, remaining limitations, and whether the long-lived umbrella stays open. A PR merge does not automatically close an umbrella or authorize release/flash.

## Recommended safe completion and merge order

This is a **recommendation**, not a report of accepted work. Gates may proceed on independent candidates where paths and hardware allocations do not collide.

1. **Repair software lineage first:** sync #23, #40, #44, #46 and #47 from current `main`; resolve DIRTY on #44/#47; decide the #30 parent and repair #35/#36 stack lineage. Preserve each tested image and evidence receipt. Run exact-head workflows after the final code/base change. This is branch hygiene, not promotion.
2. **Address the known current-main synth lifecycle regression:** complete owner-authorized #56 USB/MIDI stop/reopen and target-timing trials, add real concurrency/TSan evidence or document an accepted scope, and obtain review. If accepted, merge the narrow #56 fix before future integrated synth retests that depend on this adapter.
3. **Complete transport and capture evidence:** finish #23's shared-mode/lifecycle/on-wire/DAW gates or explicitly rescope its intended support; then refresh #28 against the accepted donor and run the source-index/CRC oracle plus integrated R1/R2/R3 physical trials. Keep their separate results and IDs. Merge only after review and owner acceptance for the finite transport and recorder scopes.
4. **Complete TTS baseline and successors:** use #34's owner-authorized allocation to qualify #30's exact UAC/CDC image and speech path. Decide its finite baseline disposition before promoting #35/#36. Resolve the child's base, PID identity and custom-profile upload; qualify each candidate separately. Recheck #40's exact image/current base and #46's matched float/Q15 target timing, memory, continuity and speech results. These are separate specimens, not one TTS merge bundle.
5. **Complete independent compute/topology trials:** resolve #47's base/conflict and qualify physical CDC plus host comparison; resolve #44's identity and qualify actual Windows PCM24 mapping/continuity. For #49, require owner electrical/connector admission before connecting boards, then qualify host/worker RPC, recovery, endurance and measured target-vs-host usefulness. These issue paths do not depend on one shared runtime.
6. **Close delivery-only work separately:** validate #42 against its own 003 archive on Windows and obtain the owner audition/review. Rebuild/review #43 only after the current #36 donor is accepted, then run exact-head Windows/package/PySerial checks. Keep these on their intended delivery bases unless the owner chooses a durable mainline documentation destination.

At present, this order yields **no merge-ready implementation PR**. `CLEAN` plus green checks does not clear an open physical, owner, review, identity, conflict, or current-base gate.

## Merge, verification, and rollback notes

For any later promotion, record the exact reviewed head and accepted base immediately before merge; confirm the current PR is still open, non-Draft, conflict-free, fully checked, formally reviewed and owner-accepted. Prefer an ordinary merge commit for source PRs so the tested source identity, donor lineage and retained negative evidence remain traceable. Merge one bounded candidate at a time. Do not combine source branches merely to reduce the PR count.

After a merge, verify the merge SHA and tree, run the affected exact-mainline build/consumer and documentation workflows, and retain links to run IDs and immutable artifacts. For physical claims, verify the installed image hash against the merged source and record the actual board/host capture; never infer board success from post-merge CI. Close only finite issues whose stated acceptance has been met; keep broader population issues open or explicitly rescope them.

If software verification regresses, stop further promotion, preserve logs/artifacts and use a revert of the single merge commit after confirming the revert diff. Keep the tested PR branch and its evidence intact; do not reset or rewrite published history. Hardware recovery is owner-controlled and must use the candidate's predeclared known-good image and recovery instructions; a source merge never triggers flashing.

## Snapshot provenance

The preceding provenance describes the original 15:25 historical snapshot: GitHub observations were collected on 2026-12-04 from a worktree based on `origin/main` `c3cc225d5517b4f4b63c520efaf030b985abd843`, after documentation-only PR #63 and with merged source integration #38 on main. Campaign 016, linked above, records the later main `c9bd7ec` snapshot after documentation-only PR #70 and the candidate syncs. Re-query all heads, bases, checks, reviews, issue states and physical owner allocation before acting on either dated snapshot.
