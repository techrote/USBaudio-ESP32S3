# Joined consistency and custody witness (Draft/HOLD)

Responds to Population's [handoff](https://github.com/techrote/USBaudio-ESP32S3/pull/39#issuecomment-7319727311). Additive; the earlier full-paired and multi-block receipts remain unchanged.

Use the Population `joined-evaluator-source/population` directory from exact commit `2af2c898b17511ae333b16fe5d8eb1783a4acb6c`, with the sibling Speech intake and custody files at `ffb4b8400d7a4036397e6fb92b6b067605ff41fc`. From this directory:

```text
python joined-consistency-custody.py <population-directory> ../TTS-CAPTURE-RECEIPT-001/validate.py wav_payload_witness.py
```

All four input blobs are checked before execution. Run in a fresh Python process with private scratch storage. The synthetic recorder sets recordingDisposition PASS for successful file production but preserves strict FAIL for adverse trace data. Clean and adverse fixtures each use 48 stereo frames, 6 packet observations, and distinct synthetic PCM for each speech identity. Historical counters are hard-coded from adjacent valid position intervals, not loss estimates. SILENT bytes are zeroed, except in the explicit mutation case. No hardware or actual owner observation is represented; synthetic labels and receipt fields exercise the schema.

Actual execution: Linux Python 3.13.5, 28/28 controls, 88 actual Python CLI entry-point invocations via runpy in one process. Two earlier subprocess attempts exceeded outer timeouts (20 s and 120 s); no complete result from them is claimed. This fixture does not use a real STATUS transcript and does not execute the binder, semantic or position-trust gates, which have separate historical paired evidence. It is not native Windows recorder execution, actual USB capture or physical acceptance. Independent review required. The two complementary counterexamples show why neither consistency nor custody alone is sufficient.

Physical, deployment, release HOLD; no changes to firmware or other lanes. Next: extend the existing valid-STATUS fixture with the same coherent recorder data, then clean-extracted replay and actual NAudio-output qualification.
