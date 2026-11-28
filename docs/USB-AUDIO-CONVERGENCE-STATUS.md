# USB audio transport convergence status

**Disposition:** Draft/HOLD for owner review. No automatic merge. Firmware writes are not part of this repository update. Historical results remain tied to their original image, host tool and comparison interval.

## Acceptance gates

| Gate | Result | Evidence and scope |
| --- | --- | --- |
| Pinned firmware builds and artifact identity | **PASS hosted / PHYSICAL INTEGRATED PROFILES NOT-RUN** | PR #23's six profiles pass ESP-IDF 5.5.6 CI. Two independent hosted runs produced byte-identical R1/R2/R3 app, bootloader and partition images. PR #28 final-head consumer run [46161285152](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46161285152), using corrected PR #23 pin `5046658`, built all three renderers and the script verified all nine image hashes and lengths. |
| Numerical identity, frame buffers and native regressions | **PASS** | PR #23 native audio-core/renderer tests include exhaustive PCM16 identity, frame-aligned ring behavior and lifecycle recovery. Its continuity oracle rejects loss, duplication, reorder, corruption, reset, channel swap and truncation. |
| Descriptor validation | **PASS compiled / NOT-RUN on wire** | Hosted ELF extraction validates all six PR #23 profiles and the three TRN-01 renderers. The common UAC configuration descriptor is 261 bytes. No independent USB bus capture was made. |
| Windows evaluator build and offline checks | **PASS hosted** | The direct exclusive path uses an MTA-owned event-driven WASAPI client and does not call `GetNextPacketSize` in exclusive mode. The strict-verdict correction at source commit `78e3ddfa5d05ebee067998e40ebed9604c47ea04` passed build and offline qualification checks in [USB DSP CI run 46167203247](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46167203247). The RAG/computational checks passed in [run 46167203219](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46167203219). |
| Physical Windows UAC enumeration | **PASS historically / CURRENT BOARD MAPPING UNRESOLVED** | Prior Windows evidence showed Board A's UAC2 playback/capture plus optional HID and a separate capture-only UAC endpoint on the in-box class driver. The latest PnP snapshot shows the `303A:8001` composite playback/capture device and a separate `303A:1001` Serial/JTAG device on COM23; `303A:8051` is absent. No current PCB-to-endpoint mapping is claimed. |
| Stereo playback, capture and duplex | **PASS on historical Board A** | Exclusive duplex identity compared 8,616,000 frames over 180 seconds at a requested 10 ms WASAPI buffer with zero PCM mismatches. Capture-only R3 synthesis also returned measurable stereo audio. |
| Exact digital identity | **PASS exclusive / FAIL strict shared** | The historical exclusive identity run was bit-exact for 180 seconds. Shared raw identity differed by up to 2 PCM16 LSB and reported a Windows discontinuity flag; its cause is unresolved. |
| Sustained capture/streaming | **PARTIAL** | A corrected-recorder 30-minute exclusive capture on the capture-only R3 endpoint completed 86,406,720 stereo frames. It recorded zero WASAPI discontinuity/timestamp flags, device-position gaps/overlaps, buffer errors, event timeouts or host service deadline misses. This is a **recording PASS**; source-sample continuity is **INCONCLUSIVE** because the musical stream had no frame-index/CRC oracle. Historical R3 host-position gaps remain open. Three clean five-minute duplex trials and an oracle-backed 30-minute run remain outstanding. |
| Stream lifecycle and recovery | **PARTIAL** | Transport lifecycle generations and start/stop/mode changes are covered by native tests. PR #28 reported 14 short R3 restart trials. Physical playback-only, suspend/resume and mapped-board reconnect qualification remain open. |
| Useful onboard DSP | **PASS historical specimens** | PR #23 waveshaper and 120 ms stereo delay each matched an independent host integer reference for 552,000 frames. PR #28 DSP-03 has 83/83 numerical checks and 16,362 isolated timing observations; these timing runs were not under USB streaming. |
| Integrated instrument profiles | **BUILD PASS / PHYSICAL NOT-RUN** | R1, R2 and R3 renderers build on TRN-01 with explicit lifecycle resets. The integrated images have not been physically installed or qualified. |
| DAW routing and native ASIO | **NOT-RUN / NOT-CLAIMED** | Ordinary DAW endpoint routing has not been tested. UAC enumeration does not imply native ASIO support. |
| Wireless expansion | **OPTIONAL / NOT-RUN** | Not required for standalone transport or instrument acceptance. |

