# FX-12 firmware build

This independent ESP-IDF project builds the FX-12 UAC2 stereo duplex
application. It pins ESP-IDF 5.5.6, `usb_device_uac` 1.3.2 and TinyUSB
`0.19.0~3`. `dependencies.lock` records the resolved component hashes.

On Windows, use an ESP-IDF 5.5.6 environment and run `build.cmd`. On Linux or
macOS, export the exact IDF checkout and run `./build.sh`. The scripts build but
never flash. The default preset is 0; set `FX_PRESET=1` or `FX_PRESET=2` before
running the shell script, or pass `-DFX_DEFAULT_PRESET=1` / `2` directly to
`idf.py`.

The compiled application uses USB VID/PID `303A:80FC` as a repo-local
provisional identity, one UAC2 48 kHz stereo PCM16 playback/capture function,
and a small optional vendor HID control/status interface. No USB Serial/JTAG
console is assumed while the audio function owns the S3 native USB PHY; logs use
UART0. A successful build is not physical USB qualification.
