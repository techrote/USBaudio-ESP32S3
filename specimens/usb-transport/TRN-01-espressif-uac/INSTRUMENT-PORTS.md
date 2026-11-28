# SYN-PHY-001 renderer ports for TRN-01

**Status:** Source integration implemented; pinned target builds pending CI; physical qualification NOT-RUN.

The three independently developed SYN-PHY-001 renderers are now available as compile-time profiles in the TRN-01 firmware. Their source lineage is PR #28 head `0f3dfbd9a83ec51d566e72569da90c1eb465af46`:

| Profile | Original renderer source | Source SHA-256 |
| --- | --- | --- |
| R1 eight-voice phase modulation | `specimens/synth/SYN-PHY-001-pm-uac/firmware/main/app_main.c` | `d10a4e148f8d9ea10ec5b5a5229d65431e10f5aae01705391e0210a712acb4bb` |
| R2 Fault Toaster | `specimens/synth/SYN-PHY-001-pm-uac/firmware-r2/main/app_main.c` | `7860f5dbb801b6d1ac76748e9ed2fb062ee98f5a3d7d773dd84b7fe4864ad99b` |
| R3 Arcing Toaster in the Bath | `specimens/synth/SYN-PHY-001-pm-uac/firmware-r3/main/app_main.c` | `a6f5491dcf0addf6ca87bac0350b117dab4463b30a0697a1b27dc96f9df073a3` |

Each port keeps the instrument's sample-generation algorithm, phase state, score, amplitude shaping and stereo balance. The transport-specific entrypoint became `trn01_rN_render`; initialization and reset became `trn01_rN_reset`. These resets are called when TRN-01 lifecycle generation changes, so callback inactivity is not used as a proxy for stop, suspend or reconnect. TRN-01 still owns UAC endpoints, callback scheduling, stereo frame boundaries, HID controls and post-render route/gain/mute. A synth profile emits the selected instrument on capture; its advertised playback endpoint remains available but the synth mode intentionally does not route host playback into the instrument.

Select a profile with `build.cmd syn-r1`, `syn-r2` or `syn-r3`, or the matching `CONFIG_TRN01_RENDER_SYN_RN` Kconfig default. The descriptor and USB profile remain TRN-01 UAC2 stereo PCM16/48 kHz full duplex. The default remains the existing built-in renderer.

The native renderer test passes one 20 ms block against two 10 ms blocks, deterministic lifecycle reset, partial-frame rejection and bounded non-silent output for each instrument. It does not measure ESP32-S3 execution time, confirm target builds, or qualify physical USB continuity. The new profiles have not been flashed. See [the qualification record](QUALIFICATION.md) and the pinned hosted build receipts after CI completes.
