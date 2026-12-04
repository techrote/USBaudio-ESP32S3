# PR completion campaign log

Append-only record of bounded repository completion and mergedown campaigns. This file supplements the dated [completion epic](PR-COMPLETION-MERGEDOWN-002.md); it does not supersede a specimen's historical measurements or change its acceptance criteria.

## Campaign 001 — inventory and completion-doc baseline

- **Date:** 2026-12-04.
- **Purpose:** Refresh issue/PR inventory after merging the first completion ledger and establish the issue-to-PR map and promotion runbook.
- **Main SHA:** `3d8483123fcdd0e227abc291cc8c31f7ecae8cbb` (PR #51 merge commit).
- **Repository state:** 26 open issues; 16 open PRs, all Draft. Seven PRs reported `mergeable=false`. Actions results were green where returned; exact-head runs were not returned for #26, #37 and #43. Current head/base list is captured in the epic; refresh before future decisions.
- **Earlier completion:** PR #51's historical ledger merged at the SHA above. This campaign does not alter that snapshot.
- **Disposition:** No implementation PR was promotion-ready under the specimen contract at inventory time. The completion documentation is the current bounded change; no hardware operation, firmware write, issue closure, or implementation merge is claimed by this record.
- **Next actions:** Preserve #23's remaining physical/host gates; resolve candidate-specific integration and exact-head CI before promotion; choose the #26/#27/#37/#38 integration path; retain TTS and cluster dependency order.

## Reusable campaign record

Copy this section for each later campaign, fill every applicable field, and keep unknowns explicit:

### Campaign NNN — short purpose

- **Date / contributors / independent reviewer:**
- **Purpose and bounded issue slice:**
- **Main SHA / PR head SHA / target SHA / merge base:**
- **Dependencies and exact dependency SHAs:**
- **Toolchain, profiles and artifact identities:**
- **Executed commands and exact workflow/run IDs:**
- **Results, sample counts, denominators and artifact links:**
- **Physical board/host context and recovery status (if applicable):**
- **Reviews and owner evaluation:**
- **Disposition:** merged / keep Draft-HOLD / superseded / NOT-RUN, with reason.
- **Merge SHA and post-merge verification (if merged):**
- **Issue update/closure and evidence link:**
- **Remaining limitations and next action:**

## Campaign 002 — refresh CMP-01 and CLU-05 against main

- **Date:** 2026-12-04.
- **Purpose:** Integrate the newly published completion epic/mainline changes into the #47 CMP-01 and #49 CLU-05 branches, preserve candidate independence, run exact-head checks, and update their PR dispositions.
- **Main SHA:** `d1f05dfcb1916de93f64be56880025983da0b58a` (PR #52 completion-doc merge).
- **PR #47:** merge commit `5c181aac669363339533e81e21bcc5fc6b0bbf3c`, tree `7f7e760732e980016e838c290f7087e07893af5c`, parents `e3c3ca50e8a143a98386fe0340ef650ced505304` + main `d1f05dfcb1916de93f64be56880025983da0b58a`. Hosted CMP-01, RAG and WLD-01 runs `47256585596`, `47256585613`, `47256585673` passed. The local 17/17 Python checks and clean pinned target build passed; local native C was NOT-RUN because a compiler was unavailable. Windows line-ending normalization changed the raw-byte source digest during the build check, so prior tracked binary/receipt evidence was retained. PR remains Draft/HOLD for physical CDC operation/recovery/performance.
- **PR #49:** merge commit `66ab0a88ea5e517fbd37c97e2d686fbc000ae1ce`, tree `e31deb9433b6d4e109571186f61cd32593224890`, parents `a69391e953a76a5c260fd04e20a230eecb992ee0` + main `d1f05dfcb1916de93f64be56880025983da0b58a`. Hosted CLU-05, WLD-01 and RAG runs `47256584369`, `47256584303`, `47256584551` passed. The local GCC 13.3 ASan/UBSan protocol test and pinned ESP-IDF 5.5.6 host/worker builds passed. PR remains Draft/HOLD for physical connector/power admission, RPC, recovery and runtime measurement.
- **Artifacts:** #47 hosted bundle digests `7635f8c5c9d6ef018e10b86bf2b0ba82bb0bd8520c54f50fc8c8cb89276e6393` and `afa52870274d9d86f205f2ebaf0d3d4fec59d888c91b8f973cbe03ec67f1183f`; #49 host, worker and native bundle digests `ef4a0e3f188486185b106a3b3c4837d62e0bc347f11864e01395ca33823d0c03`, `0b8a750e64fbc6422eff6e44d56ee8fa5c2cb41944c9d7ad512fdc4485f27f00`, and `31d0cbc8708cb691bc02e1c0800fafdbf87706f6d8f43540007e0aa7269d4697` respectively. See [the current PR inventory](PR-COMPLETION-MERGEDOWN-002.md).
- **Disposition:** Both branches are pushed and GitHub reports them mergeable, but no implementation PR was merged or issue closed. No board was connected or flashed. The other open PRs remain subject to the refreshed mergeability table and their own evidence gates.
- **Next actions:** Resolve stale/conflicting bases in transport and population PRs; pursue physical evidence for #23 before promoting #28; complete physical CDC and cluster gates before any #47/#49 promotion.

## Campaign 003 — correct and requalify PR #38 panic ordering

- **Date:** 2026-12-04.
- **Purpose:** Complete the software review and exact-head qualification of the cumulative synth/FX integration candidate after an independent source audit found that MIDI panic handling could erase a later Note On from the same input batch.
- **Main/base:** main was c74760dbb15f876559dd37176a282dca2fc94495; PR #38 was based on that exact SHA.
- **PR #38 source:** before correction, 10ab6d2d646a5f421ed21b4ff94c9cbc7cbd653a; corrected head 80809addaa80574a2defd7a752b194cd2593db03; corrected tree e8636da8bdcb4dc498c06e88ac72d5018aa77307.
- **Correction:** queued synth MIDI events now carry a panic serial. The DSP consumer advances the panic barrier before consuming events and discards events older than the barrier instead of clearing the complete queue. Any queue overflow advances the serial, protecting against stale queued notes when a note-off is dropped.
- **Regression coverage:** the actual adapter fixture covers a pre-panic Note On followed by CC120 or CC123 and a fresh same-batch Note On, plus a panic injected while the consumer drains queued events. It confirms the earlier event is dropped and the later event plays.
- **Local checks on corrected head:** GCC/G++ 13.3 native suites passed for all six synth and all six FX specimens; 163 FX numerical checks passed; FX control self-test 7/7; source-identity tests 6/6. The synth adapter fixture passed 42 checks with GCC AddressSanitizer and UndefinedBehaviorSanitizer; its host doubles do not measure hardware timing.
- **Exact-head hosted checks:** [Synth run 47272483744](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47272483744) passed 17/17 jobs, including native variants, audition, and 12 target/descriptor builds covering six synth specimens in MIDI and UAC variants. [FX run 47272482925](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47272482925) passed 10/10 jobs, including native variants, six target builds/linkage audits, and owner-delivery packaging. [RAG run 47272482975](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47272482975) passed 2/2; [WLD run 47272482916](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47272482916) passed 1/1. Total: 30/30 jobs on the corrected SHA.
- **Artifacts:** [Synth audition artifact 15812030917](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47272483744/artifacts/15812030917), 106,031,890 bytes, SHA-256 c04599fcbb69df68e6f57b2015da1b2c400d6770fdb717d687688fa2a563b540. [FX owner-delivery artifact 15812596189](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47272482925/artifacts/15812596189), 58,853,217 bytes, SHA-256 baaee43a9a788dc156a6138de3321319277863193f21537ccbfdf746eb083197. The per-profile firmware and descriptor receipts are retained in the same exact-head workflow runs.
- **Reviews:** two Luna6 Max subagents performed separate source/qualification work. The source audit found the panic defect and the follow-up exact-head run independently exercised the fix. GitHub still has zero submitted formal reviews; these agent results are not represented as a submitted GitHub approval.
- **Physical evidence:** NOT-RUN for the 12 synth target variants and six FX target images. No board was accessed or flashed in this campaign. Hosted builds, descriptor receipts, auditions, and host fixtures do not establish physical USB audio, device MIDI behavior, latency, lifecycle, or sustained operation.
- **Disposition:** PR #38 remains open Draft/HOLD; no implementation merge or issue closure is claimed. The exact-head software gates now pass, while physical qualification and formal independent review remain outstanding.
- **Next actions:** qualify the integrated profiles on identified hardware with repeatable audio/MIDI oracles, complete lifecycle and sustained-operation gates, obtain the required independent review and owner acceptance, then refresh base/head/checks before considering promotion. The existing docs-only merges #51–#53 are already on main; this campaign does not alter their historical records.

## Campaign 004 — refresh transport and physical DSP PRs

- **Date:** 2026-12-04.
- **Purpose:** Sync PR #23 and PR #28 with current main, reproduce the strict capture-verdict tests called out by the PR #28 review, rerun exact-head hosted checks, and refresh both PR descriptions. Also confirm the refreshed #47/#49 heads remain software-qualified after the mainline update.
- **Main SHA:** `4476b2fc3605492c15f4eaef1be1ddb310f6a157` (PR #54 merged).
- **PR #23:** ordinary merge commit `c95645018885d7e75f4af8a7313d885a2055f1e0`, tree `33668b9daa6b87e15014673937291688cdfb33a`, parents prior head `d9384645fa394558107432c3978aa352edb09942` and main `4476b2fc3605492c15f4eaef1be1ddb310f6a157`. Exact-head hosted checks passed: [TRN-01 run 47276216374](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47276216374), 13/13 jobs; [archive/computational run 47276216263](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47276216263), 2/2; [host qualification run 47276216281](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47276216281), 1/1. PR description now records the current head, exact checks and unchanged physical limitations.
- **PR #28:** ordinary merge commit `adb586a750bfa64ddbdcde096916dacfa40286e6`, tree `a77eccabf39422b9722d03c1c178cb1524b59e78`, parents prior head `12741dfa614b7adc75fc99dfcdf9fa002698ad8e` and main `4476b2fc3605492c15f4eaef1be1ddb310f6a157`. The reviewed strict-verdict correction at source commit `78e3ddfa5d05ebee067998e40ebed9604c47ea04` now bounds the frame shortfall and rejects each relevant capture error; an enabled passing sequence oracle is required for strict PASS. Local .NET 8 locked restore/build passed with zero warnings/errors, and `--self-check` rejected the former 95% rule, a one-frame tolerance violation, buffer/silent/deadline faults, event timeouts, and missing/failed/unavailable sequence oracles. DSP-03 capture-integrity tests passed 40/40; WLD-01 host tests passed 14/14; the current-head deterministic render verifier passed for 192,000 frames (PCM SHA-256 `818d91e4800cabcf2a22b09a5079239ab701e6`, WAV SHA-256 `96402c5bf1706caeaf78e4e9561f2d2d31f93e6e9127bbf714169921a26b920a`). Exact-head hosted checks passed: [embedded, consumer and Windows run 47277379200](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47277379200), 3/3 jobs; [RAG/computational run 47277379466](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47277379466), 2/2; [WLD-01 run 47277379214](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/47277379214), 1/1. PR description records the correction and the new exact-head evidence.
- **PRs #47 and #49:** current heads `b91372650fd82ca0dc42013eea415141fc005477` and `d461fdd6c1460de65c5455811276c6a8d5235f64` both target main `4476b2fc3605492c15f4eaef1be1ddb310f6a157`; their ordinary sync commits preserve their previous heads. #47's current exact-head CMP/WLD/RAG runs `47275462039`, `47275462037`, `47275462081` passed 5/5 jobs. #49's CLU/WLD/RAG runs `47275489093`, `47275489092`, `47275489069` passed 6/6. Their physical CDC and USB-host/worker gates remain NOT-RUN.
- **Physical and review boundary:** no physical board, USB serial port or firmware image was accessed in this campaign. The active allocation did not include the boards' serial ports. The historical UAC/DSP recordings remain attached to their exact older images; this campaign does not extend their physical duration or qualify integrated firmware. PR #23 still has strict shared-mode identity FAIL plus lifecycle/on-wire/DAW gates NOT-RUN. PR #28 still has the R3 sequence-oracle trial and integrated R1/R2/R3 physical qualification NOT-RUN. #47/#49 remain physically unqualified.
- **Disposition:** PRs #23 and #28 are synchronized, GitHub reports them mergeable, and exact-head software checks pass. All four implementation PRs remain Draft/HOLD under their stated physical acceptance contracts. No implementation PR was merged and no issue was closed.
- **Next actions:** run the predeclared physical R3 frame-index/CRC and integrated-profile trials when the allocated boards are available; record the exact images, endpoint/host, counters and sample denominators. Then pursue #47/#49 physical CDC and worker qualification and sync other conflicting/stale PRs before promotion.
