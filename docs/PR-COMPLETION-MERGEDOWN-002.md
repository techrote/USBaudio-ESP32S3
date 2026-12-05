# Repository PR completion and mergedown epic

**Original inventory snapshot:** 2026-12-04<br>
**Repository:** `techrote/USBaudio-ESP32S3`<br>
**Original snapshot main SHA:** [`3d8483123fcdd0e227abc291cc8c31f7ecae8cbb`](https://github.com/techrote/USBaudio-ESP32S3/commit/3d8483123fcdd0e227abc291cc8c31f7ecae8cbb)<br>
**Latest refresh:** Campaign 022, observed 2026-12-05 03:55 UTC before publication of this documentation update, main snapshot [`97c9d036da506c86df4f71d4beca2a2802865cba`](https://github.com/techrote/USBaudio-ESP32S3/commit/97c9d036da506c86df4f71d4beca2a2802865cba); see the Campaign 022 addendum at the end and the [current mergedown roadmap](PR-MERGEDOWN-ROADMAP.md). Earlier campaigns remain dated evidence, not present-day hardware claims.<br>
**Disposition:** active portfolio completion; docs-only PRs #72, #76 and #77 are merged. GitHub reports 26 open issues and 18 open PRs at this pre-publication snapshot; every open PR is Draft and none has a formal review. No implementation PR meets its declared promotion gates. #75 passes 9/9 exact-head hosted checks and #56 passes 18/18 including hosted ThreadSanitizer, but physical UAC/HID and USB/MIDI lifecycle gates remain NOT-RUN.

This document extends the historical [PR completion ledger](PR-COMPLETION-MERGEDOWN-001.md). It gives every currently open issue a visible implementation/coverage disposition, records every open PR's exact head and target branch at this snapshot, and defines how future completion campaigns move work to `main` without conflating software evidence, physical qualification, and owner acceptance.

The project charter remains population-first: complete useful, independently buildable specimens and curate them on their evidence. An open umbrella issue is not a demand to implement every candidate in its brainstorm list. A source-convergence PR is not automatically a mainline promotion. A green workflow, a mergeable API flag, or a successful recording is not itself acceptance.

## Repository rules and status vocabulary

Follow [AGENTS.md](../AGENTS.md), the [specimen delivery contract](SPECIMEN-CONTRACT.md), the [experimental lane charter](EXPERIMENTAL-LANES.md), and the [RAG evidence contract](rag/README.md). In particular:

- Keep implementations in independent specimen paths and preserve their provenance; do not create a mandatory shared runtime or force incompatible candidates together.
- Maintain separate `BUILD`, `HOST`, and `PHYSICAL` results with exact revisions, binaries, denominators, methods, and artifacts. `NOT-RUN`, `FAIL`, and `INCONCLUSIVE` remain explicit outcomes.
- Keep an implementation Draft/HOLD until its own executable, evidence, review, and applicable physical gates are complete. Do not infer a pass from another specimen or from a source-convergence build.
- `mergeable=true` means GitHub sees no branch conflict at that instant. It does not mean reviewed, qualified, owner-accepted, or ready to merge.
- Long-lived population and research issues need a finite agreed closure slice. Close an issue only after its stated finite acceptance is demonstrated, or replace an umbrella with scoped follow-up issues and an explicit disposition.

Status words in the tables below:

| Status | Meaning |
|---|---|
| **IMPLEMENTED** | Executable source exists; tests may still be outstanding. |
| **BUILD** | Exact target/host artifacts compile and their identities are recorded. |
| **HOST** | Host/oracle behavior is exercised; this does not establish target runtime behavior. |
| **PHYSICAL** | The exact identified board, firmware, host and workload were exercised with retained evidence. |
| **HOLD** | A required acceptance, review, integration or owner gate remains open. |
| **UNCLAIMED** | No current open PR implements the issue's initial executable slice. |

> The portfolio tables below preserve dated point-in-time audits. For the latest observed PR heads, checks, review state and blockers, use Campaign 022 at the end and the linked current roadmap; earlier snapshots remain historical evidence.

## Original snapshot summary (historical)

GitHub returned **26 open issues and 16 open PRs**. All 16 PRs were open Drafts. Latest retrieved Actions results were green where present; no exact-head workflow result was returned for #26, #37, or #43. Seven PRs were reported non-mergeable by GitHub. GitHub returned no submitted reviews or inline review threads for these 16 PRs; conversation comments can still carry requests and must be read before promotion. None is promoted by this snapshot. The earlier [#51 documentation ledger](https://github.com/techrote/USBaudio-ESP32S3/pull/51) is already merged at the main SHA above; its inventory remains historical and is not rewritten.

The best-established physical result remains TRN-01 in PR #23: native Windows UAC2, duplex digital identity, DSP, synthesis and controls were demonstrated on the identified Board A. Its strict shared-mode identity, lower periods, on-wire descriptor capture, playback-only, reconnect/suspend and DAW gates remain open. PR #28's R3 source continuity remains inconclusive. Details and source artifacts stay in each PR/specimen record.

### Relevant mainline merges already incorporated

- [#22 RAG convergence](https://github.com/techrote/USBaudio-ESP32S3/pull/22) established the accepted computational research and retrieval baseline.
- [#39 TTS USB identity](https://github.com/techrote/USBaudio-ESP32S3/pull/39) added the descriptor-only identity correction lane.
- [#48 DSP-03 capture integrity](https://github.com/techrote/USBaudio-ESP32S3/pull/48) validated complete target captures.
- [#50 WLD-01 nonlinear feedback](https://github.com/techrote/USBaudio-ESP32S3/pull/50) added an independent host specimen.
- [#51 PR completion ledger](https://github.com/techrote/USBaudio-ESP32S3/pull/51) added the historical point-in-time mergedown snapshot.

These merges do not close the remaining open issue umbrellas or qualify a different specimen.

## Open issue coverage and closure focus

This is an issue-level map, not a claim that each linked PR is accepted. “No PR” means no current open PR is a direct implementation candidate; it is not a decision to abandon the issue. Acceptance focus is intentionally concise; the issue body remains authoritative.

| Issue | Open candidate(s) / evidence lane | Coverage and remaining closure focus |
|---|---|---|
| [#1 USB transport](https://github.com/techrote/USBaudio-ESP32S3/issues/1) | [#23 TRN-01](https://github.com/techrote/USBaudio-ESP32S3/pull/23), [#28 physical DSP/transport](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | TRN-01 is a substantial UAC2 specimen. Finish its physical lifecycle/continuity and host gates. TRN-02 custom TinyUSB and the other proposed stacks remain independent, uncovered candidates. |
| [#2 USB topology](https://github.com/techrote/USBaudio-ESP32S3/issues/2) | [#44 TOP-01](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | Packed and padded PCM24 profiles are implemented. Resolve the USB identity collision and establish exact Windows endpoint/channel mapping and physical format admission. |
| [#3 DAW-FX](https://github.com/techrote/USBaudio-ESP32S3/issues/3) | [#27 FX population](https://github.com/techrote/USBaudio-ESP32S3/pull/27), related [#38 source integration](https://github.com/techrote/USBaudio-ESP32S3/pull/38) | Software candidates exist; physical USB playback → effect → recording continuity remains unestablished. The long-lived lane still needs deliberate candidate scope. |
| [#4 DAW synth](https://github.com/techrote/USBaudio-ESP32S3/issues/4) | [#26 synth population](https://github.com/techrote/USBaudio-ESP32S3/pull/26), [#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28), [#38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) | Several instruments exist. Integrated profile qualification and R3 source-sample continuity remain open; the standalone R3 recording does not close those gates. |
| [#5 DAW compute](https://github.com/techrote/USBaudio-ESP32S3/issues/5) | [#47 CMP-01](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | Bounded CDC Q15 FIR software slice exists. Establish actual transport, reference-checked useful work, comparison against local compute, and recovery before claiming a useful accelerator. |
| [#6 DAW plugin](https://github.com/techrote/USBaudio-ESP32S3/issues/6) | None | UNCLAIMED. Requires a real host/DAW workflow, bounded asynchronous communication, routing/latency evidence and disconnect fallback. |
| [#7 USB utilities](https://github.com/techrote/USBaudio-ESP32S3/issues/7) | Windows tools in [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23)/[#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28); first independent appliance [UTL-01 / #75](https://github.com/techrote/USBaudio-ESP32S3/pull/75) | UTL-01 has exact-head HID target and host checks; physical UAC/HID binding and streaming remain NOT-RUN. Keep #7 open for its longer-lived UTL-02/03/04 lane. |
| [#8 DSP alternatives](https://github.com/techrote/USBaudio-ESP32S3/issues/8) | Physical DSP studies in [#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28); related FX/synth candidates | Kernel measurements exist, but streaming-load comparisons are missing. Match algorithm, precision, quality and workload before comparing throughput. |
| [#9 PC-hosted USB clusters](https://github.com/techrote/USBaudio-ESP32S3/issues/9) | None | UNCLAIMED. Keep this independent of S3-hosted clustering in #14; establish PC topology, aggregate usefulness and independent-clock behavior. |
| [#10 embedded bridges](https://github.com/techrote/USBaudio-ESP32S3/issues/10) | None | UNCLAIMED optional lane. Choose a measurable bridge use case and local fallback; WiDAC/RF work in another repository is not implementation evidence here. |
| [#11 local analog](https://github.com/techrote/USBaudio-ESP32S3/issues/11) | None | UNCLAIMED optional lane. Requires an identified external codec/DAC, safe equipment plan and analog measurements; no wiring is implied. |
| [#12 wild-card](https://github.com/techrote/USBaudio-ESP32S3/issues/12) | [#50 WLD-01](https://github.com/techrote/USBaudio-ESP32S3/pull/50) merged | One useful host specimen is on main. The long-lived lane needs further finite candidates or an explicit rescope; #50 alone does not complete the population. |
| [#13 specimen qualification](https://github.com/techrote/USBaudio-ESP32S3/issues/13) | [#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28), [#37](https://github.com/techrote/USBaudio-ESP32S3/pull/37), [#38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) | Receipts and an audition collection exist. Complete independent, evidence-scoped comparison and curation; do not infer qualification from integration. |
| [#14 embedded USB cluster](https://github.com/techrote/USBaudio-ESP32S3/issues/14) | [#49 CLU-05](https://github.com/techrote/USBaudio-ESP32S3/pull/49); tracked through M0–M5 issues #15–19 | #49 is a first software slice for M0, not the umbrella result. Progress in the issue's M0–M5 order, or split and close only finite milestones. |
| [#15 direct S3-to-S3 RPC](https://github.com/techrote/USBaudio-ESP32S3/issues/15) | [#49](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | Host/worker source and hosted builds exist. Physical connector/role and power admission, actual RPC, measured runtime, sustained operation and fault recovery remain NOT-RUN. |
| [#16 hub scaling](https://github.com/techrote/USBaudio-ESP32S3/issues/16) | None | UNCLAIMED M1–M2. Pin host/hub support; prove one then two simultaneous workers and actual endpoint/pipe limits before scaling. |
| [#17 stateful remote compute](https://github.com/techrote/USBaudio-ESP32S3/issues/17) | None | UNCLAIMED M3. Measure resident-state workloads, state/session ownership, queue bounds, cancellation, failure and recovery against stateless transfer. |
| [#18 distributed audio](https://github.com/techrote/USBaudio-ESP32S3/issues/18) | None | UNCLAIMED M4. Demonstrate a useful distributed synthesis/DSP workload with a matched local baseline and sample-clock/continuity evidence. |
| [#19 Windows cluster workbench](https://github.com/techrote/USBaudio-ESP32S3/issues/19) | None | UNCLAIMED M5. Build an actual Windows operator/evaluation tool after real job submission and worker behavior exist; no mock dashboard acceptance. |
| [#24 FX population](https://github.com/techrote/USBaudio-ESP32S3/issues/24) | [#27](https://github.com/techrote/USBaudio-ESP32S3/pull/27), [#37](https://github.com/techrote/USBaudio-ESP32S3/pull/37), [#38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) | Six software candidates, audition delivery and cumulative source integration are distinct. Choose one integration path and qualify actual integrated USB streams. |
| [#25 synth population](https://github.com/techrote/USBaudio-ESP32S3/issues/25) | [#26](https://github.com/techrote/USBaudio-ESP32S3/pull/26), [#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28), [#37](https://github.com/techrote/USBaudio-ESP32S3/pull/37), [#38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) | Six software candidates plus physical research exist. Qualify the integrated profiles individually; a standalone instrument run does not qualify the cumulative tree. |
| [#29 TTS foundry](https://github.com/techrote/USBaudio-ESP32S3/issues/29) | [#30](https://github.com/techrote/USBaudio-ESP32S3/pull/30); successors #31–34 | MICROVOX/LPC-SPEAK are software-qualified; physical work is separated into #34. Decide finite baseline acceptance and preserve successor scopes. |
| [#31 NEUROVOX feasibility](https://github.com/techrote/USBaudio-ESP32S3/issues/31) | [#35](https://github.com/techrote/USBaudio-ESP32S3/pull/35), [#40](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | Research and conditioned candidates exist. Population adjudication and any target intelligibility/performance claims require independent evidence; hosted/conditioned audio is not target synthesis. |
| [#32 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/issues/32) | [#36](https://github.com/techrote/USBaudio-ESP32S3/pull/36); #45 fixture fix merged to that branch; #43 commissioning prep | Compiler/runtime is implemented. Custom-profile CDC upload, current donor alignment and end-to-end commissioning remain open. |
| [#33 TTS target optimization](https://github.com/techrote/USBaudio-ESP32S3/issues/33) | [#46](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | Host/parser/build work exists. Measure target timing, heap/stack and sustained continuity on exact S3 images before claiming optimization. |
| [#34 TTS physical qualification](https://github.com/techrote/USBaudio-ESP32S3/issues/34) | [#42](https://github.com/techrote/USBaudio-ESP32S3/pull/42), [#43](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | Delivery/evaluator assets are not physical execution. The issue requires a separately identified currently authorized board and retained actual capture/endurance evidence. |

## Open PR disposition snapshot

Head SHAs are abbreviated to 8 characters for navigation; refresh them before every decision. `API mergeable` is GitHub's conflict indication only. CI summaries are the latest results returned for each exact head on 2026-12-04; `not returned` is not a pass.

| PR | Candidate / head | Target branch | API mergeable | Exact-head checks | Disposition and next completion action |
|---:|---|---|:---:|---|---|
| [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | TRN-01 / `d9384645` | `main` | yes | 3 workflows passed | Strongest physical transport candidate; HOLD for shared-mode interpretation, low periods, lifecycle/reconnect/suspend, on-wire descriptors, DAW and owner acceptance. |
| [#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | DSP-03 physical / `12741dfa` | `main` | no | 2 passed | Reconcile from the eventual accepted #23 transport; finish source-index/CRC continuity and physically qualify the integrated R1/R2/R3 images. |
| [#26](https://github.com/techrote/USBaudio-ESP32S3/pull/26) | Synth population / `31fe3e36` | `main` | no | not returned | Preserve as a donor to #38 or independently promote after a deliberate choice; refresh base, run exact-head CI, and qualify physical integrated profiles. |
| [#27](https://github.com/techrote/USBaudio-ESP32S3/pull/27) | FX population / `4ea56d24` | `main` | no | 2 passed | Preserve as donor or independent source; resolve conflicts, refresh checks and perform physical full-duplex FX trials. |
| [#30](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | TTS foundry / `56f01b9a` | `main` | no | 2 passed | Resolve base integration; retain software qualification distinct from #34 physical acceptance; establish review and finite baseline disposition. |
| [#35](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | NEUROVOX / `2000f420` | `tts/tts-foundry-001` | yes | 2 passed | Keep stacked on #30 until its source/base decision; document independent population assessment and any target claims. |
| [#36](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | POLYGLOT / `0ef7203a` | `tts/tts-foundry-001` | yes | 2 passed | Keep stacked on #30; preserve #45 correction and complete current upload/commissioning review before promotion. |
| [#37](https://github.com/techrote/USBaudio-ESP32S3/pull/37) | Population audition package / `ddcbcdc7` | `main` | yes | not returned | Delivery-only package, not subsumed by #38. Revalidate archive provenance, obtain owner audition and exact-head checks. |
| [#38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) | Population source convergence / `25411c1a` | `main` | yes | 4 passed | Explicitly source convergence, not mainline promotion. Review its exact donor pins/tree and choose whether it replaces separate #26/#27 source promotion; physically qualify integrated profiles. |
| [#40](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | Conditioned NEUROVOX identity / `f57f61dd` | `main` | yes | 1 passed | Keep independently attributable; owner audition and target/physical speech acceptance remain separate. |
| [#42](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | Joint conditioned evaluator / `09cd5084` | `delivery/joint-recovered-002-windows` | yes | 1 passed | Keep as delivery stack; verify immutable archive and Windows admission; do not imply physical UAC acceptance. |
| [#43](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | Commissioning staging / `6e5ed2c7` | `delivery/joint-conditioned-003` | yes | not returned | Integrate tested serial deadline fix, regenerate/review assets against current POLYGLOT donor and run exact-head Windows/PySerial checks. |
| [#44](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | TOP-01 PCM24 / `ddbe645b` | `main` | no | 2 passed | Resolve reported PID collision and recorder/provenance findings, refresh base, rerun descriptor/host checks and physical format admission. |
| [#46](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | TTS target optimization / `2ac966ee` | `main` | yes | 2 passed | Exact-parser/build evidence is present; target timing, memory and sustained speech measurements still gate the optimization claim. |
| [#47](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | CMP-01 CDC FIR / `e3c3ca50` | `main` | no | 2 passed | Refresh base and checks; physically establish USB CDC enumeration, reference results, operation and recovery before issue acceptance. |
| [#49](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | CLU-05 USB RPC / `a69391e9` | `main` | no | 2 passed | Refresh after current main; physical connection/power admission, direct RPC, disconnect recovery and performance remain NOT-RUN. |

PR dependencies must be interpreted with the current base SHA, not just branch names. Principal relationships are: #23 → #28 transport consumption; #26 + #27 + #37 → #38 source/delivery convergence; #30 → #35/#36; #42 → #43; #14 → #15/#49 → later #16–19. #38 is not presumed to replace #37's frozen package. The cluster M0–M5 sequence is an issue dependency, not a mandatory shared runtime.

## Current refresh addendum — after PR #52 publication

This addendum supersedes the affected PR head, mergeability and check fields in the initial 2026-12-04 snapshot above. PR #52 merged the completion epic to `main` at [`d1f05dfcb1916de93f64be56880025983da0b58a`](https://github.com/techrote/USBaudio-ESP32S3/commit/d1f05dfcb1916de93f64be56880025983da0b58a). The issue count remains **26 open**. There are **16 open PRs, all Draft**. At **2026-12-04 03:19:55 UTC**, GitHub's mergeability query reported **7 non-mergeable**. This API value is transient; refresh it before acting. GitHub returned no submitted reviews or inline review threads for these 16 PRs at this check. Conversation history still needs to be read when promoting.

The #47 and #49 branches now include ordinary merge commits from the new main. Their mainline refreshes and all exact-head workflows passed. Physical gates remain **NOT-RUN**, so both PRs remain Draft/HOLD. The new checks supersede their older exact-head check references above. Branches not refreshed below should be treated as needing mainline integration before promotion.

| PR | Current head | Target | API mergeable | Current exact-head checks / next action |
|---:|---|---|:---:|---|
| #23 | `d9384645` | `main` (`d1f05dfc`) | no | 3 prior head workflows passed; sync and rerun after main update, then complete listed physical gates. |
| #28 | `12741dfa` | `main` (`d1f05dfc`) | no | 2 prior head workflows passed; reconcile #23 transport and source-continuity evidence. |
| #26 | `31fe3e36` | `main` (`d1f05dfc`) | no | no exact-head workflow returned; decide donor/promotion role and refresh before checks. |
| #27 | `4ea56d24` | `main` (`d1f05dfc`) | no | 2 prior head workflows passed; choose donor/promotion role and refresh before checks. |
| #30 | `56f01b9a` | `main` (`d1f05dfc`) | no | 2 prior head workflows passed; resolve TTS base and physical scope. |
| #35 | `2000f420` | `tts/tts-foundry-001` | yes | 2 head workflows passed; remains stacked and requires the #30 base decision. |
| #36 | `0ef7203a` | `tts/tts-foundry-001` | yes | 2 head workflows passed; remains stacked and needs current upload/commissioning review. |
| #37 | `ddcbcdc7` | `main` (`d1f05dfc`) | yes | no exact-head workflow returned; revalidate the delivery archive and owner audition. |
| #38 | `25411c1a` | `main` (`d1f05dfc`) | no | 4 prior head workflows passed; refresh the cumulative tree and choose the source integration path. |
| #40 | `f57f61dd` | `main` (`d1f05dfc`) | yes | 1 prior head workflow passed; complete owner audition/target scope. |
| #42 | `09cd5084` | `delivery/joint-recovered-002-windows` | yes | 1 head workflow passed; delivery evidence only, not physical UAC acceptance. |
| #43 | `6e5ed2c7` | `delivery/joint-conditioned-003` | yes | no exact-head workflow returned; integrate the tested serial-deadline fix and validate the current assets. |
| #44 | `ddbe645b` | `main` (`d1f05dfc`) | no | 2 prior head workflows passed; resolve reported PID collision and refresh. |
| #46 | `2ac966ee` | `main` (`d1f05dfc`) | yes | 2 prior head workflows passed; complete target timing/memory/continuity gates. |
| [#47](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `5c181aac` | `main` (`d1f05dfc`) | yes | [CMP-01 47256585596](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47256585596), [RAG 47256585613](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47256585613), [WLD-01 47256585673](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47256585673) passed. Physical CDC qualification remains NOT-RUN. |
| [#49](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `66ab0a88` | `main` (`d1f05dfc`) | yes | [CLU-05 47256584369](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47256584369), [WLD-01 47256584303](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47256584303), [RAG 47256584551](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47256584551) passed. Physical RPC/power/recovery gates remain NOT-RUN. |

### Refreshed implementation evidence

- **#47 CMP-01:** Merge head `5c181aac669363339533e81e21bcc5fc6b0bbf3c` has parents `e3c3ca50e8a143a98386fe0340ef650ced505304` and main `d1f05dfcb1916de93f64be56880025983da0b58a`. Local 17/17 Python checks and a clean ESP-IDF 5.5.6 target build passed; native C was unavailable locally, while exact-head hosted C conformance passed. Windows `core.autocrlf` changed the local raw-byte source digest, so the prior tracked firmware receipt/artifacts were retained. Physical USB CDC enumeration, traffic, recovery and target-versus-host performance remain NOT-RUN. Hosted bundle hashes and the full disposition are on [PR #47](https://github.com/techrote/USBaudio-ESP32S3/pull/47).
- **#49 CLU-05:** Merge head `66ab0a88ea5e517fbd37c97e2d686fbc000ae1ce` has parents `a69391e953a76a5c260fd04e20a230eecb992ee0` and main `d1f05dfcb1916de93f64be56880025983da0b58a`. Local GCC 13.3 ASan/UBSan protocol tests and ESP-IDF 5.5.6 host/worker target builds passed. Exact-head hosted native, host/worker firmware, RAG and WLD-01 jobs passed. Physical USB host/worker enumeration, power admission, RPC, disconnect recovery and runtime measurements remain NOT-RUN. Hosted bundle hashes and full image identities are on [PR #49](https://github.com/techrote/USBaudio-ESP32S3/pull/49).

These branch refreshes close base-integration and hosted-software checks only. They do not qualify the USB hardware path or make either implementation merge-ready.

## Completion order

1. **Keep the inventory current.** Update this snapshot only through an append-only campaign record below; do not silently rewrite historical decisions.
2. **Complete #23's transport gates.** Reproduce the exact current head, resolve its outstanding physical and host findings, and keep strict continuity independent of a green WAV/callback count. Do not make #28 a prerequisite for unrelated specimens.
3. **Complete one issue-scoped software candidate at a time.** #47, #49, and #44 can be prepared in parallel after exact-main refresh because their implementations differ, but physical power/connection or format-admission gates are separate. Do not merge an unqualified candidate to reduce the open-PR count.
4. **Choose a population integration path.** Review #26, #27, #37 and #38 as a set. Select independent promotion or the exact cumulative source tree; preserve donor branches and avoid duplicate source additions. Run cumulative checks after the final tree is selected.
5. **Resolve TTS dependencies deliberately.** Decide the #30 base, then update #35/#36 without collapsing separate identities. Keep #40, #46, and delivery PRs #42/#43 distinct. Issue #34 owns physical acceptance.
6. **Advance cluster milestones in order.** #49/#15 M0 first, then #16–19 only after predecessor evidence supports them. Keep #9 PC-hosted cluster work separate.
7. **Scope uncovered lanes.** For #6–11 and remaining #1–13/#24–25 population work, name an owner, candidate, exact executable and finite acceptance before starting another broad implementation.
8. **Close issues after evidence.** Update issue acceptance with exact PR/commit/artifact references. For long-lived umbrella issues, split completed finite work into a closure PR and new follow-up issues, or explicitly keep the umbrella open.

## Promotion and mergedown runbook

Use this runbook for each PR. It is deliberately stricter than checking the GitHub merge button.

### A. Scope and dependency check

1. Identify the exact issue acceptance slice, specimen ID, owning PR, consumer PRs, and whether the candidate is a donor, stacked branch, integration tree, evidence delivery, or mainline promotion.
2. Read current `AGENTS.md`, the specimen record, issue, PR description, all comments, submitted reviews and unresolved inline threads. Record any owner decision and its scope.
3. Confirm that the source branch contains only intended work and that a candidate is independently buildable under the [specimen contract](SPECIMEN-CONTRACT.md).

### B. Refresh source and resolve integration

1. Fetch current `main` and the PR head. Record exact source SHA, current target SHA, merge base, branch target and dependency SHAs.
2. Check whether the PR is behind, conflicting, stacked on an open branch, or includes a donor that has since merged. Do not rebase or force-push shared experimental history. Use an ordinary merge commit or a new successor branch when integration is needed.
3. Re-run checks after any source change. A prior green run against another SHA is not the current PR's result.
4. For cumulative PRs, verify every donor blob/mode, pin and artifact from the final tree; a detached preview is not a tested candidate.

### C. Evidence and independent review

1. Run native/offline tests, pinned host builds and exact-target builds that apply. Preserve machine-readable results and failure outputs.
2. Review descriptor/profile identity, endpoints, VID/PID uniqueness, sample/format mapping, and dependency licenses where relevant.
3. Verify artifact hashes and byte lengths against exact source/toolchain receipts. Distinguish local, hosted, and installed binaries.
4. Run the candidate's actual host and physical gates, with an independently checkable oracle and predeclared exclusions. Preserve failed and inconclusive attempts.
5. Inspect every review thread and requested change. Obtain the relevant owner evaluation for physical, product, audio or delivery acceptance; CI success does not replace it.

### D. Prepare and merge

1. Update the PR description, specimen record, catalogue and relevant RAG claims so they match current evidence and name every open limitation.
2. Confirm issue closure criteria are finite and satisfied. Keep unrelated proposed candidates open or move them to explicit follow-up issues.
3. Only after the above, mark the PR ready for review, confirm the intended merge method, and merge the exact reviewed head after the owner's merge authorization.
4. If any acceptance, independent review, safety, identity or owner gate is incomplete, keep Draft/HOLD and document the exact remaining action. Do not close the issue just because a PR was merged.

### E. Post-merge verification

1. Record the merge commit SHA and verify it exists on `main`.
2. Run or inspect post-merge checks on that exact commit. For firmware, confirm that the promoted source still builds and the artifact identities are known; physical reports remain attached to their tested source and image.
3. Check catalogue links, relative docs links and issue references after merge.
4. Close only the finite issue slice supported by the merged evidence. Keep successor or umbrella work linked and open.
5. Append the campaign result to [`PR-COMPLETION-EXECUTION-LOG.md`](PR-COMPLETION-EXECUTION-LOG.md), including failures, NOT-RUN gates, and the next independent action.

## Campaign record protocol

The execution log is append-only. Add one record per bounded campaign, with at least:

- UTC date, campaign purpose and contributor/reviewer;
- `main`, PR head, merge base and dependency SHAs;
- exact issue/PR scope and intended disposition;
- source/toolchain identities, profiles and firmware/host artifact hashes;
- commands/workflows executed, exact run IDs, results, counts and denominators;
- physical board identity and host context where applicable, without publishing secrets or unnecessary private identifiers;
- review-thread and owner-evaluation status;
- merge commit or explicit HOLD reason;
- post-merge verification and issue state;
- next action and accountable lane.

See [the execution log](PR-COMPLETION-EXECUTION-LOG.md) for this campaign's baseline and the reusable record template. Large raw evidence belongs in durable, hash-addressed artifacts; Git should keep essential manifests, representative fixtures and the claim index.

## Current refresh addendum — after PR #54 / Campaign 004

**Observed:** 2026-12-04 06:00 UTC. **Main:** `4476b2fc3605492c15f4eaef1be1ddb310f6a157`. GitHub reported 26 open issues and 16 open PRs; all 16 PRs are Draft. Mergeability below is the API's transient result at refresh time, not a promotion decision. This addendum supersedes only the affected head/base/check fields from the earlier snapshots; it does not rewrite their historical qualification evidence.

| PR | Current head | Target branch / SHA | API mergeable | Current position |
|---:|---|---|:---:|---|
| [#49](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `d461fdd6` | `main` / `4476b2fc` | yes | Exact-head firmware/native, WLD and RAG checks pass (6/6); physical host/worker connection, power admission, RPC and recovery remain NOT-RUN. |
| [#47](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `b9137265` | `main` / `4476b2fc` | yes | Exact-head firmware/native, host-qualification, WLD and RAG checks pass (5/5); physical CDC enumeration, traffic and recovery remain NOT-RUN. |
| #46 | `2ac966ee` | `main` / `768c0af7` | yes | Needs current-main sync and exact-head rerun; target timing, memory and continuity remain open. |
| #44 | `ddbe645b` | `main` / `768c0af7` | no | Conflicting; reported USB identity collision and physical format/channel admission remain open. |
| #43 | `9867776a` | `delivery/joint-conditioned-003` / `09cd5084` | yes | Staging-only; regenerate/review against the current #36 donor and run exact-head checks. Physical CDC and speech qualification are separate. |
| #42 | `09cd5084` | `delivery/joint-recovered-002-windows` / `3f5ab9f6` | yes | Delivery/evaluator candidate; owner audition and its stated Windows admission remain open. |
| #40 | `f57f61dd` | `main` / `768c0af7` | yes | Conditioned-identity candidate; owner audition and target scope remain open. |
| [#38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) | `80809add` | `main` / `c74760db` | yes | Corrected software source; exact-head checks passed 30/30 in Campaign 003. Sync with current main; 12 synth target variants and six FX images remain physically unqualified, and the requested formal review is outstanding. |
| #37 | `ddcbcdc7` | `main` / `768c0af7` | yes | Revalidate the pinned delivery archive and complete owner audition; exact current-head check status needs refresh. |
| #36 | `eb7cdf40` | `tts/tts-foundry-001` | yes | Stacked POLYGLOT candidate; reconcile the donor branch and complete current upload/commissioning checks before refreshing #43 assets. |
| #35 | `2000f420` | `tts/tts-foundry-001` | yes | Stacked NEUROVOX candidate; keep its parent/donor relationship explicit and complete its stated population/target review. |
| #30 | `56f01b9a` | `main` / `768c0af7` | no | Conflicting TTS foundry parent; resolve the base before promoting or updating stacked candidates. |
| [#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `adb586a7` | `main` / `4476b2fc` | yes | Current-main sync and strict-verdict correction reproduced; exact-head hosted checks pass 6/6. R3 frame-index/CRC source continuity and physical R1/R2/R3 TRN-01 qualification remain NOT-RUN; keep HOLD. |
| #27 | `4ea56d24` | `main` / `768c0af7` | no | Conflicting FX donor; sync and preserve its independent candidate identity before any promotion. |
| #26 | `31fe3e36` | `main` / `768c0af7` | no | Conflicting synth donor; refresh exact-head software checks and keep its relationship to #37/#38 explicit. |
| [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `c9564501` | `main` / `4476b2fc` | yes | Current-main sync; hosted checks pass 16/16. Physical UAC2 duplex and DSP evidence stands, while shared exact identity FAIL and on-wire descriptor/lifecycle/reconnect/suspend/DAW gates remain open; keep HOLD. |

PR #23 and #28 were synchronized with ordinary merge commits after the earlier snapshot; #47 and #49 were also refreshed and have exact-head green software checks. Those changes reduce branch drift but do not clear their physical acceptance gates. The updated exact runs, local test commands/results, and current dispositions are recorded in [Campaign 004](PR-COMPLETION-EXECUTION-LOG.md#campaign-004--refresh-transport-and-physical-dsp-prs). No implementation PR was promoted and no issue was closed.

## Current refresh addendum — after PR #38 merge and Campaign 005

**Observed:** 2026-12-04 07:57 UTC. **Main:** `4a255b390e7eda34517271bbedbd873eb94d2800`. GitHub reported 26 open issues and 13 open PRs; all 13 were Draft. PR #38 was merged to this main commit. The PR table below supersedes only the current head/base/check state; physical evidence and failed observations remain attached to the exact tested images and receipts.

### Mainline result

[PR #55](https://github.com/techrote/USBaudio-ESP32S3/pull/55) is the preceding docs-only merge at parent `d5097fd328056db1b3677d5fe93742cf0279fbb3`. [PR #38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) merged at main SHA `4a255b390e7eda34517271bbedbd873eb94d2800`, using corrected source head `5eb158e38e8b8fc09fdfb4a15cc70dc7113a43ab`. It absorbs the synth and FX donor histories from PRs #26, #27 and #37. Their cumulative source integration is now on main, but issues [#24 FX population](https://github.com/techrote/USBaudio-ESP32S3/issues/24) and [#25 synth population](https://github.com/techrote/USBaudio-ESP32S3/issues/25) remain open because integrated physical USB qualification and owner acceptance are outstanding. A post-merge adapter run also reproduced a stale CC120/CC123 panic crossing stop/reopen; corrective [PR #56](https://github.com/techrote/USBaudio-ESP32S3/pull/56) is under exact-head target CI and review. This issue does not qualify or invalidate the other instrument builds, but it remains a known synth lifecycle defect on main until a reviewed fix is promoted.

### Current open PRs

| PR | Head | Target | Mergeability / exact checks at observation | Remaining gate and disposition |
|---:|---|---|---|---|
| [#23 TRN-01](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `84d2ac23` | `main` / `4a255b39` | CLEAN; 16/16 checks passed | Keep Draft/HOLD: strict shared-mode identity fails; on-wire descriptors, playback-only lifecycle, reconnect, suspend/resume, DAW routing and lower stable buffering remain open. |
| [#28 USB-DSP-PHYSICAL-001](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `c34ef951` | `main` / `4a255b39` | CLEAN; exact-head hosted checks now pass 23/23 across runs 47290181990, 47290182105, 47290182107 and 47290182170. The earlier post-sync RAG run failed on a missing transport document/index entry; corrected documentation is in `c34ef951`. | Local retrieval structure passes (88 claims, 34 questions, 93 relative links); one top-12 retrieval miss is retained. Source-index continuity and integrated R1/R2/R3 physical runs remain NOT-RUN. |
| [#30 TTS foundry](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `fa5b4801` | `main` / `4a255b39` | CLEAN; 13/13 checks passed | Physical USB admission/audio tests remain NOT-RUN; keep Draft/HOLD. |
| [#35 NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | `e5ec776d` | `tts/tts-foundry-001` / `fa5b4801` | CLEAN; 12/12 checks passed | Stacked on #30; physical qualification and owner audition remain open. |
| [#36 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | `9cf3a27f` | `tts/tts-foundry-001` / `fa5b4801` | CLEAN; 15/15 checks passed | Stacked on #30; physical qualification and owner audition remain open. |
| [#40 conditioned speech identity](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `f57f61dd` | `main` / `768c0af7` | CLEAN; 1/1 check passed; base behind main | Owner audition and target scope remain open; refresh base before promotion. |
| [#42 joint conditioned evaluator](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | `09cd5084` | `delivery/joint-recovered-002-windows` / `3f5ab9f6` | CLEAN; 2/2 checks passed | Owner audition and stated Windows admission remain open. |
| [#43 speech commissioning assets](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | `9867776a` | `delivery/joint-conditioned-003` / `09cd5084` | CLEAN; no checks reported | Staging-only; regenerate against the current #36 donor and execute exact-head checks. |
| [#44 TOP-01 PCM24](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | `ddbe645b` | `main` / `768c0af7` | DIRTY; 4/4 checks passed; base behind main | Resolve branch conflicts, descriptor identity collision and physical Windows format/channel admission. |
| [#46 TTS target optimization](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | `2ac966ee` | `main` / `768c0af7` | CLEAN; 16/16 checks passed; base behind main | Sync and rerun; target timing, memory and streaming continuity remain unqualified. |
| [#47 CMP-01 CDC FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `b9137265` | `main` / `4476b2fc` | DIRTY; 5/5 checks passed; base behind main | Sync; physical CDC enumeration, traffic, useful-work reference and recovery remain NOT-RUN. |
| [#49 CLU-05 USB bulk RPC](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `d461fdd6` | `main` / `4476b2fc` | DIRTY; 6/6 checks passed; base behind main | Sync; physical host/worker admission, RPC, measured runtime, sustained operation and recovery remain NOT-RUN. |
| [#56 synth panic lifecycle fix](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `8db62bf7` | `main` / `4a255b39` | Draft; at observation 5 checks passed, 6 were running and 6 queued | Local GCC native suite and 46-case adapter fixture pass; target builds are in progress, independent review and physical USB/MIDI stop/reopen qualification remain open. |

All 13 remain Draft/HOLD. Green exact-head software checks establish their stated host/build scope only. The current snapshot did not establish physical qualification or formal submitted approval for any of these candidates.

## Follow-up refresh — PR #56 revision and documentation PR #57

**Observed:** 2026-12-04 08:09 UTC. Main remains `4a255b390e7eda34517271bbedbd873eb94d2800`. GitHub showed 26 open issues and 14 open PRs: 13 implementation candidates were Draft and the documentation refresh [PR #57](https://github.com/techrote/USBaudio-ESP32S3/pull/57) was ready for review. This follow-up supersedes only the PR #56 head/check state and the open-PR count above.

- **PR #56:** head `e2199729b256555e5ebc02023fb1b2d037a4623f`, based on current main; 5/17 exact-head checks had passed, six were running and six queued in [run 47294697923](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47294697923), with no failure observed. The revision fixes a reviewed race where a stale DSP iteration could consume a panic token from a future stream generation. It keeps the common per-event check on the 32-bit serial and reads the coherent 64-bit token only after that serial changes. A new deterministic fixture injects a new-generation CC120 and following Note On after the previous generation's DSP snapshot, verifies that the stale iteration does not consume it, and verifies that the next generation applies the panic while preserving the note. Local host suites pass; target CI and physical MIDI lifecycle remain open.
- **PR #57:** documentation head `00494dab3a719bff406c4d30b1873c6f3d9393f4` had 3/3 checks passing when first checked. This addendum updates the published snapshot before its merge; rerun checks on the resulting exact head before merging.
- No implementation PR was promoted by this refresh. Issues #24/#25 and the rest of the physical/owner acceptance work remain open.

### TTS firmware artifact identities

The exact hosted target artifacts for PR #30–#36 were downloaded and checked against their same-run receipts; this verifies the archived builds, not installation on a board:

| Specimen | VID:PID | Application image | Application SHA-256 | PSRAM |
|---|---|---:|---|---|
| MICROVOX (#30) | `303A:80C1` | 241,552 bytes | `5823f167ff22bdb956df5c5e36ae20c4c80415eeaf8ec72782b4705bd4df229c` | none |
| LPC-SPEAK (#30) | `303A:80C2` | 237,840 bytes | `7eaea32a81a7577eb6fafb27a29725c6a9d108a252ddbf16b76bb16110405e52` | none |
| NEUROVOX (#35) | `303A:80C3` | 240,544 bytes | `c20fcaf97c0d5905847fff8974108a2093d0a864fdf472bac0c2293bcae08ff6` | none |
| POLYGLOT (#36) | `303A:80C4` | 245,440 bytes | `51ec0bb87fa8d20a7788050a325302a15ca3c083f5753d19cc77a42d798c43c0` | none |

All four receipts identify ESP32-S3, ESP-IDF commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, Xtensa GCC 14.2.0, and configuration descriptor SHA-256 `918b4a7d89575c4a1673396d743c60487177a1209163377ff772e4ab17695ec0`. The first two target images were produced by PR #30's exact head; the successor images were produced by #35 and #36 respectively. They are separate source revisions, not one multi-image release.

### Hardware and next promotion sequence

No physical board was accessed or flashed during this documentation/mergedown refresh; the available COM16/COM27 ports were reserved by another agent. Current installed firmware and board identity therefore remain unverified here. Preserve all historical physical receipts at their original image hashes; do not infer current installation from a past receipt.

Next sequence: finish #28's exact-head CI and document that result; qualify the predeclared R3 sequence oracle and integrated profiles when the USB boards are available; resolve stale/conflicting bases (#40, #44, #46, #47, #49); complete owner auditions/admission for #42/#43 and the TTS specimens; then obtain the applicable independent reviews and owner acceptance before promoting implementation branches. Keep the merged #38 issue umbrellas open until their finite physical acceptance is met or they are explicitly rescoped into successor issues.

## Campaign 007 — PR #57 merge and PR #56 exact-head refresh

**Date:** 2026-12-04. **Main snapshot:** `baa1d1b079f39f3fd405149cc368c2ea77b89158`.

This entry appends a new status snapshot without changing earlier dated inventories or recommendations.

### Mainline merges and portfolio state

- [PR #38](https://github.com/techrote/USBaudio-ESP32S3/pull/38) remains merged at `4a255b390e7eda34517271bbedbd873eb94d2800`, carrying the cumulative synth/FX source integration.
- [Documentation PR #57](https://github.com/techrote/USBaudio-ESP32S3/pull/57) merged at `baa1d1b079f39f3fd405149cc368c2ea77b89158`.
- The current repository snapshot has 26 open issues and 13 open PRs. All 13 open PRs remain Draft/HOLD; none is reported merge-ready. This snapshot supersedes only the current PR count and the merge status of #57 above.

### PR #56 exact-head evidence

- Current head: [`aeaa9824ffe5e4f7f0c09d1dfc49ac210b2c519b`](https://github.com/techrote/USBaudio-ESP32S3/pull/56).
- Local host results: six synth specimens passed; transport passed with 9,604,774 assertions, 100,000 concurrent packets and 4,096 MIDI cases; transition suite passed 7/7; production-adapter fixture passed 62/62; adapter AddressSanitizer/UndefinedBehaviorSanitizer passed 62/62.
- Exact-head hosted CI passed 17/17 in [run 47298827599](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47298827599) on PR #56 head `aeaa9824ffe5e4f7f0c09d1dfc49ac210b2c519b`, targeting base `baa1d1b079f39f3fd405149cc368c2ea77b89158`.
- Physical USB/MIDI qualification remains NOT-RUN. Host tests and sanitizer runs do not establish device timing or hardware stop/reopen behavior.
- Disposition: keep PR #56 Draft/HOLD and not merge-ready while physical USB/MIDI qualification remains outstanding. Reassess the remaining review and physical gates after the hosted pass.

## Campaign 008 — current-main sync and exact-head gate refresh

**Observed:** 2026-12-04 10:00 UTC. **Main:** `f50f4a41523d1362558897cb1106779282301f1d`. GitHub reports **26 open issues** and **13 open PRs**; all 13 remain Draft. PRs [#38](https://github.com/techrote/USBaudio-ESP32S3/pull/38), [#57](https://github.com/techrote/USBaudio-ESP32S3/pull/57), and [#58](https://github.com/techrote/USBaudio-ESP32S3/pull/58) are merged. This addendum supersedes the earlier head/check/count snapshots above; it does not rewrite historical failures, receipts, or acceptance criteria. At the time of this snapshot, no PR had been merged in Campaign 008 and no issue had been closed.

| PR | Current head | Exact-head hosted result | Disposition |
|---:|---|---|---|
| [#23 TRN-01](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `d96922b5d094ab527d80287c895b27d9fb47ebb6` | **16/16 PASS**: [TRN-01 47304382286](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304382286), [RAG 47304382264](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304382264), [WLD 47304382237](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304382237) | Draft/HOLD. Smaller sustained capture profiles show position losses; a historical 40 ms loopback underflow remains unexplained. Shared-mode exactness and lifecycle/reconnect/suspend, descriptor and DAW gates remain open. |
| [#28 USB-DSP-PHYSICAL-001](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `0e711f00961539e20d7c48acb3e4aec8a44c26b1` | **23/23 PASS**: [native/instrument 47309682194](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47309682194), [embedded/consumer/Windows 47309682443](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47309682443), [RAG/computational/archive 47309682306](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47309682306), [WLD 47309682175](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47309682175) | Draft/HOLD. Strict byte/frame checks remain. CRC-invalid frames now expose ambiguous attribution and cannot cascade into false missing counts; missing count is a lower bound with corruption. This software fix does not establish R3 continuity; integrated R1/R2/R3 physical qualification is NOT-RUN. |
| [#56 synth panic lifecycle](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `23d64502fdb3dfe1b52e37c411712b3c47bbabe2` | **17/17 PASS**: [USB synth population 47304641656](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304641656) | Draft/HOLD. Target profiles build and native/sanitizer tests pass; physical USB/MIDI lifecycle and target timing remain NOT-RUN. |

PR #23 and PR #56 now include ordinary current-main merge commits; PR #28's strict-verdict correction is on its current-main candidate. These branch updates and green hosted workflows establish only the stated source/build/host scope. They do not satisfy physical transport, lifecycle, or owner acceptance.

A read-only Windows PnP inventory was inspected; no board was reset, flashed, or streamed in this campaign. COM16 and COM27 were reserved by another agent. Current board installations are unknown, and past receipts are not treated as present-tense identity evidence. The next promotion sequence remains: run the source-index continuity test on the exact installed R3 image and investigate the recorded TRN-01/R3 gaps; qualify transport lifecycle and the integrated R1/R2/R3 profiles; then complete the independent review/owner acceptance for each candidate. Until those gates are met, do not promote these PRs or close their related issues.

## Current refresh addendum — Campaign 009

**Observed:** 2026-12-04, approximately 11:22 UTC. **Main:** `4c530655b49afebd16d20c5765be72b1ed78960e`. GitHub reports 26 open issues and 13 open PRs, all Draft. [PR #59](https://github.com/techrote/USBaudio-ESP32S3/pull/59) is merged; its main commit is the current main SHA above. This table supersedes the Campaign 008 current-head/base/check snapshot only; earlier physical measurements and historical results remain tied to their recorded images.

Detailed implementation, artifact and validation notes are in the [Campaign 009 execution log](PR-COMPLETION-EXECUTION-LOG.md).

| PR | Current head → base | Exact-head software evidence | Remaining gate / disposition |
|---:|---|---|---|
| [#23 TRN-01](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `d96922b5` → `f50f4a41` | 16/16 in Campaign 008; not rerun after docs-only PR #59 | Draft/HOLD. Smaller sustained capture profiles show position losses; historical loopback underflow, shared-mode identity, descriptors, lifecycle, reconnect/suspend and DAW gates remain open. |
| [#28 USB-DSP-PHYSICAL-001](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `0e711f00` → `f50f4a41` | 23/23 in Campaign 008; not rerun after docs-only PR #59 | Draft/HOLD. R3 source-sample continuity, integrated R1/R2/R3 hardware, lifecycle and recovery remain NOT-RUN. |
| [#30 TTS foundry](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `16a51d52` → `4c530655` | 13/13: [TTS 47315989862](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47315989862), [identity 47315989901](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47315989901), [RAG 47315989739](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47315989739), [host 47315989679](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47315989679) | Draft/HOLD. Physical UAC/CDC enumeration, audio continuity, resource/timing, reconnect and owner audition remain NOT-RUN. |
| [#40 conditioned NEUROVOX identity](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `a4500586` → `4c530655` | 1/1: [exact PR head 47322202031](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47322202031). Source artifact [15833547057](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47320080443/artifacts/15833547057) normalized to prior adjudicated image, but full hashes differ. | Draft/HOLD. Population adjudication covers artifact 15569085250 only; exact artifact 15833547057 still requires adjudication. Physical enumeration, installation and audition remain NOT-RUN. |
| [#56 synth panic lifecycle](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `2b4c3c14` → `4c530655` | 17/17: [USB synth population 47322674030](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47322674030) | Draft/HOLD. Physical USB/MIDI lifecycle and target timing remain NOT-RUN. The adapter fixture is deterministic and is not TSan/concurrent-scheduling evidence. |

No implementation PR was merged in Campaign 009; #59 was documentation-only. The code candidates above remain on explicit physical or artifact-adjudication holds. PRs #23/#28 are one docs merge behind and have not been rerun on current main. No board was accessed or flashed, and no issue was closed.

## Current refresh addendum — Campaign 010

**Observed:** 2026-12-04, 13:38 UTC. **Main:** `21ec077427e4faac0a88d757763e86d1d671fb52`, including docs-only PR #60. The repository has 26 open issues and 13 open PRs; all open PRs are Draft. The table supersedes the prior current head/base/check snapshot. Historical receipts remain scoped to their original images and branches.

| PR | Current head → target base | Latest exact software evidence observed | Remaining gate / disposition |
|---:|---|---|---|
| [#23 TRN-01](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `d96922b5` → `f50f4a41` | 16/16 on its current head in [TRN-01 47304382286](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304382286), [RAG 47304382264](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304382264), and [WLD 47304382237](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304382237); not rerun after main advanced | Draft/HOLD. Sustained position losses at smaller profiles, historical loopback underflow, shared-mode identity, on-wire descriptor confirmation, lifecycle/reconnect/suspend, DAW routing and lower-buffer qualification remain open. |
| [#28 USB-DSP-PHYSICAL-001](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `0e711f00` → `f50f4a41` | 23/23 on its current head in [native/instrument 47309682194](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47309682194), [embedded/consumer/Windows 47309682443](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47309682443), [RAG 47309682306](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47309682306), and [WLD 47309682175](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47309682175); not rerun after main advanced | Draft/HOLD. R3 source-sample continuity, lifecycle/recovery and integrated R1/R2/R3 physical tests remain NOT-RUN; historical gaps remain preserved. |
| [#30 TTS foundry](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `16a51d52` → `4c530655` | 13/13 in [TTS 47315989862](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47315989862), [identity 47315989901](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47315989901), [RAG 47315989739](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47315989739), [WLD 47315989679](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47315989679) | Draft/HOLD. UAC/CDC Windows admission, streaming continuity, timing/resources, reconnect and owner audition remain NOT-RUN. |
| [#35 NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | `e5ec776d` → `fa5b4801` (#30) | 12/12: [NEUROVOX 47288723203](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288723203), [consumer 47288724162](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288724162) | Draft/HOLD; currently CONFLICTING with its stacked base. Physical USB, timing, resource and owner evaluation remain NOT-RUN. |
| [#36 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | `9cf3a27f` → `fa5b4801` (#30) | 15/15: [TTS-04 47288604822](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288604822), [consumer 47288605068](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288605068), [identity 47288604858](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288604858) | Draft/HOLD; currently CONFLICTING with its stacked base. Physical USB, timing, resource and owner evaluation remain NOT-RUN. |
| [#40 conditioned NEUROVOX identity](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `140b9323` → current main `21ec0774` | Exact clean-image replay passed in [run 47329213527](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47329213527); archive [15837707745](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47329213527/artifacts/15837707745) contains the byte-identical adjudicated bootloader, partition and app tuple | Draft/HOLD. Firmware artifact identity is resolved for that tuple; Windows enumeration, install, CDC/control, capture, target suitability/timing and owner audition remain NOT-RUN. |
| [#42 joint conditioned evaluator](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | `09cd5084` → `3f5ab9f6` (#41) | 2/2 at the recorded head; owner/workflow evidence in prior campaigns | Draft/HOLD. Owner audition and Windows admission remain outstanding. |
| [#43 speech commissioning assets](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | `9867776a` → `09cd5084` (#42) | No hosted checks reported at the recorded head | Draft/HOLD. Staging-only; needs current donor reconciliation and exact-head checks plus owner evaluation. |
| [#44 TOP-01 PCM24](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | `ddbe645b` → `768c0af7` | 4/4 at recorded head; currently CONFLICTING and stale base | Draft/HOLD. Resolve branch conflict/identity collisions; Windows PCM24 format/channel and physical stream admission remain open. |
| [#46 TTS target optimization](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | `2ac966ee` → `768c0af7` | 16/16 at recorded head; stale base | Draft/HOLD. Target timing, memory and streaming continuity remain unqualified. |
| [#47 CMP-01 CDC FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `b9137265` → `4476b2fc` | 5/5 at recorded head; currently CONFLICTING and stale base | Draft/HOLD. Physical CDC enumeration, traffic, output comparison, reconnect and target-vs-host measurements remain NOT-RUN. |
| [#49 CLU-05 direct USB RPC](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `d71d60b4` → current main `21ec0774` | Exact current-head checks passed **6/6**: [CLU-05 47345071364](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47345071364), [RAG 47345071344](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47345071344), and [WLD 47345071442](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47345071442). Host app at source tree `3f028a36f6abdfafcf754ef456b7a0301012fe06`: 221,568 bytes, SHA-256 `86fb0a1d4e0afac0e5bf814ac5624a36ff00a2bfdee0794cb76d9a79642bafdc`, [artifact 15848035351](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47345071364/artifacts/15848035351), archive SHA-256 `00d94354e7ba319a2895d6f45cfbd8331054813d95cd5dea91472b90419b5206`; worker app 218,528 bytes, SHA-256 `1a9aaa609754bb44c4d2237d5fb34cf68d29c8114877605d9997d162947cf5a2`, [artifact 15846013619](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47345071364/artifacts/15846013619), archive SHA-256 `9d90f6e1f8ec06b6134da342cc1139d389eb359d727f419171bb93eea4ffc0e5`. Both images were downloaded and rehashed against their build receipts and SHA256SUMS; host/worker receipts identify source `d71d60b4`, ESP-IDF v5.5.6 and Xtensa GCC 14.2.0. | Draft/HOLD. The offline transcript and host/worker software builds pass; no physical connector/power admission, peer enumeration/RPC, recovery, endurance, or target runtime measurements have been executed. It is not a captured USB trace and does not prove compute offload or audio deadlines. |
| [#56 synth panic lifecycle](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `83634c27` → current main `21ec0774` | **17/17 PASS** on current head: [USB synth population 47339204122](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47339204122). Includes 4 native/compiler/sanitizer jobs, offline audition/evidence and 12 UAC/MIDI target profile builds. Two read-only Luna6 Max reviews found the uncovered publication race, and one independently confirmed the production-path fix and test. | Draft/HOLD. Source correction is now software/build-qualified; physical USB/MIDI lifecycle, target timing and owner acceptance remain NOT-RUN. The deterministic re-entrant fixture does not establish scheduling under true simultaneous tasks or TSan. |

PR #60 was a documentation-only merge. Campaign 010 has not merged an implementation PR and has closed no issue. No board was accessed or flashed in this campaign. Green builds, offline oracle tests and exact artifact replay establish only their stated software scope. Keep the remaining 26 issues open against their acceptance criteria. The immediate promotion work is the physical USB/MIDI qualification for #23/#28/#30/#40/#56, owner-approved connector/power admission and peer tests for #49, stale-base and merge-conflict resolution for #35/#36/#44/#47, and owner Windows admission/audition for #42/#43.

## Current refresh addendum — Campaign 011, post-PR #61 merge

**Observed:** 2026-12-04 14:07 UTC. **Main:** `04056385d3704f9176fb6ff7a73807bb85121ac4`. GitHub reported 26 open issues and 13 open PRs; all 13 implementation PRs are Draft. This addendum supersedes the current head/base/check table in Campaign 010. Earlier measurements and failed observations remain attached to their original source and artifact identities.

### Mainline result

[PR #61](https://github.com/techrote/USBaudio-ESP32S3/pull/61) merged the Campaign 010 documentation refresh at `04056385d3704f9176fb6ff7a73807bb85121ac4` (merge time 2026-12-04 13:43:22 UTC). Its exact-head RAG check [47346382953](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47346382953) passed 2/2. This was documentation-only; it closed no issue and promoted no implementation PR.

### Current open PR inventory

All heads, bases and merge-state values below were retrieved from GitHub at this snapshot. A passing check count describes the recorded head; it does not clear the remaining physical, review, donor, or owner gate.

| PR | Head → target branch/base | GitHub / hosted state | Remaining gate / disposition |
|---:|---|---|---|
| [#56 synth panic lifecycle](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `1e278bbd` → `main` / `04056385` | CLEAN; exact-head synth workflow [47346728970](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47346728970) passed 17/17 | Draft/HOLD. Physical USB/MIDI stop/reopen, target timing, concurrent scheduling/TSan evidence, and owner acceptance remain NOT-RUN. |
| [#49 CLU-05 USB bulk RPC](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `512f86f6` → `main` / `04056385` | CLEAN; exact current-head checks passed 6/6: [CLU-05 47349625768](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47349625768) 3/3, [RAG 47349625855](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47349625855) 2/2, [WLD 47349625922](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47349625922) 1/1. Latest downloaded/rehashed images at source `54f37a1` are host 221,568 B `25f416ace19ff6a0a59de6a33e58235a61eb93bb5ec2df65fcdd563d5263829f` and worker 218,528 B `d8e2f7303ed32417d439dfea405bde563445fef8f5ab3c0bb64ae967e1cfb100`. | Draft/HOLD. Electrical/connector admission, peer enumeration/RPC, disconnect recovery, endurance and S3 runtime performance remain NOT-RUN. Not USB Audio Class and no audio offload claim. |
| [#47 CMP-01 CDC FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `b9137265` → `main` / `4476b2fc` | DIRTY; 5/5 recorded software checks passed; base behind main | Draft/HOLD. Resolve conflict, then physical CDC enumeration, reference-checked traffic, reconnect and target-vs-host measurements. |
| [#46 TTS target optimization](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | `2ac966ee` → `main` / `768c0af7` | CLEAN; 16/16 recorded checks passed; base behind main | Draft/HOLD. Sync and rerun; float/Q1.15 target timing, memory, continuity and recovery remain NOT-RUN. |
| [#44 TOP-01 PCM24](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | `ddbe645b` → `main` / `768c0af7` | DIRTY; 4/4 recorded checks passed; base behind main | Draft/HOLD. Resolve conflict and USB identity collision; verify Windows PCM24 format/channel mapping and physical streams. |
| [#43 speech commissioning assets](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | `9867776a` → `delivery/joint-conditioned-003` / `09cd5084` | CLEAN; no hosted checks reported | Draft/HOLD. Regenerate against the current #36 donor, run exact-head checks, independent review and owner evaluation. |
| [#42 joint conditioned evaluator](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | `09cd5084` → `delivery/joint-recovered-002-windows` / `3f5ab9f6` | CLEAN; 2/2 recorded checks passed | Draft/HOLD. The 003 package still needs Windows admission and owner audition; the earlier Windows pass applies only to 002. Independent review is unsubmitted. |
| [#40 conditioned NEUROVOX identity](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `140b9323` → `main` / `21ec0774` | CLEAN; 1/1 recorded check passed; base behind main | Draft/HOLD. Sync and rerun; install/enumeration, CDC/control, audio capture, target suitability/timing, external PID allocation and owner audition remain open. |
| [#36 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | `9cf3a27f` → `tts/tts-foundry-001` / `fa5b4801` | DIRTY; 15/15 recorded checks passed; stacked base is behind #30 | Draft/HOLD. Reconcile donor/conflict, rerun upload/commissioning checks, then refresh #43 assets; physical qualification and owner audition remain open. |
| [#35 NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | `e5ec776d` → `tts/tts-foundry-001` / `fa5b4801` | DIRTY; 12/12 recorded checks passed; stacked base is behind #30 | Draft/HOLD. Reconcile parent/base before reconsideration; target/physical evaluation and owner review remain open. |
| [#30 TTS foundry](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `16a51d52` → `main` / `4c530655` | CLEAN; 13/13 recorded checks passed; base behind main | Draft/HOLD. Sync/rerun; UAC/CDC Windows admission, capture continuity, target resources/timing, reconnect/suspend and owner audition remain NOT-RUN. |
| [#28 USB-DSP-PHYSICAL-001](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `0e711f00` → `main` / `f50f4a41` | CLEAN; 23/23 recorded checks passed; base behind main | Draft/HOLD. R3 sequence-oracle/source-sample continuity and integrated R1/R2/R3 lifecycle/physical qualification remain NOT-RUN. |
| [#23 TRN-01 UAC2](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `d96922b5` → `main` / `f50f4a41` | CLEAN; 16/16 recorded checks passed; base behind main | Draft/HOLD. Shared-mode strict identity, descriptor evidence, playback-only lifecycle, reconnect/suspend, DAW routing and lower stable periods remain open. |

### Promotion conclusion and next order

No implementation PR satisfies its present promotion contract. The closest delivery candidate is #42, but it still needs Windows admission, owner audition and independent review. The nearest main-target source candidates (#40, #46, #30, #23 and #28) remain gated by physical or owner evidence. Do not promote based on CLEAN merge state or hosted CI alone.

Recommended order: (1) continue the common transport's physical continuity and lifecycle work in #23/#28; (2) qualify the generation-scoped #56 correction on USB/MIDI; (3) admit the #49 two-board electrical path before connecting or measuring it; (4) resolve main-base drift for #30/#40/#46 and stacked donor conflicts #35/#36 before their physical TTS studies; (5) resolve #44/#47 source conflicts before hardware trials; (6) complete #42/#43 owner Windows admission and speech review. Preserve Draft/HOLD and keep all 26 issues open until their finite acceptance slices are met or explicitly rescoped.

No board was accessed, reset, connected, streamed, or flashed during Campaign 011. No issue was closed and no implementation PR was merged.

## Current refresh addendum — Campaign 012, post-PR #62 merge

**Observed:** 2026-12-04 14:26 UTC. **Main:** `fdb14402b9867456c3bcddd33b829e199d8ab027`. This addendum supersedes the current-head, base, and workflow fields for #49 and #56 in Campaign 011; earlier artifact tuples remain bound to their original source revisions.

### Mainline and exact-head results

- [PR #62](https://github.com/techrote/USBaudio-ESP32S3/pull/62) merged the Campaign 011 ledger refresh at `fdb14402b9867456c3bcddd33b829e199d8ab027`. Its exact-head RAG/archive workflow [47351573109](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47351573109) passed 2/2. PR #61 and #62 were documentation-only; neither closed an issue or promoted implementation firmware.
- **PR #49 CLU-05:** current head `5f82202be6ef044e7102b54f3ab46acef343b4f9`, based on current main `fdb14402b9867456c3bcddd33b829e199d8ab027`; GitHub reports open, Draft, and mergeable. Exact-head checks passed **6/6**: CLU-05 [47352195685](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47352195685) 3/3, RAG [47352195512](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47352195512) 2/2, and WLD [47352195628](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47352195628) 1/1. The verified application images documented in the PR remain tied to source `54f37a1`; the later head adds documentation and syncs the docs-only main change. Physical connector/power admission, peer enumeration/RPC, disconnect recovery, endurance, target-runtime comparison and independent review remain outstanding. Keep Draft/HOLD.
- **PR #56 synth panic lifecycle:** current head `ee0b85d340affb2879c96a7bd42d9a53816148a2`, based on current main `fdb14402b9867456c3bcddd33b829e199d8ab027`; GitHub reports open, Draft, and mergeable. Exact-head synth workflow [47352243184](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47352243184) passed **17/17**: four native/compiler/sanitizer jobs, offline audition/evidence, and twelve pinned UAC/MIDI profile builds. The source change remains limited to `support/synth-uac2/main.c` and `support/synth-uac2/tests/test_main.c`. Physical USB/MIDI stop/reopen, target timing, true concurrent scheduling/TSan evidence, owner acceptance and independent review remain outstanding. Keep Draft/HOLD.

### Promotion decision

At this snapshot GitHub lists **26 open issues and 13 open PRs**. All open PRs remain Draft; no submitted review, review thread, or requested reviewer was returned by the portfolio audit. No implementation PR meets its stated promotion gate. #49 and #56 are the strongest software-qualified mainline candidates, but their physical and review/owner gates are not optional. The other PRs retain the physical, owner, donor, stale-base, or conflict blockers recorded in Campaign 011.

No hardware was accessed, reset, or flashed during Campaign 012. No implementation PR was merged and no issue was closed. The next likely promotion slice is single-board USB/MIDI lifecycle and target-timing qualification for #56 when the allocated board can be used without interrupting other experiments; then proceed with the electrical admission and two-board runtime gates for #49. Recheck actual board allocation and PR state before those operations.
## Current refresh addendum — Campaign 013, post-PR #64 merge

**Observed:** 2026-12-04 17:35 UTC. **Main:** bef949bc632bc190ca7ebac8ba5f17cfa1e069ab. The previous refreshes remain historical snapshots; this addendum records the newer live portfolio state. The execution details and evidence for PRs #64–#66 are in the [Campaign 013 log](PR-COMPLETION-EXECUTION-LOG.md).

### Mainline and portfolio state

[PR #64](https://github.com/techrote/USBaudio-ESP32S3/pull/64), the documentation-only completion roadmap, merged to main at bef949bc632bc190ca7ebac8ba5f17cfa1e069ab on 2026-12-04 15:34:12 UTC. The merge closed no issue and changed no firmware or physical qualification.

The live pre-refresh portfolio query returned 26 open issues and 15 pre-existing open PRs. All 15 were Draft and no formal review submission was present. GitHub reported mergeable=false for #35, #36, #44 and #47. None of the 15 implementation/evaluation PRs satisfies its stated promotion gate. The table below captures those 15 PRs before the separate Draft documentation PR from Campaign 013 is opened; after opening that PR, the total open-PR count will be one higher.

### Current open PR inventory

| PR | Current head → target base | GitHub state and exact-head checks observed | Remaining physical, owner or merge gate |
|---:|---|---|---|
| [#66 DSP-01/02 matched FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/66) | 1686bab780b408762438141a74e669ed53881996 → main / bef949bc632bc190ca7ebac8ba5f17cfa1e069ab | Draft; mergeable=true; all 5 hosted jobs pass: [DSP host/S3 47387183900](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47387183900) 2/2, [RAG/archive 47387184167](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47387184167) 2/2, [WLD 47387183924](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47387183924) 1/1. | Physical S3 under real USB load, UAC enumeration, playback/capture continuity, target deadlines, suspend/resume and reconnect remain NOT-RUN; issue #8 remains open. |
| [#65 FX-11 stereo compressor](https://github.com/techrote/USBaudio-ESP32S3/pull/65) | 23b419744d7b3881fb0fc0202c1f9dd7d2c0595e → main / bef949bc632bc190ca7ebac8ba5f17cfa1e069ab | Draft; mergeable=true; 14/14 hosted jobs pass: [FX population 47374301675](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47374301675) 11/11, [RAG/archive 47374301693](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47374301693) 2/2, [WLD 47374301978](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47374301978) 1/1. | Windows physical enumeration, playback/capture, duplex continuity, on-wire descriptors, recovery, target timing/CPU capacity, suspend/resume and reconnect remain NOT-RUN. Local aggregate package assembly is NOT-RUN. |
| [#56 synth panic lifecycle](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | a4172f9dce47f3ecb9899326d1e7e08ca6d2475b → main / c3cc225d5517b4f4b63c520efaf030b985abd843 | Draft; mergeable=true; [synth qualification 47355406290](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47355406290) passes 17/17. | Physical USB/MIDI stop-reopen, target timing, lifecycle repetition, true concurrent scheduling/TSan evidence, owner acceptance and independent review remain open. |
| [#49 CLU-05 direct USB RPC](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | 81d821481a576e209dcde0f84568093e87cfcfbd → main / c3cc225d5517b4f4b63c520efaf030b985abd843 | Draft; mergeable=true; 6/6 pass: [CLU-05 47355402282](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47355402282), [RAG 47355402261](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47355402261), [WLD 47355402200](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47355402200). | Owner-approved VBUS/current/backfeed admission, physical peer enumeration/RPC, disconnect recovery/endurance, on-device runtime performance and CDC comparison remain NOT-RUN. |
| [#47 CMP-01 CDC FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | b91372650fd82ca0dc42013eea415141fc005477 → main / 4476b2fc3605492c15f4eaef1be1ddb310f6a157 | Draft; mergeable=false; [CMP 47275462039](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275462039), [RAG 47275462081](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275462081), [WLD 47275462037](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47275462037) pass. | Resolve merge blocker; owner authorization before board writes; physical CDC traffic/output, reconnect and target-vs-host performance remain NOT-RUN. |
| [#46 TTS target optimization](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | 2ac966eeea7d19b5004e43e7ae35765a14459c6a → main / 768c0af7e81d6bbd490b41e8b4c214626e1087ec | Draft; mergeable=true; [target comparison 47134087068](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47134087068) and [RAG 47134086930](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47134086930) pass. | Issue #33 requires owner authorization for an identified board; S3 render timing, latency, memory margin, continuity, reconnect and audition remain NOT-RUN. |
| [#44 TOP-01 PCM24](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | ddbe645b5b358f1de144f44bcc3efcf56756f742 → main / 768c0af7e81d6bbd490b41e8b4c214626e1087ec | Draft; mergeable=false; [offline 47037951814](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47037951814) and [RAG 47037951829](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47037951829) pass. | Resolve merge blocker; physical Windows UAC formats/maps, exact sequence capture, latency, continuity, reconnect and suspend/resume remain NOT-RUN. |
| [#43 speech commissioning assets](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | 9867776a619e0cfb6d8f3e5236b4b42bc40b5f15 → delivery/joint-conditioned-003 / 09cd5084288240b6d7f3a1cf3109ccc4c14dec3c | Draft; mergeable=true; no hosted workflow run returned on this head; local Windows validation recorded 15/15 session, 10/10 package, and 5/5 receipt tests. | Regenerate/review assets against the changed #36 donor; independent review and exact-head checks remain absent. Physical CDC/deployment/release/merge remain on hold. |
| [#42 joint conditioned evaluator 003](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | 09cd5084288240b6d7f3a1cf3109ccc4c14dec3c → delivery/joint-recovered-002-windows / 3f5ab9f6316c9c8376398720fd710d018e3597ca | Draft; mergeable=true; [Windows admission 46826679052](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46826679052) passes 2/2. | Owner offline audition and independent Speech review remain requested; physical, streaming, deployment, release and merge are explicitly held. Stacked delivery branch, not a mainline PR. |
| [#40 conditioned NEUROVOX identity](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | 140b9323b881315cde23c1f59add45ee4a0c5e14 → main / 21ec077427e4faac0a88d757763e86d1d671fb52 | Draft; mergeable=true; [identity workflow 47329213527](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47329213527) passes. | Physical USB enumeration/install, capture/CDC, target timing, owner audition, external VID/PID allocation and release remain NOT-RUN/HOLD. |
| [#36 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | 9cf3a27f339a610c6cf8199ad30b7e34394253a8 → tts/tts-foundry-001 / fa5b4801d87c66283bc707193cb4f1a1eb24753f | Draft; mergeable=false; [identity 47288604858](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288604858), [POLYGLOT 47288604822](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288604822), [foundry 47288605068](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288605068) pass. | Resolve merge blocker and colliding PID 303A:80B4; physical USB/control/audio, target resources/timing, continuity and owner audition under issue #34 remain NOT-RUN. |
| [#35 NEUROVOX research](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | e5ec776d9f228ddb354f2be55443012bb80c658a → tts/tts-foundry-001 / fa5b4801d87c66283bc707193cb4f1a1eb24753f | Draft; mergeable=false; [NEUROVOX 47288723203](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288723203) and [foundry 47288724162](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47288724162) pass. | Resolve merge blocker and identity overlay; physical USB/capture/timing/resources/continuity/reconnect/audition and owner authorization under issue #34 remain open. |
| [#30 TTS foundry](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | 9cd0da547a74dfa92235605954a102ef903cb6e7 → main / c3cc225d5517b4f4b63c520efaf030b985abd843 | Draft; mergeable=true; all four workflows pass: [foundry 47360805356](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47360805356), [identity 47360805267](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47360805267), [RAG 47360805384](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47360805384), [WLD 47360805342](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47360805342). | Issue #34 device authorization and physical UAC/CDC, continuity, target timing/resources, reconnect, intelligibility and owner audition remain open. |
| [#28 USB-DSP-PHYSICAL-001](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | f41c01f99d222a64e9f796e941a689893aad07e1 → main / c3cc225d5517b4f4b63c520efaf030b985abd843 | Draft; mergeable=true; 24/24 pass: [DSP/embedded/consumer 47360093947](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47360093947), [synth 47360093986](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47360093986), [RAG 47360094000](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47360094000), [WLD 47360094424](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47360094424). | Integrated R1/R2/R3 physical qualification and source-index/CRC continuity remain open; prior sustained R3 sample-position gaps are unresolved. |
| [#23 TRN-01 UAC2](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | d96922b5d094ab527d80287c895b27d9fb47ebb6 → main / f50f4a41523d1362558897cb1106779282301f1d | Draft; mergeable=true; 16/16 pass: [TRN-01 47304382286](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304382286), [RAG 47304382264](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304382264), [WLD 47304382237](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47304382237). | Strict shared-mode identity currently fails; on-wire descriptors, low-period stability, lifecycle/reconnect/suspend, DAW routing, physical Report 4/5 telemetry and owner review remain open. |

### Promotion conclusion and campaign boundary

PR #65 and #66 are the only mainline PRs based on the current main SHA and both have green exact-head software checks. Their physical USB/audio/S3 gates remain NOT-RUN, so green hosted evidence does not make either ready to merge. The 15 pre-existing PRs remain Draft; no formal review submission was present, and none meets its stated acceptance contract. The separate Draft documentation PR created from this refresh will add one to the total open-PR count but does not alter implementation readiness.

This was a documentation-only refresh. No board was connected, reset, streamed or flashed. No issue was closed, no implementation PR was merged, and the earlier portfolio snapshots remain intact.

### Campaign 013 publication update — 2026-12-04 17:43 UTC

After the pre-publication 15-PR audit cut, this refresh opened [PR #67](https://github.com/techrote/USBaudio-ESP32S3/pull/67), a docs-only Draft at head `46b969950e2c0f04341ae59360e035d429256a28` on main `bef949bc632bc190ca7ebac8ba5f17cfa1e069ab`. The live portfolio now has 16 open PRs; the 15 pre-existing implementation/evaluation PRs remain not merge-ready under their declared gates. PR #67 passed local docs/RAG validation and is being promoted for review after those checks. GitHub reports #67 mergeable/clean, but no exact-head Actions workflow or check-run is attached; it remains Draft. The 15-row inventory above is retained as the audit cut before #67 was created.

## Current refresh addendum — Campaign 014 after PR 67 merge

**Observed:** 2026-12-04 19:23 UTC. Main is `b6e3fc57480a03a1c25d4f7858994c7ef50b7372`. Before this documentation update was opened, GitHub showed 26 open issues and 15 open PRs, all Draft. This addendum supersedes the Campaign 013 publication note for present status; it does not rewrite that snapshot or the historical tables above. Detailed results and run links are in [Campaign 014](PR-COMPLETION-EXECUTION-LOG.md#campaign-014--pr-67-merge-and-pr-65-and-pr-42-refresh).

- **PR #67:** merged docs-only at main `b6e3fc57480a03a1c25d4f7858994c7ef50b7372` (source head `0cdd36ac01c325cecd6b2688bb9aca4da800ed22`, base `bef949bc632bc190ca7ebac8ba5f17cfa1e069ab`). It closed no issue and qualified no firmware.
- **PR #65 FX-11:** exact current head `e96132d4bc2439ba79fa20b98c6cf0a0ef80676e` targets current main; exact-head hosted checks pass 15/15, and its 237,264-byte application (`636bb276250e08d7039d2bd66714cb658bacb97872a5c69608ac937ce889d72f`) matches the hosted target receipt and sums. Keep Draft/HOLD: Windows physical enumeration, playback/capture/duplex continuity, descriptor capture, recovery, target timing/CPU, and owner acceptance remain NOT-RUN.
- **PR #42:** current exact run fails because its one-day input artifact `15574660659` expired and returned HTTP 404; the Windows job was skipped. The earlier passing run applies to an older archive-source head, so current-head reproducibility, owner audition and independent Speech review remain open.
- **PR #36:** software checks pass 15/15, but GitHub reports a conflict with its stacked TTS base. Issue #34's physical device, audio/control, recovery, endurance, resources/timing, authorization and owner audition gates remain open.
- **Promotion:** no implementation PR is ready to merge under its declared acceptance contract. All 15 open implementation/evaluation PRs were Draft at the query time; the docs-only PR #67 is already merged. No issue was closed, no implementation PR was merged, and no board was accessed or flashed in Campaign 014.

The older Campaign 013 table and publication note remain as an audit trail. Re-run the portfolio query before any later promotion; branch state, reviews, required checks, artifact retention and owner authorization may change independently.

### Campaign 014 follow-up — post-PR 68 sync and PR 42 owner freeze

**Observed:** 2026-12-04 19:43 UTC. Main is `433317d6961f3ee1182362ad3f6e18377c970f47`. Before this follow-up documentation was opened, GitHub showed 26 open issues and 15 open PRs; all 15 were Draft. This updates the post-PR #67 snapshot and supersedes the initial Campaign 014 #65/#42 details where specified below.

- **PR #65 FX-11:** current exact head `5090c69cbc5504987f4386b62a4697df81d8e086` targets main `433317d6961f3ee1182362ad3f6e18377c970f47`. Exact-head hosted checks pass 15/15 across [FX population 47409260838](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47409260838), [RAG/archive 47409260917](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47409260917), [Windows qualifier 47409262118](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47409262118), and [WLD host qualification 47409157400](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47409157400). The Windows offline self-check is 40/40. The exact-head image is 237,264 bytes, SHA-256 `86e70752f3b5c370bf0f2ddb98c818ce0030975597e3225b5c1bf91242b960ed`, and [artifact 15881102119](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47409260838/artifacts/15881102119) matches its build receipt and sums. The receipt records `source_files_modified=false` and `working_tree_dirty=true` because the workflow creates root `evidence/` before auditing; the tracked-file check passes. Physical Windows USB/audio/duplex, target timing and owner acceptance remain NOT-RUN; keep Draft/HOLD.
- **PR #42 conditioned evaluator:** its owner-side disposition is **frozen**, not an invitation to repair or rerun the package now. [Owner comment 7339740992](https://github.com/techrote/USBaudio-ESP32S3/pull/42#issuecomment-7339740992) freezes 003 at source head `09cd5084288240b6d7f3a1cf3109ccc4c14dec3c`, says to reuse the completed Windows run evidence, and prohibits repack/hosted campaigns until the qualified POLYGLOT handoff. Exact run [47401117228](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47401117228) failed because input artifact `15574660659` expired; the earlier passing [46826679052](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46826679052) output artifact `15578193003` has also expired. Small receipts remain, but neither full wrapper package is retrievable. Preserve and reuse existing run evidence; defer all package regeneration and hosted reruns until the owner freeze is lifted after the POLYGLOT handoff. Issue #34 separately governs device/port authorization for future live USB or flash work.
- **Promotion and campaign boundary:** no implementation PR is ready to merge. #65 remains gated by physical qualification and owner review; #42 remains frozen; #36 remains conflicting with its stacked base and retains issue #34 physical/owner gates. No issue was closed, no implementation PR was merged, and no board was accessed or flashed in this follow-up.

The previous Campaign 014 addendum preserves the `b6e3fc5` observation before PR #68; this follow-up is the later portfolio cut at `433317d`. Both are timestamped so the documentation does not conflate mainline commits or package states.



## Current refresh addendum — Campaign 015 after PR #69 and current-main syncs

**Observed:** 2026-12-04 20:22 UTC. Current main is `abe12422520d3386c6a2d1e9bfbd61412c8a1d21`, including the docs-only PR #69 merge. PR #68 previously merged docs-only at `433317d6961f3ee1182362ad3f6e18377c970f47`. Before opening this refresh documentation PR, GitHub reported **26 open issues and 15 open PRs, all Draft**. The 15-row snapshot below updates current head/base/merge-state pointers; historical tables above remain intact. At the time of this snapshot, no implementation PR meets its declared physical, owner and review gates for promotion.

### Open-PR head/base snapshot (observed 20:49 UTC)

| PR | Head | Target branch at base SHA | GitHub merge state |
|---:|---|---|---|
| [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `d96922b5` | `main` @ `f50f4a41` | CLEAN |
| [#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `f41c01f9` | `main` @ `c3cc225d` | CLEAN |
| [#30](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `9cd0da54` | `main` @ `c3cc225d` | CLEAN |
| [#35](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | `e5ec776d` | `tts/tts-foundry-001` @ `fa5b4801` | DIRTY |
| [#36](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | `9cf3a27f` | `tts/tts-foundry-001` @ `fa5b4801` | DIRTY |
| [#40](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `140b9323` | `main` @ `21ec0774` | CLEAN |
| [#42](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | `2a6959dd` | `delivery/joint-recovered-002-windows` @ `3f5ab9f6` | UNSTABLE |
| [#43](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | `9867776a` | `delivery/joint-conditioned-003` @ `09cd5084` | CLEAN |
| [#44](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | `ddbe645b` | `main` @ `768c0af7` | DIRTY |
| [#46](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | `2ac966ee` | `main` @ `768c0af7` | CLEAN |
| [#47](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `001b2fe6` | `main` @ `abe12422` | CLEAN |
| [#49](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `e3c11d81` | `main` @ `abe12422` | CLEAN |
| [#56](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `a4172f9d` | `main` @ `c3cc225d` | CLEAN |
| [#65](https://github.com/techrote/USBaudio-ESP32S3/pull/65) | `12771401` | `main` @ `abe12422` | CLEAN |
| [#66](https://github.com/techrote/USBaudio-ESP32S3/pull/66) | `73e4cfa3` | `main` @ `abe12422` | CLEAN |

This table is a GitHub branch-state snapshot, not a review or acceptance verdict. `CLEAN` only reports GitHub's merge-state calculation at observation time; it does not mean reviewed, physically qualified, owner-accepted or ready to merge. All 15 PRs were Draft at the snapshot.

### Exact-head refreshes and remaining gates

- **#47 CMP-01:** ordinary merge head `001b2fe61fc38106a3e49a08907b884517eee787` has parents prior head `b91372650fd82ca0dc42013eea415141fc005477` and current main. Exact-head workflows passed 5/5: [CMP-01 47415472447](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47415472447), [RAG/archive 47415472677](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47415472677), and [WLD 47415472298](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47415472298). The app is 223,376 bytes, SHA-256 `52fdfd1866108beb9ba7f124ba1c7b7d7a4373320c470c70d9c166893bb9c831`; [target artifact 15885091324](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47415472447/artifacts/15885091324) binds the image and build receipt to the exact head. [Host evidence artifact 15884176178](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47415472447/artifacts/15884176178) reports 17/17 Python tests and native C protocol conformance PASS. Byte differences versus the preceding `b913726` hosted app are in the embedded revision/time, derived ELF hash and final image digest; source digest, lockfile, sdkconfig, USB descriptors and map output match. Physical CDC enumeration/traffic, reference output, reconnect recovery and target-versus-host performance remain NOT-RUN.
- **#49 CLU-05:** ordinary merge head `e3c11d81d064dcf7f0c19bbd9e13c3ca47c34810` has parents prior head `81d821481a576e209dcde0f84568093e87cfcfbd` and current main. Only the completion-doc files changed in the sync. Exact-head workflows passed 6/6: [CLU-05 47417223028](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47417223028) (native protocol and two builds), [RAG/archive 47417222914](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47417222914), and [WLD 47417222937](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47417222937). Host app 221,568 bytes SHA-256 `32dc7184a08b70c7e1bc73e5d85184eaab365f5fe23d5c870ccfe4958ac03f36` ([artifact 15884033540](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47417223028/artifacts/15884033540)); worker app 218,528 bytes SHA-256 `bee3d3778f3d1e4bf302699d5930a61d327838cff7fe5dd52ac0f65a68f9663a` ([artifact 15884949476](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47417223028/artifacts/15884949476)). Both downloaded app binaries match their current-head receipts and sums. Physical USB connection and power admission, enumeration, RPC, disconnect recovery, endurance, device performance, and independent CDC-ACM comparison remain NOT-RUN.
- **#65 FX-11:** current head `127714016f82ad1d19eb7ea072cba811483a0ba3` targets current main, passes 15/15 exact-head jobs across [FX 47413167858](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47413167858), [RAG/archive 47413167036](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47413167036), [WLD 47413167075](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47413167075) and [Windows self-check 47413167614](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47413167614). Rehashed app: 237,264 bytes, SHA-256 `9d5b4979b14b7f5b23c028c84bafab90cf6d6493cd1ccd4e33febb89ec2e8498`; [artifact 15882419739](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47413167858/artifacts/15882419739) and target audit match. Physical USB/audio/duplex, on-wire descriptor capture and target CPU timing remain NOT-RUN.
- **#66 DSP-01/02:** current head `73e4cfa3c11b7c54bad0b36c9ce07c1bb258a90a` targets current main and passes 5/5 exact-head jobs across [host oracle/S3 build 47413172705](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47413172705), [RAG/archive 47413173024](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47413173024), and [WLD 47413172249](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47413172249). Rehashed S3 app: 190,016 bytes, SHA-256 `fb023b8e6c7961869ff44b74b67285fdb1b33de1d0d7dccdd55fd83489ea40a4`; [artifact 15881179423](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47413172705/artifacts/15881179423) matches the build receipt. Target execution and USB-loaded DSP remain NOT-RUN.
- **#42:** preserve the owner freeze in [comment 7339740992](https://github.com/techrote/USBaudio-ESP32S3/pull/42#issuecomment-7339740992) until the qualified POLYGLOT handoff. No repack, artifact regeneration or hosted rerun was attempted.

### Promotion disposition

No implementation PR is ready to merge at this snapshot. The four refreshed candidates #47, #49, #65 and #66 have exact-head hosted software passes but still lack their stated physical gates. Other PRs retain stale bases, merge conflicts, owner-held delivery, or physical/owner acceptance work as shown by their exact branch pointers and PR records. The docs-only PR #68 and #69 merges introduced no issue closure or firmware qualification. No issue was closed and no board was reset, flashed or streamed in Campaign 015. This 15-PR table is the pre-publication snapshot; the separate docs-only refresh PR opened afterward is outside the implementation inventory.

The prior Campaign 014 snapshots remain immutable historical evidence. This addendum is the newer portfolio cut.

## Campaign 016 — post-PR #70 publication and candidate syncs

**Observed:** 2026-12-04 20:49 UTC, on main `c9bd7ec60801b4e53736dbdb6fd1209324aea7a0`, after docs-only PR #70 merged. GitHub reported **26 open issues and 15 open PRs; all 15 PRs were Draft**. The head/base table below is a live snapshot. Previous Campaign 015 values remain historical and are not silently overwritten.

### Live open-PR head/base snapshot

| PR | Head | Target branch @ base | Merge state |
|---:|---|---|---|
| [#23](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `de329ba7` | `main` @ `c9bd7ec6` | CLEAN |
| [#28](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `f41c01f9` | `main` @ `c3cc225d` | CLEAN |
| [#30](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `9cd0da54` | `main` @ `c3cc225d` | CLEAN |
| [#35](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | `e5ec776d` | `tts/tts-foundry-001` @ `fa5b4801` | DIRTY |
| [#36](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | `9cf3a27f` | `tts/tts-foundry-001` @ `fa5b4801` | DIRTY |
| [#40](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `140b9323` | `main` @ `21ec0774` | CLEAN |
| [#42](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | `2a6959dd` | `delivery/joint-recovered-002-windows` @ `3f5ab9f6` | UNSTABLE |
| [#43](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | `9867776a` | `delivery/joint-conditioned-003` @ `09cd5084` | CLEAN |
| [#44](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | `ddbe645b` | `main` @ `768c0af7` | DIRTY |
| [#46](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | `2ac966ee` | `main` @ `768c0af7` | CLEAN |
| [#47](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `12a46437` | `main` @ `c9bd7ec6` | CLEAN |
| [#49](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `3f4620fe` | `main` @ `c9bd7ec6` | CLEAN |
| [#56](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `86fc721e` | `main` @ `c9bd7ec6` | UNSTABLE |
| [#65](https://github.com/techrote/USBaudio-ESP32S3/pull/65) | `12771401` | `main` @ `abe12422` | CLEAN |
| [#66](https://github.com/techrote/USBaudio-ESP32S3/pull/66) | `73e4cfa3` | `main` @ `abe12422` | CLEAN |

These branch states are not acceptance verdicts. `CLEAN` does not mean reviewed or physically qualified. The four PRs synced in Campaign 016 changed only mergedown documentation; their code diffs remain as described in each PR. The three older-main candidates #46, #65 and #66 have software evidence at their recorded heads, but the current main has since advanced; refresh their bases before considering promotion. #42 remains subject to the owner freeze in comment 7339740992. The table is the 20:49 inventory; the later 20:57 result for #56 is recorded below.

### Exact-head qualification and blockers

- **#23 TRN-01:** ordinary merge head `de329ba75690a458665346fe577f6964ec9a8bb9` has parents `d96922b5d094ab527d80287c895b27d9fb47ebb6` and main `c9bd7ec60801b4e53736dbdb6fd1209324aea7a0`. The only changes relative to the prior head are the three mergedown documents. Exact-head hosted software checks pass **16/16**: [TRN-01 47419087753](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47419087753) (13/13), [RAG 47419087942](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47419087942) (2/2), and [WLD 47419087744](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47419087744) (1/1). All 30 bootloader/partition/app `.bin` artifacts for the ten profiles were downloaded and matched byte length/SHA-256 in their receipts; each receipt binds to `de329ba` and says `physicalQualification: NOT_RUN`. Full app hashes and profile artifact links are in the [PR record](https://github.com/techrote/USBaudio-ESP32S3/pull/23). Shared-mode exactness remains FAIL; low-period endurance/lifecycle recovery, on-wire descriptors, DAW route, Report 4/5 physical behavior, and integrated instrument qualification remain open; R3 source continuity remains INCONCLUSIVE.
- **#47 CMP-01:** current head `12a464370b7341068b12a0c87fbe769dcdb53e53` merges prior head `001b2fe61fc38106a3e49a08907b884517eee787` and main `c9bd7ec…`. Exact-head [CMP-01 run 47420729398](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420729398) passed 2/2; [WLD 47420729396](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420729396) passed 1/1; [RAG/archive 47420729362](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420729362) passed 2/2. Total: **5/5**. App artifact [15884759946](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420729398/artifacts/15884759946) is 223,376 bytes, SHA-256 `b31e1d2dd38a95a35a5d1793513ef59bb860e0ee6bd6b5c527c5fed18bfb3778`, and receipt-bound to the exact head. This is a new hosted image identity from the prior revision; do not conflate it with the older app hash. Physical CDC enumeration/traffic, output, recovery and target-vs-host timing remain NOT-RUN.
- **#49 CLU-05:** current head `3f4620fed5816b73c82348ab6de5d547fc02162e` merges prior head `e3c11d81d064dcf7f0c19bbd9e13c3ca47c34810` and main `c9bd7ec…`. Exact-head checks passed **6/6**: [WLD 47420752815](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420752815), [RAG/archive 47420753102](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420753102), and [CLU-05 47420752909](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420752909). Rehashed host app: 221,568 bytes, SHA-256 `88efb2fd7f14f4e421054c58131e1134f5cec64fae0136ecbace73535133258d` ([artifact 15888556116](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420752909/artifacts/15888556116)); worker app: 218,528 bytes, SHA-256 `6cd77d08686e22470cb96c209935f0d64b6e784eb60b2d979a2efd1108abb048` ([artifact 15889580521](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420752909/artifacts/15889580521)). Receipts bind to the exact head and state `physical_usb: NOT-RUN`. Physical connector/power admission, enumeration/RPC, disconnect recovery, endurance and performance remain NOT-RUN. Three existing untracked local artifact folders were preserved.
- **#56 synth panic barrier:** current head `86fc721e1d1adc19bcd0b4ab2483379a00dd14a8` merges prior head `a4172f9dce47f3ecb9899326d1e7e08ca6d2475b` and main `c9bd7ec…`; the merge changed only three completion documents. Exact-head [synth run 47420262490](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47420262490) completed successfully **17/17 jobs** at 20:57 UTC: four native/compiler/sanitizer jobs, one offline audition job, and twelve pinned instrument UAC/MIDI target builds across six profiles. No job failed. Physical USB/MIDI stop/reopen, target timing, lifecycle repetitions, true concurrent scheduling/TSan evidence, owner acceptance and formal review remain open or NOT-RUN.
- **PR #70:** docs-only and merged at main `c9bd7ec`; no issue was closed, and no firmware/device gate was represented as passed.

### Campaign disposition

No implementation PR is ready to merge. #23, #47, #49 and #56 have clean exact-head software suites, with 16/16, 5/5, 6/6 and 17/17 hosted jobs passing respectively. All four retain specimen-specific physical, owner-acceptance or formal-review gates. No issue was closed. No board was accessed, reset, streamed or flashed. Refresh #46/#65/#66 bases when their candidate scope is ready; then schedule controlled physical qualification for #23, #47, #49 and #56 against their exact images. Preserve the #42 owner freeze.

This Campaign 016 snapshot is time-specific. Its PR inventory is the 20:49 UTC cut; the later 20:57 UTC workflow completion for #56 is recorded above. Re-query live PRs, checks, reviews and issue states before another promotion decision.

## Campaign 017 — HAC-001 checkpoint merged; UTL-01 candidate opened

**Observed:** 2026-12-05 00:53 UTC. **Main:** `6009f0a760acd726994510044abbfee9615907ad`. This refresh supersedes Campaign 016 for current repository state. The point-in-time status-check counts below were obtained from GitHub at this observation time; subsequent runs may change them.

### Mainline and bounded merge

- **PR #72 HAC-001** merged to `main` at `6009f0a760acd726994510044abbfee9615907ad`. Its exact final head was `baea3e968ece8dc94b65f778082902c354206701`; the exact-head workflow run [47453222086](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47453222086) passed 3/3. The merge is limited to an offline software research checkpoint. It claims no physical USB execution, ESP32-S3 performance, production readiness, or usable remote offload. Donor PRs #47/#49/#66 remain independently unqualified and were not merged by #72.
- **Issue portfolio:** 26 issues remain open. Issue [#7](https://github.com/techrote/USBaudio-ESP32S3/issues/7) remains open as a long-lived USB utility lane. PR [#75](https://github.com/techrote/USBaudio-ESP32S3/pull/75) is its first UTL-01 indexed-signal specimen; do not close #7 from this finite first specimen.
- **Open PR portfolio:** 18 PRs were open and all 18 were Draft. The latest audit returned no submitted review decision for these PRs. The exact head/base/check snapshot is listed below. Merge-state labels are GitHub's instantaneous conflict state, not acceptance.

| PR | Exact head SHA | Exact base | GitHub merge state | Status checks at 00:53 UTC |
|---:|---|---|---|---|
| [#75 UTL-01](https://github.com/techrote/USBaudio-ESP32S3/pull/75) | `5b68f6651be825a8045e749ca36ca651b69baceb` | `main` @ `6009f0a760acd726994510044abbfee9615907ad` | CLEAN | 9/9 pass |
| [#74 FX-12 noise gate](https://github.com/techrote/USBaudio-ESP32S3/pull/74) | `f0a5157225e9c3c35cb000af8b03143a821ce040` | `main` @ `596ad69bb15f0238dc2642229acbdc3f1fc816cf` | CLEAN | 21/21 pass |
| [#73 USB instrument renaissance](https://github.com/techrote/USBaudio-ESP32S3/pull/73) | `f10bdead87a2678cf3753cd5de7b4d475d3bd6fa` | `main` @ `596ad69bb15f0238dc2642229acbdc3f1fc816cf` | CLEAN | 23/23 pass |
| [#66 matched FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/66) | `73e4cfa3c11b7c54bad0b36c9ce07c1bb258a90a` | `main` @ `abe12422520d3386c6a2d1e9bfbd61412c8a1d21` | CLEAN | 5/5 pass |
| [#65 FX-11 compressor](https://github.com/techrote/USBaudio-ESP32S3/pull/65) | `127714016f82ad1d19eb7ea072cba811483a0ba3` | `main` @ `abe12422520d3386c6a2d1e9bfbd61412c8a1d21` | CLEAN | 15/15 pass |
| [#56 synth lifecycle](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `86fc721e1d1adc19bcd0b4ab2483379a00dd14a8` | `main` @ `c9bd7ec60801b4e53736dbdb6fd1209324aea7a0` | CLEAN | 17/17 pass |
| [#49 direct USB RPC](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `3f4620fed5816b73c82348ab6de5d547fc02162e` | `main` @ `c9bd7ec60801b4e53736dbdb6fd1209324aea7a0` | CLEAN | 6/6 pass |
| [#47 bounded CDC FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `12a464370b7341068b12a0c87fbe769dcdb53e53` | `main` @ `c9bd7ec60801b4e53736dbdb6fd1209324aea7a0` | CLEAN | 5/5 pass |
| [#46 TTS target optimization](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | `2ac966eeea7d19b5004e43e7ae35765a14459c6a` | `main` @ `768c0af7e81d6bbd490b41e8b4c214626e1087ec` | CLEAN | 16/16 pass |
| [#44 packed PCM24 profiles](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | `ddbe645b5b358f1de144f44bcc3efcf56756f742` | `main` @ `768c0af7e81d6bbd490b41e8b4c214626e1087ec` | DIRTY | 4/4 pass |
| [#43 speech commissioning assets](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | `9867776a619e0cfb6d8f3e5236b4b42bc40b5f15` | `delivery/joint-conditioned-003` @ `09cd5084288240b6d7f3a1cf3109ccc4c14dec3c` | CLEAN | No checks |
| [#42 joint conditioned evaluator](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | `2a6959dd90ea772fccf9b1cd34c354d1bdabd4d5` | `delivery/joint-recovered-002-windows` @ `3f5ab9f6316c9c8376398720fd710d018e3597ca` | UNSTABLE | 0/2 pass; 1 failure |
| [#40 conditioned identity TTS](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `140b9323b881315cde23c1f59add45ee4a0c5e14` | `main` @ `21ec077427e4faac0a88d757763e86d1d671fb52` | CLEAN | 1/1 pass |
| [#36 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | `9cf3a27f339a610c6cf8199ad30b7e34394253a8` | `tts/tts-foundry-001` @ `fa5b4801d87c66283bc707193cb4f1a1eb24753f` | DIRTY | 15/15 pass |
| [#35 NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | `e5ec776d9f228ddb354f2be55443012bb80c658a` | `tts/tts-foundry-001` @ `fa5b4801d87c66283bc707193cb4f1a1eb24753f` | DIRTY | 12/12 pass |
| [#30 TTS foundry](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `9cd0da547a74dfa92235605954a102ef903cb6e7` | `main` @ `c3cc225d5517b4f4b63c520efaf030b985abd843` | CLEAN | 13/13 pass |
| [#28 USB DSP physical](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `f41c01f99d222a64e9f796e941a689893aad07e1` | `main` @ `c3cc225d5517b4f4b63c520efaf030b985abd843` | CLEAN | 24/24 pass |
| [#23 TRN-01 USB transport](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `de329ba75690a458665346fe577f6964ec9a8bb9` | `main` @ `c9bd7ec60801b4e53736dbdb6fd1209324aea7a0` | CLEAN | 29/29 pass |

The check counts above are the returned aggregate status rollups, not statements that a PR's physical acceptance is complete. Most open PRs still target an older main or stack branch. PRs #35/#36/#44 have DIRTY merge states; #42 has a failing check and remains frozen; #43 has no checks and still depends on a resolved donor. #73 is build-qualified without USB descriptors and explicitly not a flash candidate. #74 has no physical gate evidence. These observations and the prior campaign's specimen-specific blockers remain in force.

### UTL-01 qualification slice — PR #75

- Exact current PR head `5b68f6651be825a8045e749ca36ca651b69baceb`, based on current main `6009f0a760acd726994510044abbfee9615907ad`; the application source revision for the locally retained binary is `fc4b39439a6a5413d11671a8521dcc16ab0a1d31` (later PR commits only record evidence and documentation).
- Local ESP-IDF 5.5.6 target build **PASS**, compiled ELF UAC2 descriptor audit **PASS**, local Python/offline tests **33 PASS**, descriptor mutation tests **8 PASS**, native C++17 lifecycle/codec regression **PASS** with Clang 23.1.4, and documentation links **53 PASS**. Exact package and limitations: [UTL-01 evidence index](https://github.com/techrote/USBaudio-ESP32S3/blob/codex/utl01-sequence-oracle-001/evidence/UTL-01/README.md).
- Exact local application artifact: 207,264 bytes; SHA-256 `68e98812fb1ef2ff759676b1aecbdb6904a8124749f3d2cdf37ef681702fb834`. Target receipt binds ESP-IDF commit `880a203ae603d08a94d06aa01e0d6761958e5e9e`, `usb_device_uac` 1.3.2, TinyUSB `0.19.0~3`, bootloader, partition table, sdkconfig, dependency lock and compiled descriptor audit.
- The prior exact-head run at `f2c13713` passed 9/9: target/descriptor run [47455980273](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47455980273), archive/computational [47455980111](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47455980111), and host qualification [47455980148](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47455980148). After normalizing line endings in the retained size report, exact head `5b68f665` also passed 9/9: target/descriptor run [47456738335](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47456738335), archive/computational [47456738508](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47456738508), and host qualification [47456738392](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47456738392). GitHub reports the PR cleanly mergeable, but it remains Draft/HOLD.
- The exact hosted 5b68 image is 207,264 bytes, SHA-256 `1e9fd1c399c585cd9a1318f794741a5ffab4005f1de8fec9545a7402eb88d8fb`; bundle [15904514667](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47456738335/artifacts/15904514667). Its receipt binds source head 5b68 and the pinned IDF commit; all recorded artifact byte lengths, hashes and bundle SHA256SUMS were verified after download.
- The hosted 5b68 image is distinct from the local image built at firmware source revision `fc4b394` (SHA-256 `68e98812fb1ef2ff759676b1aecbdb6904a8124749f3d2cdf37ef681702fb834`) and the prior hosted f2c image (SHA-256 `be2e4fba12c1b55356f83d9beb994ffb375b9d6e72c36baeb07e3be6916e0164`). All are 207,264 bytes with the same six-segment layout; normalized active `sdkconfig` entries and Xtensa GCC version `esp-14.2.0_20260121` match for the inspected local/hosted pair. The observed byte differences include embedded project revision/build-time metadata and image validation digest. These are distinct revision-specific artifacts; use only the exact hosted 5b68 image for qualification. This is not a general byte-reproducible-build claim.
- **Physical qualification: NOT-RUN.** No board was identified, flashed or streamed for this specimen. Windows endpoint enumeration, format admission, playback, capture, duplex, exact continuity, lifecycle/reconnect, suspend/resume, sustained operation, drift and latency remain outstanding. No fresh playback-sink acknowledgment exists, so capture-only success cannot qualify duplex. Keep Draft/HOLD and leave issue #7 open.
- Independent Luna 6 Max source/evidence review found no blocking defect in generation parity, stale-lease rejection, the scoped ordering assertion, or the current receipt hashes. Formal GitHub review and owner acceptance are still absent.

### Campaign 017 disposition

PR #72 is the only implementation/research PR merged in this refresh, and its scope is explicitly offline-only. No open PR is ready for merge. Next, finish and publish PR #75's exact hosted target artifact receipt, then run its declared physical acceptance on an identified board when the current WiDAC experiments no longer own the boards. Do not disturb frozen #42 or merge #73 as target firmware: its selected S3 graph has no USB initialization or UAC descriptors. No issue was closed or board accessed, reset, streamed or flashed during the Campaign 017 repository work.

## Campaign 018 — UTL-01 HID callback receipt and exact target qualification

**Observed:** 2026-12-05 01:56 UTC. **Main:** `c1460f645814a6bdd661bf61ae7bbdcd62abe27a`. GitHub reports 26 open issues and 18 open PRs; all open PRs are Draft. No implementation PR meets its full promotion contract.

| PR | Current source / target | API state | Exact-head hosted checks | Remaining acceptance |
|---:|---|---|---|---|
| [#75 UTL-01](https://github.com/techrote/USBaudio-ESP32S3/pull/75) | head `f156aa6efc3c2d87ea259809c17e11f687977ffa` / main `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | open, Draft, clean; no formal review | UTL-01 run [47463908688](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47463908688), WLD [47463908737](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47463908737), RAG [47463908687](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47463908687): **9/9 pass** | Physical Windows enumeration, HID/audio serial association, playback/capture, callback-level duplex receipt, continuity, lifecycle, reconnect, suspend/resume, endurance, drift, latency and owner acceptance NOT-RUN |

### UTL-01 implementation and artifact

The current HID-enabled app from artifact [15908158930](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47463908688/artifacts/15908158930) is 226,560 bytes, SHA-256 `216f6bd4334f3de5024818750b012d9d4561f9823398c2569a614f4095890a1c`; the six entries in its `SHA256SUMS` were rehashed. The compiled UAC2/HID configuration is 261 bytes with four interfaces, Report ID 2 (63-byte payload), HID interrupt IN endpoint `0x83` (64 bytes at 10 ms), and preserved stereo audio endpoints. Target firmware provenance and the compiled-descriptor receipt are retained in the [UTL-01 evidence index](https://github.com/techrote/USBaudio-ESP32S3/blob/76c8bbc9d5210032a807a1a58c2953fc5dcfe5d3/evidence/UTL-01/README.md).

Local validation at firmware code revision `e368b29edee1a8f3a72d8c76660ce4a395597af4` passed 54 Python/offline/descriptor tests and the native C++17 regression. A first target attempt failed at link because the pinned TinyUSB HID implementation requires `tud_hid_set_report_cb`; its failure receipt and corrected no-op handler are preserved in the evidence index. The corrected target image passes hosted build and descriptor checks. Callback status reports application-level acceptance only, not successful USB wire transactions.

### Campaign 018 disposition

PR #75 remains Draft/HOLD. The target build, descriptor audit and offline/host CI prove a reproducible build and application-level qualification tool; they do not complete the declared physical gates. No board was accessed or flashed, issue #7 remains open, and no implementation PR is ready to merge. Resume physical UAC/HID qualification after WiDAC releases an identified board; then obtain formal review and re-evaluate promotion. PR #72 and docs-only #76 remain the completed merges in the current mainline snapshot.

## Campaign 019 — exact-head UTL-01 artifact and PR refresh

**Observed:** 2026-12-05 02:05 UTC. **Main:** `c1460f645814a6bdd661bf61ae7bbdcd62abe27a`. PR #75 source revision `66a296741a3b7ef713954792cf0f40beb9f54e2a`; PR remains open, Draft, mergeable, and has no submitted formal review or inline review threads. Issue #7 remains open.

| PR | Current source / target | API state | Exact-head hosted checks | Remaining acceptance |
|---:|---|---|---|---|
| [#75 UTL-01](https://github.com/techrote/USBaudio-ESP32S3/pull/75) | firmware source `66a296741a3b7ef713954792cf0f40beb9f54e2a` / main `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | open, Draft, mergeable; no formal review | UTL [47465008876](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465008876), WLD [47465008976](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465008976), RAG [47465008885](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465008885): **9/9 pass** | Physical Windows UAC/HID enumeration and serial association, playback/capture, callback-level duplex receipt, sequence continuity, lifecycle/reconnect, suspend/resume, endurance, drift, latency, formal review and owner acceptance NOT-RUN |

The exact hosted app in target bundle [15907384774](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465008876/artifacts/15907384774) is 226,560 bytes, SHA-256 `ea98d46ae16a98212bd72918dda36382b421b2e1605cf46c35241e8a244ff847`. The 1,991,243-byte ZIP digest `92b10d435172e17bf27f49444b0038f2b44d7b1c39b587551de9398149c6b7b8` matches the GitHub artifact metadata; all six entries in the inner SHA256SUMS were independently rehashed. A durable selected build package is committed under `evidence/UTL-01/target/hid-66a296741a3b7ef713954792cf0f40beb9f54e2a/`. The compiled 261-byte UAC2/HID descriptor retains stereo audio endpoints and adds interface 3, endpoint `0x83`, and Report ID 2. This is not physical or on-wire evidence.

### Campaign 019 disposition

PR #75 now has a source-pinned, reproducible HID-enabled target package and green exact-head hosted checks. This closes its current software build/evaluator evidence slice, not the physical acceptance gate. Keep #75 Draft/HOLD and issue #7 open; schedule the identified-board Windows qualification when the WiDAC allocation is released, then obtain formal review and reconsider promotion. No board was accessed, reset, streamed or flashed during Campaign 019.
## Campaign 020 — exact-head UTL-01 artifact and promotion gates

This is a point-in-time snapshot for source `6720b201`; its old friendly-name association status is superseded by the Campaign 021 source update.

Observed 2026-12-05 02:23 UTC. Main is `c1460f645814a6bdd661bf61ae7bbdcd62abe27a`; PR #75 is open, Draft/HOLD, head `6720b2015f98ce45200ea955716c2e1fcacc1351`, with no formal review submissions or inline threads. The current target artifact is [15909111462](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47465892865/artifacts/15909111462), 1,991,290 bytes with SHA-256 `488839c2ab1982c8be34a5b7ce02ff9d77ffd493027cd9c6517f1fd16325f728`; its six inner manifest entries were rehashed. The 226,560-byte app SHA-256 is `a6f60e20eaa648554168c715b74adab7f4894da6de4702d42144b27bcb1c836a`. Exact-head hosted checks passed 9/9 across UTL, WLD and RAG. Local Windows Python suite passed 54/54 and focused callback-oracle tests passed 40/40; local native C++ was not rerun because `clang++` is unavailable, while hosted native/compiler/sanitizer jobs passed.

The previous host-oracle review findings are already fixed in this exact tree. The remaining identity risk is that HID is bound to audio by checking for the selected USB serial in both WASAPI endpoint friendly names. That behavior has not been observed on physical Windows endpoints and no PnP ContainerId fallback exists; missing serial text conservatively yields INCONCLUSIVE. Physical UAC/HID enumeration, binding, streaming, continuity, lifecycle, sustained operation, drift/latency and formal review remain NOT-RUN. No board was accessed; issue #7 remains open. No open implementation PR currently meets its declared promotion gates; #72 and docs-only #76 are already merged. Do not promote #75 or infer physical qualification from this exact-head software evidence.

## Campaign 021 — PnP identity implementation and portfolio merge-down refresh

**Observed:** 2026-12-05 02:52 UTC. Main is `c1460f645814a6bdd661bf61ae7bbdcd62abe27a`. PR #75's current implementation source is `76c8bbc9d5210032a807a1a58c2953fc5dcfe5d3`; it is open, Draft, and structurally mergeable. Issue #7 stays open.

The host binds the selected WASAPI capture endpoint, playback endpoint and exact HID interface by comparing their Windows PnP `ContainerId` GUIDs. The implementation uses PortAudio's `PaWasapi_GetIMMDevice` for the selected audio indices and SetupAPI for the exact HID path. It fails closed when any identity is missing, ambiguous, malformed, unsupported or unequal; receipts contain fingerprints only. A Luna6 Max review caught the first x64 PROPVARIANT layout error before publication; the corrected ABI is 24 bytes on x64 and 16 bytes on x86, tested against the installed Windows SDK. No raw device IDs or paths are published.

Exact implementation-source CI passed 9/9: UTL [run 47469407476](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47469407476) (6/6 target, descriptor, Windows, docs, GCC, Clang/sanitizer checks), WLD [47469407537](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47469407537) (1/1) and RAG [47469407434](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47469407434) (2/2). The local Windows offline suite passes 68/68. The exact target artifact [15911655164](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47469407476/artifacts/15911655164) is 1,991,252 bytes with GitHub SHA-256 `e0d69698a9b53e5505c72b9d55622bce257b673402193967f9f25aeb67ec7576`; all six manifest entries were independently rehashed. Its 226,560-byte app hash is `d9bbb76ff66515662938c929ff707c659fb343dbe4ccbc15adf908249d0d04b9`.

This closes the current Windows host-identity software slice, not the physical gate. The CI smoke only verifies the pinned PortAudio export and declared structure layout; offline joins use mocks. No COM/SetupAPI identity lookup was run against live endpoints, and no audio/HID stream was opened. UAC enumeration, physical binding, playback/capture, continuity, lifecycle/reconnect, suspend/resume, endurance, drift, latency, independent formal review and owner acceptance remain NOT-RUN. Preserve Draft/HOLD and keep issue #7 open.

### Portfolio mergedown audit — 2026-12-05 03:01 UTC

This live snapshot was refreshed from GitHub PR metadata, review submissions and workflow runs, plus `git ls-remote` of the exact target branch tips. The repository has **26 open issues and 18 open PRs**. All 18 PRs are Draft and all 18 have **zero formal review submissions**. Exact heads, target refs and SHAs, CI counts, structural merge state and remaining gates are recorded below. “Behind” counts are the target-side commit difference, not a readiness score.

| PR | Exact head SHA | Current target ref @ SHA | Exact-head jobs | State / structure | Remaining acceptance state |
|---:|---|---|---:|---|---|
| [#75 UTL-01](https://github.com/techrote/USBaudio-ESP32S3/pull/75) | `76c8bbc9d5210032a807a1a58c2953fc5dcfe5d3` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [9/9](https://github.com/techrote/USBaudio-ESP32S3/pull/75/checks) | Draft; clean | Live PnP ContainerId join, Windows UAC enumeration/format admission, playback/capture/duplex continuity, lifecycle/recovery, latency and owner acceptance: **NOT-RUN**. |
| [#74 FX-12](https://github.com/techrote/USBaudio-ESP32S3/pull/74) | `f0a5157225e9c3c35cb000af8b03143a821ce040` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [21/21](https://github.com/techrote/USBaudio-ESP32S3/pull/74/checks) | Draft; clean; 6 commits behind main | Physical UAC streaming, identity, lifecycle/recovery, target latency and useful gate processing: **NOT-RUN**. |
| [#73 Renaissance](https://github.com/techrote/USBaudio-ESP32S3/pull/73) | `f10bdead87a2678cf3753cd5de7b4d475d3bd6fa` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [23/23](https://github.com/techrote/USBaudio-ESP32S3/pull/73/checks) | Draft; clean; 6 behind | Selected S3 build has no USB initialization/descriptors and is **not a flash candidate**. Physical/interactive USB admission: **NOT-RUN**. |
| [#66 DSP FIR](https://github.com/techrote/USBaudio-ESP32S3/pull/66) | `73e4cfa3c11b7c54bad0b36c9ce07c1bb258a90a` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [5/5](https://github.com/techrote/USBaudio-ESP32S3/pull/66/checks) | Draft; clean; 11 behind | Target execution, USB-loaded DSP timing and physical lifecycle: **NOT-RUN**. |
| [#65 FX-11](https://github.com/techrote/USBaudio-ESP32S3/pull/65) | `127714016f82ad1d19eb7ea072cba811483a0ba3` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [15/15](https://github.com/techrote/USBaudio-ESP32S3/pull/65/checks) | Draft; clean; 11 behind | Physical Windows endpoint/duplex, recovery, target timing and owner acceptance: **NOT-RUN**. |
| [#56 synth panic barrier](https://github.com/techrote/USBaudio-ESP32S3/pull/56) | `86fc721e1d1adc19bcd0b4ab2483379a00dd14a8` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [17/17](https://github.com/techrote/USBaudio-ESP32S3/pull/56/checks) | Draft; clean; 9 behind | USB/MIDI stop/reopen and target timing: **NOT-RUN**; actual concurrent scheduling/ThreadSanitizer evidence absent; formal review pending. |
| [#49 CLU-05 RPC](https://github.com/techrote/USBaudio-ESP32S3/pull/49) | `3f4620fed5816b73c82348ab6de5d547fc02162e` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [6/6](https://github.com/techrote/USBaudio-ESP32S3/pull/49/checks) | Draft; clean; 9 behind | Connector/power admission, physical RPC, disconnect recovery, endurance and target usefulness: **NOT-RUN**. |
| [#47 CMP-01](https://github.com/techrote/USBaudio-ESP32S3/pull/47) | `12a464370b7341068b12a0c87fbe769dcdb53e53` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [5/5](https://github.com/techrote/USBaudio-ESP32S3/pull/47/checks) | Draft; clean; 9 behind | Physical CDC traffic, exact output, reconnect/recovery and target-vs-host timing: **NOT-RUN**. |
| [#46 TTS optimization](https://github.com/techrote/USBaudio-ESP32S3/pull/46) | `2ac966eeea7d19b5004e43e7ae35765a14459c6a` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [16/16](https://github.com/techrote/USBaudio-ESP32S3/pull/46/checks) | Draft; clean; 63 behind | Issue #33 board timing, memory, latency and continuity: **NOT-RUN**; authorization pending. |
| [#44 TOP-01 PCM24](https://github.com/techrote/USBaudio-ESP32S3/pull/44) | `ddbe645b5b358f1de144f44bcc3efcf56756f742` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [4/4](https://github.com/techrote/USBaudio-ESP32S3/pull/44/checks) | Draft; **DIRTY**; 63 behind | Resolve conflict and identity issue; physical PCM24 format/channel admission and continuity: **NOT-RUN**. |
| [#43 speech staging](https://github.com/techrote/USBaudio-ESP32S3/pull/43) | `9867776a619e0cfb6d8f3e5236b4b42bc40b5f15` | `delivery/joint-conditioned-003` @ `2a6959dd90ea772fccf9b1cd34c354d1bdabd4d5` | No checks | Draft; clean; head 2 commits behind base (same SHA as #42 head) | Regenerate/review against corrected #36 donor; exact-head package and Windows checks: **NOT-RUN**. |
| [#42 joint evaluator](https://github.com/techrote/USBaudio-ESP32S3/pull/42) | `2a6959dd90ea772fccf9b1cd34c354d1bdabd4d5` | `delivery/joint-recovered-002-windows` @ `3f5ab9f6316c9c8376398720fd710d018e3597ca` | 0/2 pass; 1 failed, 1 skipped | Draft; clean structurally | Exact-input check failed; Windows admission check skipped; owner audition and formal review: **PENDING**. |
| [#40 conditioned NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/40) | `140b9323b881315cde23c1f59add45ee4a0c5e14` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [1/1](https://github.com/techrote/USBaudio-ESP32S3/pull/40/checks) | Draft; clean; 27 behind | Physical install/capture/timing/audition: **NOT-RUN**; external VID/PID allocation pending. |
| [#36 POLYGLOT](https://github.com/techrote/USBaudio-ESP32S3/pull/36) | `9cf3a27f339a610c6cf8199ad30b7e34394253a8` | `tts/tts-foundry-001` @ `9cd0da547a74dfa92235605954a102ef903cb6e7` | [15/15](https://github.com/techrote/USBaudio-ESP32S3/pull/36/checks) | Draft; **DIRTY**; diverges from current #30 parent | Reconcile overlapping files and PID/custom-profile upload; physical USB and owner audition: **NOT-RUN**. |
| [#35 NEUROVOX](https://github.com/techrote/USBaudio-ESP32S3/pull/35) | `e5ec776d9f228ddb354f2be55443012bb80c658a` | `tts/tts-foundry-001` @ `9cd0da547a74dfa92235605954a102ef903cb6e7` | [12/12](https://github.com/techrote/USBaudio-ESP32S3/pull/35/checks) | Draft; **DIRTY**; diverges from current #30 parent | Reconcile parent/base and conflicts, then identity and physical qualification: **NOT-RUN**. |
| [#30 TTS baseline](https://github.com/techrote/USBaudio-ESP32S3/pull/30) | `9cd0da547a74dfa92235605954a102ef903cb6e7` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [13/13](https://github.com/techrote/USBaudio-ESP32S3/pull/30/checks) | Draft; clean; 21 behind | Issue #34 named-board authorization pending; physical UAC/CDC, continuity, telemetry and speech evaluation: **NOT-RUN**. |
| [#28 physical DSP](https://github.com/techrote/USBaudio-ESP32S3/pull/28) | `f41c01f99d222a64e9f796e941a689893aad07e1` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [24/24](https://github.com/techrote/USBaudio-ESP32S3/pull/28/checks) | Draft; clean; 21 behind | Historical sample-position gaps remain unresolved; source-index continuity oracle and integrated physical trials: **NOT-RUN**. |
| [#23 TRN-01](https://github.com/techrote/USBaudio-ESP32S3/pull/23) | `de329ba75690a458665346fe577f6964ec9a8bb9` | `main` @ `c1460f645814a6bdd661bf61ae7bbdcd62abe27a` | [29/29](https://github.com/techrote/USBaudio-ESP32S3/pull/23/checks) | Draft; clean; 9 behind | Shared-mode PCM identity: **FAIL**; on-wire descriptors, lower-period, playback-only, recovery and DAW gates remain open/NOT-RUN. |

The SHA in the target column is the target branch tip observed via `git ls-remote`; PR head and review metadata came from GitHub. For main-target branches, “behind” compares current main with that PR head. #42/#43 form a delivery chain; #35/#36 target the live #30 source branch. “Clean” is structural mergeability only. The matrix reports software workflow outcomes separately from physical qualification and owner acceptance.

### Merge-down order

1. Sync stale main-target branches, resolve #44/#35/#36 conflicts, repair #42's failed exact-input check, regenerate #43 against a corrected #36 donor, and rerun affected exact-head consumer workflows.
2. Treat #56 as the narrowest software-only candidate, not a completed instrument. Its deterministic fixture is not concurrent scheduler or target lifecycle evidence; issue #25 remains open. Do not promote until its scope and physical lifecycle bar are explicitly addressed.
3. Qualify #23 before using its results as evidence for #28; then run #28's indexed-source oracle and integrated R1/R2/R3 profiles. Each image needs its own physical receipt.
4. For TTS, qualify #30 under issue #34's board authorization; reconcile and qualify #35/#36; then use #35 for #40 and #30 as comparison for #46. #43 waits for #42 and a corrected #36 donor.
5. Keep #41 → #42 → #43 on the delivery branch separate from mainline promotion. #41 is already merged on that delivery branch; #42/#43 retain independent Windows and owner-audition gates.
6. #44, #47, #49, #65, #66, #74 and #75 are otherwise independent. Serialize catalogue/RAG changes and rerun shared-file consumers after each merge.

All implementation PRs remain Draft/HOLD. None has both its declared acceptance evidence and a formal review, so no implementation PR is recommended for merge at this snapshot. PR #72 and docs-only PR #76 were already merged. A complete documentation-only snapshot is independent of the open physical gates; green builds alone do not close them.

## Campaign 022 — current PR inventory and promotion decision

- **Observed:** 2026-12-05 03:55 UTC, before publication of this documentation update. Main is `97c9d036da506c86df4f71d4beca2a2802865cba`, produced by docs-only [PR #77](https://github.com/techrote/USBaudio-ESP32S3/pull/77) at 03:19 UTC. At this snapshot, 26 issues and 18 PRs are open; all 18 PRs are Draft and none has a formal review submission. The current full head/check/gate table is in the [Campaign 022 roadmap snapshot](PR-MERGEDOWN-ROADMAP.md#current-refresh--campaign-022).
- **Recent software completion — PR #75:** head `6e4e6d718666c7a2430633c2c1823550bb9e521b`, based on main `97c9d036`; exact-head hosted checks passed **9/9** across UTL/WLD/RAG runs [47474805425](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47474805425), [47474805441](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47474805441) and [47474805486](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47474805486). The 1,991,250-byte target bundle has GitHub archive SHA-256 `8a6c02ff6c7949d99407d4d25af9eeed6c5f922c506c10713c6d6ac56f1954d7`; six inner manifest entries were rehashed. The 226,560-byte app SHA-256 is `efcd2297b6f5c366ab0e11607cb6a40fb2913f33c1d0133bb98c52d32fbe7338`. Host PnP binding is source-tested; live endpoint association, UAC streaming, continuity, recovery, latency and owner acceptance remain **NOT-RUN**.
- **Recent software completion — PR #56:** head `0488446fa963a6fe1bf121922995bd93302f65b9`, based on the observed main. Exact-head [run 47473589841](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47473589841) passed **18/18**, including hosted GCC ThreadSanitizer. A pthread fixture concurrently runs production `midi_task`/panic publication and the panic-barrier reader while publication is paused. This validates that tested host interleaving; it does not model the full `synth_task`, FreeRTOS/TinyUSB or target lifecycle. USB/MIDI stop/reopen, physical recovery, target timing, owner acceptance and formal review remain **NOT-RUN**.
- **PR #42:** exact-input run [47401117228](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47401117228) failed with HTTP 404 while fetching pinned Actions artifact `15574660659`, which expired 2026-12-03. Assembly did not run and the dependent Windows job was skipped. Independent inspection found no bounded code/test repair that can recreate those exact bytes. Reacquire the same immutable input or obtain an explicit rebaseline decision; never substitute different bytes. Owner audition and formal review remain pending.
- **Structural debt:** GitHub reports `DIRTY` for #28, #35, #36, #44 and #49. #43 has no hosted checks and depends on #42 plus a currently accepted #36 donor. Green checks do not clear these integration states or the specimen-specific physical gates.
- **Promotion decision:** no implementation PR is merge-ready at this snapshot. #75 and #56 are the closest recent software/evaluator corrections, but both remain Draft/HOLD under their own physical acceptance contracts. Owner direction is to merge completed work after exact-head checks, applicable acceptance evidence, clean integration and independent review agree; this does not authorize marking physical gates complete from CI or automatically merging all green drafts. This documentation campaign changes no implementation or issue state.
- **Hardware/issue disposition:** no board was accessed, reset, streamed or flashed. No issue was closed. Next, publish/review the bounded Campaign 022 documentation update, then resume physical qualification for #23/#28/#56/#75 when the boards are available, alongside independent source-level repair of recoverable integration blockers.
