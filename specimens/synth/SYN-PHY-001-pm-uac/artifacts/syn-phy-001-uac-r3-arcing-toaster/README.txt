SYN-PHY-001 UAC capture-only instrument r3 — Arcing Toaster in the Bath

R3 is a deterministic 195 BPM industrial sound revision: four-on-the-floor
pitch-swept kicks, syncopated pickup kicks, distorted detuned saw bass, snare and
noise hats, electrical arcs, and an alarm that resolves a flat ninth through a
four-chord minor-key loop. The final mix uses hard clipping and six-bit amplitude
quantization. It retains the r1/r2 class-compliant USB Audio Class 2.0 capture-only
profile: stereo PCM16, 48 kHz, full-speed, with no host playback endpoint or MIDI.

This bundle contains the exact ESP-IDF 5.5.6 bootloader, partition table, application,
flash arguments and SHA-256 manifest. The source and effective configuration are in
specimens/synth/SYN-PHY-001-pm-uac/firmware-r3; dependencies are pinned there.

Profile: ESP32-S3, 4 MiB flash, USB Audio capture only, stereo PCM16 at 48 kHz.
USB product string: SYN-PHY-001 Arcing Toaster r3; USB descriptor version 3.0.
This firmware does not modify or inspect eFuses.

To install, first enter ROM download mode on the allocated board and positively
reidentify its newly enumerated COM port. Replace COMxx below with that port:

  python -m esptool --chip esp32s3 --port COMxx --baud 460800 --before no_reset --after hard_reset --no-stub write_flash --flash_mode dio --flash_freq 80m --flash_size 4MB --verify 0x0 bootloader/bootloader.bin 0x8000 partition_table/partition-table.bin 0x10000 syn_phy_001_arcing_toaster.bin

After it re-enumerates, use the ordinary Windows recording endpoint named
Microphone (Audio control) and capture 48 kHz stereo. The phrase begins when the
host opens the stream and repeats every four bars (about 4.92 seconds at 195 BPM).