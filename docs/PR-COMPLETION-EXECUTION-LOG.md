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
