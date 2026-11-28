# USB audio transport convergence status

**Disposition:** Draft/HOLD for owner review. No automatic merge. Both allocated S3s now run their assigned UAC2 firmware and have current PnP-container associations. Short exact identity, effects and instrument trials pass, but sustained reliability remains **not qualified** because long runs include source loss and contradictory 40 ms outcomes. Historical results remain tied to their original image, host tool and comparison interval.

## Acceptance gates

| Gate | Result | Evidence and scope |
| --- | --- | --- |
| Pinned firmware builds and artifact identity | **PASS hosted / R3 SHORT PHYSICAL CAPTURE PASS** | PR #23's six profiles pass ESP-IDF 5.5.6 CI. Two independent hosted runs produced byte-identical R1/R2/R3 app, bootloader and partition images. PR #28 final-head consumer run [46161285152](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46161285152), using corrected PR #23 pin `5046658`, built all three renderers and the script verified all nine image hashes and lengths. |
| Numerical identity, frame buffers and native regressions | **PASS** | PR #23 native audio-core/renderer tests include exhaustive PCM16 identity, frame-aligned ring behavior and lifecycle recovery. Its continuity oracle rejects loss, duplication, reorder, corruption, reset, channel swap and truncation. |
| Descriptor validation | **PASS compiled / NOT-RUN on wire** | Hosted ELF extraction validates all six PR #23 profiles and the three TRN-01 renderers. The common UAC configuration descriptor is 261 bytes. No independent USB bus capture was made. |
| Windows evaluator build and offline checks | **PASS hosted** | The MTA-owned event-driven exclusive path avoids `GetNextPacketSize`. Latest PR #23 source commit `a8dfea976249e2715db743077bb1c3dbeaf0f7db` adds negotiated buffer period and >10 ms packet histograms; local build/self-check and all five hosted jobs passed in [run 46191180969](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46191180969). |
| Physical Windows UAC enumeration | **PASS; CURRENT ROLES ASSIGNED BY INSTALL** | A was flashed on COM22 with the pinned duplex phy-diag image, B on COM23 with integrated TRN-01 R3. Both enumerate `303A:8001` audio/HID, privately matched by chip serial and PnP container. A is Windows audio device 2, B device 4. Both read USB_PHY_SEL=0. |
| Stereo playback, capture and duplex | **PASS in named trials** | Board A has three exact 5-minute identity trials at 10 ms and a later exact 30-minute identity repeat at 40 ms. Board B produced a continuous 5-minute integrated R3 capture. Separate long-run failures remain documented below. |
| Exact digital identity | **PASS in short trials / FAIL to establish sustained reliability; FAIL strict shared** | A 30-minute 10 ms run had three 480-frame source gaps and 72,098,190 mismatched scalar samples. One 30-minute 40 ms run had a 480-frame firmware loopback underflow; a later instrumented 40 ms run passed all 86,376,000 frames exactly. Shared raw identity differed by up to 2 PCM16 LSB and reported a Windows discontinuity flag; its cause is unresolved. |
| Sustained capture/streaming | **FAIL / unresolved** | The contradictory 30-minute Board A identity outcomes and a Board B 30-minute deterministic-noise position gap prevent a continuity PASS. The later exact Board A 40 ms repeat does not negate the earlier underflow. The separate 30-minute musical R3 recording remains recording PASS, source continuity INCONCLUSIVE without a sequence oracle. |
| Stream lifecycle and recovery | **PARTIAL** | Transport lifecycle generations and start/stop/mode changes are covered by native tests. PR #28 reported 14 short R3 restart trials. Physical playback-only, suspend/resume and mapped-board reconnect qualification remain open. |
| Useful onboard DSP | **PASS in sustained reference trials** | Board A waveshaper and 120 ms stereo delay each matched an independent host integer reference for 14,376,000 frames in 5-minute full-duplex trials. PR #28 DSP-03's isolated 16,362 timing observations remain distinct from streaming budgets. |
| Integrated instrument profiles | **R3 5-minute capture continuity PASS; exact source oracle INCONCLUSIVE** | Board B integrated R3 produced 14,426,880 captured frames with no host position gaps/overlaps, fresh HID status and zero steady firmware counter faults; musical PCM had no independent exact reference. R1/R2 physical tests remain NOT-RUN. |
| DAW routing and native ASIO | **NOT-RUN / NOT-CLAIMED** | Ordinary DAW endpoint routing has not been tested. UAC enumeration does not imply native ASIO support. |
| Wireless expansion | **OPTIONAL / NOT-RUN** | Not required for standalone transport or instrument acceptance. |

