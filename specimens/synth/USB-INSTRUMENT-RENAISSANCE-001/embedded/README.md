# Selected embedded graph — build-only, no USB identity

Phase Garden plus FX-08 and FX-07, compiled from original mainline source, with
generation-fenced 48 kHz stereo PCM16 synthesis/input, fixed two-stage chain,
exact input-only bypass, bounded blocks and no allocations in processing.
This is an opt-in single-owner component, not an imposed shared runtime.
The diagnostic app runs a finite target-render/timing campaign only if
explicitly installed later. It does not initialize USB, I2S, radio or PSRAM.

Pinned ESP-IDF 5.5.6, source commit 880a203ae603d08a94d06aa01e0d6761958e5e9e.
Run idf.py -C embedded -B build-embedded set-target esp32s3 then build
in the pinned environment. Never flash or access serial ports automatically.
The target build is not a USB firmware profile or a physical timing receipt.

For an actual capture-only UAC2/MIDI successor, coordinate the application
adapter with #56 (generation-correct transport) and the sibling programme,
then obtain a noncolliding repository-local VID/PID assignment before
compiling and qualifying descriptors. Duplex live input requires a separate
compatible transport path from #23; it is not claimed by the capture-only
adapter. No shared USB or existing device assignments changed.
