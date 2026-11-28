# USB audio transport convergence status

**Disposition:** Draft/HOLD for owner review. No merge or firmware writes were performed in this convergence update. Historical measurements remain identified by their original image, recorder and comparison interval.

## Acceptance gates

| Gate | Result | Evidence and scope |
| --- | --- | --- |
| Pinned target firmware builds | **PASS; byte reproducibility pending** | PR #23 baseline, mic-1ms, phy-diag and syn-r1/r2/r3 passed pinned ESP-IDF 5.5.6 builds. PR #28 standalone DSP/R1/R2/R3 and R3 diagnostic builds passed on 0b75c20. The PR #28 consumer build from e68b6fa passed in [CI run 46156380542](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46156380542). An artifact comparison exposed nonidentical build metadata; PR #23 commit fd96a02 enables full ESP-IDF reproducible mode and its hosted confirmation is pending. |
| Numerical identity, frame buffers and native regressions | **PASS** | PR #23 native audio-core and renderer tests pass, including exhaustive PCM16 identity, frame-aligned ring behavior and lifecycle recovery. The host continuity oracle passes negative injections for loss, duplication, reorder, corruption, reset, channel swap and truncation. |
| Descriptor validation | **PASS compiled / NOT-RUN on wire** | PR #23 hosted ELF extraction passes all six profiles. Instrument profiles share a 261-byte configuration descriptor and the same 18-byte device descriptor. No independent USB bus descriptor capture was made. |
| Windows evaluator build and offline checks | **PASS** | PR #23 locked .NET utility and PR #28 capture utility builds/self-checks pass on their recorded hosted runs. The corrected PR #28 exclusive path uses one MTA-owned WASAPI client and does not call `GetNextPacketSize` in exclusive mode. |
| Physical Windows UAC enumeration | **PASS** | Board A enumerated as UAC2 playback/capture plus optional HID on the in-box class driver. The R3 capture endpoint also enumerated as a capture-only UAC device. No vendor audio driver was installed. |
| Stereo playback, capture and full duplex | **PASS on Board A** | The PR #23 exclusive duplex identity trial compared 8,616,000 frames over 180 seconds at a requested 10 ms WASAPI buffer, with zero PCM mismatches. Capture-only synthesis also produced measurable stereo audio. |
| Exact digital identity | **PASS exclusive / FAIL strict shared** | Exclusive Board A identity was bit-exact for 180 seconds. Shared raw identity repeatedly differed by up to 2 PCM16 LSB and reported a Windows discontinuity flag; the cause is not isolated. |
| Sustained streaming | **PARTIAL** | Board A's 180-second duplex trial passed. Three historical five-minute exclusive R3 trials reported device-position gaps of 480+480, 2,880 and 480 frames. The corrected recorder's five-minute musical R3 capture reported no WASAPI position gaps, but strict source-sample continuity was NOT-RUN. A corrected-recorder 30-minute capture is in progress and will be classified after its receipt is checked. |
| Stream lifecycle and recovery | **PARTIAL** | PR #23 mode changes, start/stop and explicit lifecycle-generation resets are tested; physical playback-only, suspend/resume and cable recovery remain open. PR #28 R3 had 14 short exclusive restart trials including a post-reconnect trial. |
| Useful onboard DSP | **PASS** | Board A waveshaper and 120 ms stereo delay each matched an independent host integer reference for 552,000 frames. PR #28 DSP-03 has 83/83 numerical checks and 16,362 isolated physical timing observations; those timings were not measured under USB streaming. |
| Integrated instrument profiles | **BUILD PASS / PHYSICAL NOT-RUN** | R1, R2 and R3 renderer profiles build on the common TRN-01 transport with lifecycle-generation resets. The three profiles have not been flashed or physically qualified. Standalone SYN-PHY-001 physical results do not qualify these integrated profiles. |
| DAW routing and native ASIO | **NOT-RUN / NOT-CLAIMED** | Ordinary DAW endpoint routing was not tested. UAC enumeration does not imply native ASIO support. |
| Wireless expansion | **OPTIONAL / NOT-RUN** | Not required for standalone transport or instrument acceptance. |

## Hardware state

- **Board A:** Windows currently shows the prior `303A:8001` UAC2 playback/capture function and HID. The last previously verified application was the `phy-diag` profile, SHA-256 `75a5024ac251db04f9a483c4b14bed6d4d7d4a0be97c067f9e7641c800c7ded9`; this image hash was not reread during this convergence update.
- **Board B:** Windows currently shows the `303A:8051` capture-only UAC function used by the corrected-recorder trial. The previously recorded R3 application SHA-256 is `58af75589c8ecd52ce49290006122030d4ebf1e3072cf0af528f170bab25b14c`; it was not reread during this capture.
- No firmware was written and no eFuse was modified in this convergence update. Private backup material remains outside Git.

## Population handover and review order

PR #23 is the authoritative transport candidate. PR #28 now carries optional submodule pin `fd96a02313cadba6991a31aa4a82c80654575693`; consumer CI is rebuilding R1/R2/R3 and will compare exact image hashes to PR #23's reproducible artifacts. FX specimens can start from TRN-01's stereo playback/capture path and add bounded processing with independent references; instrument specimens can select a renderer profile or remain standalone. Neither lane is required to adopt a repository-wide runtime.

The first consumer build passed, but its app and bootloader hashes differed from separate PR #23 hosted artifacts even though the R1 sdkconfig, descriptors and partition image matched. Detailed R1 binary comparison found embedded ELF/build identity bytes and a bootloader timestamp. PR #23 now turns on `CONFIG_APP_REPRODUCIBLE_BUILD=y`. Its push and PR builds at `fd96a02` produced byte-identical R1/R2/R3 app, bootloader and partition images; the consumer rebuild against that pin is pending.

Review PR #23 first. Once its owner-approved merge strategy determines a stable source revision, move PR #28's submodule pin to that revision and rerun consumer CI; keep both candidates Draft/HOLD until their evidence and remaining physical gates are reviewed. The integration contract and exact build procedure are in [TRN-01 consumption](../integrations/TRN-01-CONSUMPTION.md).

## Evidence links

- [PR #23 physical qualification](../integrations/trn01-transport/specimens/usb-transport/TRN-01-espressif-uac/QUALIFICATION.md)
- [PR #23 renderer hashes and hosted artifacts](../integrations/trn01-transport/specimens/usb-transport/TRN-01-espressif-uac/evidence/syn-ports-hosted-builds-20261128.json)
- [PR #28 corrected R3 recorder receipt](../specimens/synth/SYN-PHY-001-pm-uac/evidence/physical/r3-corrected-recorder-exclusive-5min-20261128.json)
- [Lossless five-minute R3 capture archive](https://github.com/techrote/USBaudio-ESP32S3/releases/tag/untagged-5458f70d65298db8ac4f)
- [PR #28 hosted diagnostic firmware build](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46155420369)
- [PR #28 TRN-01 consumer build receipt](../integrations/trn01-consumer-build-20261128.json)