## Current Windows and board state

The owner directed a fresh A/B firmware assignment after both attached S3s were positively identified. Earlier cable-order labels are superseded. The read-only selector is **0 on both chips** and cannot identify a role. No eFuses were written and no new flash backup was taken, per owner direction.

| Role | ROM port at install | Installed firmware | Current Windows audio name |
| --- | --- | --- | --- |
| A | COM22 | PR #23 TRN-01 phy-diag, app SHA `75a5024ac251db04f9a483c4b14bed6d4d7d4a0be97c067f9e7641c800c7ded9` | Speakers / Microphone **(2- Audio control)** |
| B | COM23 | Integrated TRN-01 R3, app SHA `fc247b6f436604cfa37aa38e745f22247c1272826ae9ddce94183568dc51a71d` | Speakers / Microphone **(4- Audio control)** |

Both are S3 rev 0.2, 4 MiB XMC flash, 2 MiB PSRAM. Both now enumerate audio/HID; ROM COM ports disappear during audio operation. To recover, hold BOOT, tap RESET, then release BOOT; COM numbers may change. CH340 COM21/COM24 are unrelated ESP8266 devices. The historical selector-one capture-only `303A:8051` device has not been identified in this assignment.

A passed three independent 5-minute 10 ms exclusive identity trials (14,376,000 compared frames each) and a 30-minute instrumented 40 ms repeat (86,376,000 frames, zero mismatches or gaps, zero steady underflow/stale, no host deadline misses). Two 30-minute failures remain: the 10 ms trial lost three 480-frame spans; a separate 40 ms run suffered one 480-frame firmware loopback underflow and massive subsequent PCM mismatch despite continuous WASAPI positions. The 3 ms five-minute extension also failed with one 288-frame capture-position gap near 30 seconds, although host service timing and firmware steady-state counters stayed clean. The 30-minute 10 ms receipt also records late capture QPC intervals. These failures prevent a qualified sustained profile.

An exploratory 8-second period sweep passed exact identity at 3, 4, 5, 8, 10 and 20 ms; the endpoint rejected 2 ms with `AUDCLNT_E_INVALID_DEVICE_PERIOD`. The 3 ms five-minute extension failed, so no stable minimum is established. The [short-sweep receipt](../integrations/trn01-transport/specimens/usb-transport/TRN-01-espressif-uac/evidence/physical/exclusive-buffer-sweep-20261128.json) and [raw PCM bundle](https://github.com/techrote/USBaudio-ESP32S3/releases/download/untagged-5458f70d65298db8ac4f/trn01-exclusive-buffer-sweep-20261128.zip) are published. The five-minute failure has a [sanitized receipt](../integrations/trn01-transport/specimens/usb-transport/TRN-01-espressif-uac/evidence/physical/exclusive-buffer-3ms-5min-20261128.json) and [full PCM/callback bundle](https://github.com/techrote/USBaudio-ESP32S3/releases/download/untagged-5458f70d65298db8ac4f/trn01-exclusive-buffer-3ms-5min-20261128.zip).

Board A also passed 5-minute waveshaper and 120 ms delay trials against independent host references (14,376,000 exact frames each). Board B's integrated R3 synth passed a 5-minute capture continuity trial (14,426,880 frames, no position gap/overlap or steady firmware counter fault); the musical source has no exact PCM reference. A separate 30-minute Board B deterministic-noise test failed with a 5,760-frame capture-position gap after a 160 ms host packet-service interval. Firmware counters reported no corresponding underflow/drop/stale fault, so host servicing is implicated but not established as the only cause. See current PR #23 [qualification details](../integrations/trn01-transport/specimens/usb-transport/TRN-01-espressif-uac/QUALIFICATION.md).

Exact image hashes, install verification, capture statistics and the hash-addressed downloadable evidence bundle are in the [new role/install receipt](../specimens/synth/SYN-PHY-001-pm-uac/evidence/physical/board-ab-role-install-20261128.json). The prior [inventory receipt](../specimens/synth/SYN-PHY-001-pm-uac/evidence/physical/current-windows-device-inventory-20261128.json) remains historical evidence. The standalone sequence diagnostic remains unflashed.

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
