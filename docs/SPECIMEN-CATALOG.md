# Specimen catalogue

Status at programme creation (2026-11-28): **0 implemented specimens, 0 built firmware, 0 physically qualified USB audio specimens.**

The [lane map](EXPERIMENTAL-LANES.md#lane-map-and-initial-population) lists 48 proposed candidate briefs. They are an exploration pool, not delivered artifacts or a commitment to implement every variant. Each starts PROPOSED. Actual implementation entries should be added below with immutable source/build/evidence links and independent gate status. Use separate records for revisions and competing variants, not a canonical runtime.

| ID | Lane / purpose | Source/PR | Target / USB profile | Build | Host | Physical | Notes / evidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DSP-03 / RAG-S3-ACCEL-001 | Isolated kernels and S3 backends | [PR #20](https://github.com/techrote/USBaudio-ESP32S3/pull/20) | ESP32-S3 benchmark; no USB audio | Initial dot build PASS; expanded CI pending | 46/46 ×4 at d989aeb; analytic oracle executed | NOT-RUN | [Specimen](../specimens/dsp/DSP-03-rag-s3-accel-001/README.md), [RAG](rag/S3-ACCELERATION-001.md) |

One implemented research specimen is proposed in Draft/HOLD; not a qualified USB audio device. Keep failed, superseded and inconclusive candidates discoverable. Do not count a plan, issue, simulation or untested source as an owner-qualified specimen. See [delivery contract](SPECIMEN-CONTRACT.md) for status semantics.

## USB-FX-POPULATION-001 — implemented population, Draft/HOLD

[PR #27](https://github.com/techrote/USBaudio-ESP32S3/pull/27) delivers six independent firmware/source directories. The [campaign index](../research/usb-fx-population-001/README.md) describes reproduction and the gated owner-delivery artifact. Exact native/build SHA identities, source hashes, workflow run and application SHA-256 values are in the generated `delivery.json`, target/native receipts and PR closure record. Build success is distinct from physical streaming.

| ID | Purpose / source | Native algorithm suite | Target / descriptor / linkage gates | Physical USB | Useful presets |
|---|---|---|---|---|---|
| FX-05 | [Stereo feedback delay](../specimens/fx/FX-05-stereo-delay/README.md) | 26/26 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Stereo echo, slapback, evolving cross echo |
| FX-06 | [Orbit modulation](../specimens/fx/FX-06-orbit-modulation/README.md) | 27/27 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Chorus, flanger, vibrato |
| FX-07 | [ADAA saturation](../specimens/fx/FX-07-adaa-saturator/README.md) | 24/24 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Warm oxide, split reed, broken diode |
| FX-08 | [Resonant filtering](../specimens/fx/FX-08-resonant-filter/README.md) | 26/26 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Velvet wah, vowel orbit, resonant scissors |
| FX-09 | [FDN reverb](../specimens/fx/FX-09-fdn-reverb/README.md) | 23/23 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Short room, wide hall, glass orbit |
| FX-10 | [Granular cloud](../specimens/fx/FX-10-granular-cloud/README.md) | 37/37 local PASS; hosted receipts per source | Required by delivery CI | NOT-RUN | Pitch cloud, reverse mist, captured freeze |

All target profiles are ESP32-S3, UAC2 48 kHz stereo PCM16 duplex, internal RAM, no radio/external hardware. Product/PID/serial distinguish each specimen from TRN-01. Provisional transport lineage is pinned to `4e0243e9d71bffa20da7dbcd53b32a2b3d1bc073`; local integration differences and the rejected initial linkage build are documented. This does not promote the transport or certify Windows/USB behavior. Existing FX-01 through FX-04 briefs are unchanged. Refer to the [scoped RAG note](rag/FX-POPULATION-001.md) and [negative results](../research/usb-fx-population-001/NEGATIVE-RESULTS.md) when comparing candidates.
