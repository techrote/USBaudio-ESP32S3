# TTS-PHYSICAL-CLOSURE-001 — Codex delivery (GitHub edition)

**Software PASS (6/6), physical NOT RUN, Draft/HOLD.** Frozen PR #30 source `beb2ec2848fc8a38d6114e6a23272c74b08365f1`; [run 46262599470](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46262599470). Scope: MICROVOX and LPC-SPEAK only. No device operation or merge/release is authorized.

This GitHub edition retains the complete local Codex mission, original hosted target ZIPs and exact-head hosted GCC native audition corpus. It is a reconstruction, not the byte-identical earlier ChatGPT package: its local-only logs are not uploaded. The original firmware archive bytes are unchanged.

## Start

Download and extract the package artifact from the delivery workflow on branch `delivery/tts-physical-closure-001-codex`. Open its extracted directory in local Codex and instruct it to execute CODEX-MISSION.md, beginning with:

```powershell
python .\tools\verify_package.py
python .\tools\verify_package.py --extract .\verified-inputs
powershell -NoProfile -File .\tools\inventory.ps1
```

The verifier never flashes or accesses hardware. Extraction creates review-only command templates with an invalid port placeholder. Inventory is read-only. The owner must separately authorize the exact board/ROM port before reset, boot entry, device experiments or flashing.

If using this repository directory instead of the assembled artifact, authenticate GitHub CLI and run `python tools/verify_package.py --download` from this directory; this obtains the three pinned archives, checks the exact successful run, generates qualification.json and checksums, and then verifies them. Artifact retention is finite; never silently substitute another run.

[PR #30](https://github.com/techrote/USBaudio-ESP32S3/pull/30) · [Physical issue #34](https://github.com/techrote/USBaudio-ESP32S3/issues/34) · [MICROVOX target](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46262599470/artifacts/15310607513) · [LPC-SPEAK target](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46262599470/artifacts/15310722092) · [Native audition](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46262599470/artifacts/15310697923)
