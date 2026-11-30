# TTS-CORRECTED-RECONSTRUCTION-001 — Draft/HOLD

Evidence-only reconstruction of the four corrected speech engines at #39 749df2948312c275be0d911df18d62a3a3a61b3e. No source/firmware/workflow edits. No hardware actions or acceptance claims.

The original executed assembler, check script, output ledger and regression receipt are retained byte-for-byte. The historical combined prior input ledger (SHA256 f14b7fd4c8047548e2ae339babc027178c02544342b1a8329ebf9412c682b12e) was unavailable in this run. Do not claim it was recovered. The new TTS-only ledger is a distinct four-row input, generated from the authenticated prior evaluation ZIP (SHA256 17c330d2b4bb92c768b234131be7769d2ee5ec9d6e33d3b07c707ac12ddb3994), with each original archive digest independently matched to live Actions metadata on 2026-11-30 and each application hash computed from its archived flash image. Its SHA256 is ddc09ecd3997a5c9db59512cf0ddfbe685b9feb798b46459f20bb11aff0c9cf3.

The alternate assembler is identical to the original except for the one pinned input-ledger SHA256. All original target identity, archive, app, descriptor, bootloader, population uniqueness, native WAV and extraction checks remain in place. Original assembler SHA256 9a11506f8c6e6977d4e9eeabf288a98c088aa4869e392a754023d46d91972956; alternate SHA256 7e64d50fb7bdb703768748fd1354feddcd84738abec5a78422b82c5e46b80dc9.

## Inputs

Download the original **outer** GitHub Actions artifact ZIPs (authenticated GitHub access required), without repacking, into a local inputs directory, naming each github-actions-artifact-ID.zip. All 11 selected artifact digests were available/unexpired and match the original wrappers in the local package as of 2026-11-30. The original 16 jobs and four successor jobs are successful; no rebuild necessary.

| Run | Artifact IDs |
|---|---|
| [46262599470](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46262599470) | 15310607513, 15310722092, 15310697923 |
| [46276367433](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46276367433) | 15316805976, 15316221122 |
| [46276398280](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46276398280) | 15316641474, 15316346674 |
| [46411881956](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46411881956) | 15375585996, 15374352385, 15374292590, 15375211324 |

Exact external population receipt (read-only): [cumulative-receipt.json](https://github.com/techrote/USBaudio-ESP32S3/blob/59696b1f61d4b6cbe09f21dd434c0b047be05d3e/delivery/USB-AUDIO-POPULATION-JOINT-001/cumulative-receipt.json), SHA256 88428dd387576dafbd6baecaf6a007de5d2f602a61d88f1407dc9f1e4aa1901c. Save as population.json.

## Executed reconstruction

From this directory with Python 3 (tested Linux Python 3.13.5, zlib 1.3.1):

    python assemble-recovery.py inputs recovered-tts-input.json population.json replay/TTS-corrected-HOLD.zip
    python check.py replay inputs

Actual input wrappers for this replay were recovered byte-for-byte from the authenticated previously delivered corrected ZIP, not redownloaded from hosted storage; live artifact metadata was checked separately. Full assembler completed: four targets, 22 distinct scoped IDs, 150 original/preview pairs, 359 clean-extracted files. Separate regression tool completed: 358 manifest entries, 302 links, 150 attenuation checks and 24 negative controls. Both output files and the generated additional-checks.json compared byte-identical with the previous delivery. Expected archive: 105564580 bytes, SHA256 17c330d2b4bb92c768b234131be7769d2ee5ec9d6e33d3b07c707ac12ddb3994. Expected output JSON SHA256 92fc5861e5716e008ce3bad759df0045e795466e798750250e2efeb5e50782b9. Expected checks JSON SHA256 974ba9abdbc175c8b3955140a98ae79d5da20c440481d1cb4db11c61161f7e26.

This is executed author evidence for portable reconstruction, not independent acceptance, Windows execution, browser playback or physical USB. Other compression runtime versions may differ in archive bytes; check exact hashes and fail closed. Preserve earlier adverse evidence. External VID/PID allocation, live profile CDC, physical streaming, flashing, deployment and release remain HOLD. No firmware installation implied. See #34 for owner physical evaluation.
