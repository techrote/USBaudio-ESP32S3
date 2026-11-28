# TRN-01 descriptor evidence

**State:** `BUILD-REPRODUCED-ELF-SYMBOLS`; source commit `8bf823d8479631e30f43f8282ef289e06f68f7cf`. This is extracted from the built image's ELF symbols and has not been observed on the USB wire.

The canonical descriptor source is `firmware/main/usb_descriptors.c` plus the locally adapted `firmware/main/uac_descriptors.h`. This page describes the descriptor structure built into the ELF. It is not a USB bus capture and must not be reported as Windows-observed enumeration until that gate is run.

## Device and configuration

| Field | Value |
| --- | --- |
| VID:PID | `303A:8001` |
| USB BCD | `0x0200` |
| Device class | Miscellaneous / common / IAD |
| Configuration interfaces | 4 |
| Configuration max power | 100 mA |
| USB Audio function | UAC2 IAD over interfaces 0–2 |
| Vendor control | HID interface 3 |

## Interface and endpoint allocation

| Interface | Function | Alternate | Endpoints | Descriptor intent |
| ---: | --- | ---: | --- | --- |
| 0 | AudioControl | 0 | none | One 48 kHz clock source; playback feature unit supports master volume/mute. |
| 1 | Playback AudioStreaming | 0 | none | Zero bandwidth. |
| 1 | Playback AudioStreaming | 1 | OUT `0x01`, IN feedback `0x81` | Async host-to-device PCM16 stereo; explicit FIFO feedback. |
| 2 | Recording AudioStreaming | 0 | none | Zero bandwidth. |
| 2 | Recording AudioStreaming | 1 | IN `0x82` | Async device-to-host PCM16 stereo. |
| 3 | TRN-01 control/status HID | 0 | IN `0x83` | 10 ms polling, status input report, output command report via control transfer. |

Both audio Type-I format descriptors advertise 2 channels, 16-bit resolution in a 2-byte subslot, one discrete 48,000 Hz rate, and Front Left + Front Right channel positions. The speaker feature unit advertises only master-channel volume and mute because the pinned component callback has no channel argument. The microphone graph intentionally omits a Feature Unit: the component only services the speaker Feature Unit entity.

## Packet and buffer arithmetic

- At 48 kHz there are nominally 48 stereo sample frames per 1 ms USB frame.
- PCM16 stereo nominal endpoint payload: `48 × 2 × 2 = 192` bytes per USB frame in each direction.
- Descriptor maximum packet: one extra stereo sample frame for cadence/tolerance, `192 + 4 = 196` bytes per endpoint per USB frame.
- Explicit feedback endpoint: 4-byte full-speed feedback payload.
- Component intervals are configured to 10 ms initially. It allocates playback OUT software FIFO `196 × (10 + 1) = 2,156` bytes and recording IN software FIFO `196 × (2×10 + 2) = 4,312` bytes. These capacities and the app's separate 3,840-byte identity ring are allocated bytes, not measured occupied depth or end-to-end latency.
- Nominal PCM traffic is `192,000 bytes/s` each way, or `3.072 Mbit/s` aggregate payload before USB overhead. The 196-byte endpoint maximum does not mean every packet carries 196 bytes.

## Exact compiled bytes

`evidence/extract-descriptors.py` extracts the `desc_device`, `desc_configuration`, and `hid_report_desc` symbols from the ELF and validates descriptor lengths, interface count, alternate settings and endpoint payload declarations. The resulting [descriptor-evidence.json](descriptor-evidence.json) includes exact hexadecimal bytes, ELF and app-image SHA-256 values, and firmware source identity. The device descriptor advertises VID:PID `303A:8001`; the configuration is 261 bytes across four interfaces, with a 93-byte AudioControl descriptor set. `onWireCapture` remains null because the firmware has not been flashed or enumerated.
