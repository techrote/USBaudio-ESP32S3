# TTS-03 NEUROVOX physical handover — Draft/HOLD

The current candidate VID/PID is `303A:80C3`. PID `80C3` is a repository-local provisional lab identity, not an external USB allocation or release authorization. The exact-head target receipt must validate the compiled application device descriptor and authenticated 211-byte UAC2+CDC configuration descriptor. The historical `80B3` build is superseded and must not be used for this candidate.

**Physical qualification: NOT-RUN.** No board enumeration, USB capture, target timing, listening assessment or physical speech acceptance is claimed. This handover does not authorize flashing or other device changes.

Before any separately authorized physical campaign, identify and record the intended board and current port read-only; bind all work to the exact PR #35 source SHA and its target receipt; verify the offset-addressed flash tuple and artifact hashes; then record USB interfaces, CDC control behavior, USB-captured speech, timing and listening results as physical evidence. Keep external identity rights separate from the repository-local provisional PID.
