SYN-PHY-001 UAC capture-only instrument r2 — Fault Toaster

This independent r2 firmware keeps the r1 class-compliant stereo capture endpoint
(USB Audio Class 2.0, 48 kHz, PCM16) and replaces the sustained phase-modulation
chord with a deterministic plucked minor-key sequence, quiet bass drone, resolving
error chirps, metallic partials, and brief quantized glitch bursts. It starts playing
when a host opens the ordinary Windows recording endpoint; no MIDI or custom driver
is required.

The bundle contains the exact ESP-IDF 5.5.6 bootloader, partition table, application,
flash arguments, and SHA-256 manifest. The source and exact resolved configuration
are in specimens/synth/SYN-PHY-001-pm-uac/firmware-r2. The build uses the pinned
ESP-IDF components in dependencies.lock; sdkconfig.reference records the generated
configuration used for this image.

Profile: ESP32-S3, 4 MiB flash, USB Audio capture only, stereo PCM16 at 48 kHz.
USB product string: SYN-PHY-001 Fault Toaster r2; USB descriptor version 2.0.
The profile assumes the board's existing USB_PHY_SEL configuration for USB-OTG;
this firmware does not change or inspect eFuses.

Physical status (2026-11-28): the allocated ESP32-S3 was identified in ROM mode,
read-only chip and flash identification matched the recorded 4 MiB XMC specimen,
and all three r2 images passed esptool read-back hash verification. Windows
re-enumerated the USB Audio capture endpoint. One 16-second capture, three two-
second restart trials and a five-minute shared-mode recording completed without a
WASAPI recorder error. Dropout-free continuity remains INCONCLUSIVE because the
host receipt has no device-side discontinuity counter. See the sanitized physical
receipt, sample WAV, sustained FLAC and analysis in ../../evidence/ relative to this
artifact directory. The five-minute FLAC decodes bit-exactly to the raw WAV PCM.
Exclusive WASAPI capture and USB MIDI were NOT-RUN.

To flash from this directory after the allocated board is in its ROM download port
and positively reidentified, replace COMxx with that newly enumerated port:

  python -m esptool --chip esp32s3 --port COMxx --baud 460800 --before no_reset --after hard_reset --no-stub write_flash --flash_mode dio --flash_freq 80m --flash_size 4MB --verify 0x0 bootloader/bootloader.bin 0x8000 partition_table/partition-table.bin 0x10000 syn_phy_001_fault_toaster.bin

If the application is currently running, enter ROM download mode by holding BOOT,
tapping RESET, releasing RESET, then releasing BOOT. USB Audio replaces the previous
Serial/JTAG presentation. After flashing, select **Microphone (Audio control)** in
Audacity or another ordinary Windows recorder. Press Record; the autonomous sequence
repeats every eight seconds. Record at least 16 seconds for two full loops.
