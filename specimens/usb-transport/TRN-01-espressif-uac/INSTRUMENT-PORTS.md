# SYN-PHY-001 renderer ports for TRN-01

**Status:** Source integration and pinned ESP32-S3 builds/ELF descriptor validation PASS; physical qualification NOT-RUN.

The three independently developed SYN-PHY-001 renderers are now available as compile-time profiles in the TRN-01 firmware. Their source lineage is PR #28 head `0f3dfbd9a83ec51d566e72569da90c1eb465af46`:

| Profile | Original renderer source | Source SHA-256 |
| --- | --- | --- |
| R1 eight-voice phase modulation | `specimens/synth/SYN-PHY-001-pm-uac/firmware/main/app_main.c` | `d10a4e148f8d9ea10ec5b5a5229d65431e10f5aae01705391e0210a712acb4bb` |
| R2 Fault Toaster | `specimens/synth/SYN-PHY-001-pm-uac/firmware-r2/main/app_main.c` | `7860f5dbb801b6d1ac76748e9ed2fb062ee98f5a3d7d773dd84b7fe4864ad99b` |
| R3 Arcing Toaster in the Bath | `specimens/synth/SYN-PHY-001-pm-uac/firmware-r3/main/app_main.c` | `a6f5491dcf0addf6ca87bac0350b117dab4463b30a0697a1b27dc96f9df073a3` |

Each port keeps the instrument's sample-generation algorithm, phase state, score, amplitude shaping and stereo balance. The transport-specific entrypoint became `trn01_rN_render`; initialization and reset became `trn01_rN_reset`. These resets are called when TRN-01 lifecycle generation changes, so callback inactivity is not used as a proxy for stop, suspend or reconnect. TRN-01 still owns UAC endpoints, callback scheduling, stereo frame boundaries, HID controls and post-render route/gain/mute. A synth profile emits the selected instrument on capture; its advertised playback endpoint remains available but the synth mode intentionally does not route host playback into the instrument.

Select a profile with `build.cmd syn-r1`, `syn-r2` or `syn-r3`, or the matching `CONFIG_TRN01_RENDER_SYN_RN` Kconfig default. The descriptor and USB profile remain TRN-01 UAC2 stereo PCM16/48 kHz full duplex. The default remains the existing built-in renderer.

The native renderer test passes one 20 ms block against two 10 ms blocks, deterministic lifecycle reset, partial-frame rejection and bounded non-silent output for each instrument. Hosted ESP-IDF v5.5.6 builds and ELF descriptor validation passed for all three profiles at firmware source commit `fd96a02313cadba6991a31aa4a82c80654575693` in [run 46157323047](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46157323047). An independent PR workflow at the same source produced byte-identical application, bootloader and partition images for all three profiles; exact hashes and artifact links are in [the machine-readable hosted receipt](evidence/syn-ports-hosted-builds-20261128.json). All profiles expose the same compiled USB descriptor: 261-byte configuration SHA-256 `a9a6ac11b754f84551d1c365d21ad635d52bac771580c327dc59cb5a579b788a`; 18-byte device descriptor SHA-256 `156c40c92eecc71039dc09509bc09fcc613087eec5031735f98226d12bce669f`. This is ELF-extracted evidence, not a USB wire capture. No instrument profile has been flashed or physically qualified, and target execution time remains unmeasured. See [the qualification record](QUALIFICATION.md) for the separation between host, hosted-build and physical results.