## Current Windows and board state

- The latest PnP snapshot contains the `303A:8001` composite playback/capture device and a separate `303A:1001` USB Serial/JTAG device on COM23; the capture-only `303A:8051` endpoint is absent. In an earlier unplug observation, only COM23 disappeared while `303A:8051` remained, so that action did not identify either audio board.
- Read-only esptool probes on CH340 ports COM21 and COM24 both identified ESP8266 chips rather than ESP32-S3. Do not use those ports for this mission's S3 firmware.
- No flash or eFuse write was made during this convergence update. The 30-minute capture used `303A:8051` at the time of capture; its exact installed firmware hash was not reread.
- Do not infer Board A or Board B from COM number alone. The current physical board mapping remains unresolved, and the diagnostic sequence image remains unflashed.

## Reproducibility and population handover

PR #23 is the authoritative transport candidate. PR #28 now pins `5046658cf3d3b2f9a48370bbd60978a2b0b38530`; the consumer script compares all R1/R2/R3 app, bootloader and partition images to the hosted PR #23 manifest. PR #23 runs `46157323047` and `46157329011` are byte-identical for all nine images. The PR #28 consumer run `46158159605` manually matched all nine image digests and sizes against the first run. That comparison exposed a 48-byte bootloader size error in the PR #23 receipt; PR #23 corrected it in `5046658`. Automated cross-lineage enforcement passed in the final-head run `46161285152` and is retained in the [automated consumer receipt](../integrations/trn01-consumer-build-automated-20261128.json).

FX specimens can use TRN-01 stereo playback/capture with bounded processing and independent references; synth specimens can select an integrated renderer or remain standalone. The transport is an optional dependency, not a repository-wide runtime requirement. Review PR #23 first, then review PR #28's explicit pin and consumer checks. Keep both in Draft/HOLD until the remaining physical continuity and lifecycle gates are reviewed.

## Evidence links

- [PR #23 physical qualification record](../integrations/trn01-transport/specimens/usb-transport/TRN-01-espressif-uac/QUALIFICATION.md)
- [PR #23 renderer hashes and hosted artifact receipt](../integrations/trn01-transport/specimens/usb-transport/TRN-01-espressif-uac/evidence/syn-ports-hosted-builds-20261128.json)
- [PR #28 five-minute corrected R3 recorder receipt](../specimens/synth/SYN-PHY-001-pm-uac/evidence/physical/r3-corrected-recorder-exclusive-5min-20261128.json)
- [PR #28 thirty-minute corrected R3 recorder receipt](../specimens/synth/SYN-PHY-001-pm-uac/evidence/physical/r3-corrected-recorder-exclusive-30min-20261128.json)
- [R3 frame-sequence diagnostic hosted build receipt](../specimens/synth/SYN-PHY-001-pm-uac/evidence/r3-diagnostic-sequence-hosted-build-20261128.json)
- [Thirty-minute lossless R3 capture and direct machine evidence](https://github.com/techrote/USBaudio-ESP32S3/releases/tag/untagged-5458f70d65298db8ac4f)
- [PR #28 diagnostic firmware hosted build](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46155420369)
- [PR #28 TRN-01 consumer build receipt](../integrations/trn01-consumer-build-reproducible-20261128.json)
- [PR #28 automated consumer identity receipt](../integrations/trn01-consumer-build-automated-20261128.json)
- [TRN-01 consumption instructions](../integrations/TRN-01-CONSUMPTION.md)
