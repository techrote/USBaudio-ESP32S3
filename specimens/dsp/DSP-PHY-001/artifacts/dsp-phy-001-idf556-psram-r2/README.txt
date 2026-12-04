DSP-PHY-001 target benchmark image r2

This is the executable image that produced the physical target receipt
../../evidence/physical-dsp-r2.raw.log. It includes the IDF 5.5.6 bootloader,
partition table, and application. The app was built at 240 MHz for the
identified ESP32-S3 with 4 MiB XMC flash and 2 MiB AP_3v3 quad PSRAM.

Application SHA-256:
  93dd435dfd46ce6509e08d7ccb2302b3ac622000ac29732e8f1f485c2bd97c89

Debug/review outputs from the same physical build:
  debug/dsp_phy_001.elf
  debug/dsp_phy_001.map

From this folder, after identifying the intended ESP32-S3 ROM download port:

  python -m esptool --chip esp32s3 --port COMxx write_flash --flash_mode dio --flash_freq 80m --flash_size 4MB 0x0 bootloader/bootloader.bin 0x8000 partition_table/partition-table.bin 0x10000 dsp_phy_001.bin

This is a benchmark/console image, not an audio instrument. It does not write
eFuses. The physical result was captured before USB_PHY_SEL was switched to
USB-OTG for SYN-PHY-001.
