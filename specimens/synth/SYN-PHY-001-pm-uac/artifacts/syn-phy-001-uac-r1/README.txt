SYN-PHY-001 UAC capture-only image r1

This folder contains the physically flashed application image and its exact
IDF bootloader, partition table, and flash_args from one ESP-IDF 5.5.6 build.
See artifact-manifest.json for file lengths and SHA-256 hashes.

Intended profile: ESP32-S3 SuperMini with the documented 4 MiB flash and
USB_PHY_SEL already assigned to USB-OTG. The dedicated test board's one-time
USB PHY eFuse change is recorded separately; this bundle does not write eFuses.
Do not treat it as a generic image for arbitrary boards.

From this folder, after confirming the intended ESP32-S3 has entered its ROM
download port and rechecking its identity, use the ESP-IDF Python environment:

  python -m esptool --chip esp32s3 --port COMxx --baud 460800 --before no_reset --after hard_reset --no-stub write_flash --flash_mode dio --flash_freq 80m --flash_size 4MB --verify 0x0 bootloader/bootloader.bin 0x8000 partition_table/partition-table.bin 0x10000 syn_phy_001_capture.bin

Replace COMxx with the newly enumerated port. USB Audio operation replaces the
old Serial/JTAG presentation. BOOT/RESET ROM recovery was physically verified
on this specimen on 2026-11-28 after USB_PHY_SEL was set for USB-OTG. The
bootloader, partition table, and application writes each passed read-back hash
verification. The tool reported a serial-port error during its final automatic
watchdog reset as USB re-enumerated; the Windows UAC recording endpoint then
returned and a fresh five-second capture passed basic audio checks. If the
port disappears after verified writes, check for the UAC endpoint before
repeating the flash. Restoring the private original image remains untested and
does not reverse the one-time USB PHY eFuse selection.
