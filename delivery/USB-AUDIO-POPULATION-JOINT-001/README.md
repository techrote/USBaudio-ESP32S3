# USB-AUDIO-POPULATION-JOINT-001 — Draft/HOLD

Evidence-only successor of #38 at a2a1e172adaf7cc57eb27d408bbe761743f9bc58; consumes the immutable #39 handoff at 749df2948312c275be0d911df18d62a3a3a61b3e (see #38 comment 7278868249). No new source integration or promotion. No CI dispatch.

Local owner archive USBaudio-joint-HOLD.zip, 423395180 bytes, SHA256 536a9952b7c37813bca82861b1429a6a5f44515d47f55b6a3a836b246a964955; 1585 files, 22 exact compiled USB identities, 253 original WAVs and 253 quiet previews. See #38 comment 7280166536 for input pins and reproduction script hashes. ZIP and reconstruction scripts supplied as conversation attachments, not new Actions artifacts.

Extract to a short path such as C:\\USBJ; keep the preflight script OUTSIDE the extracted directory. Run `py -3 preflight.py C:\\USBJ` using Python 3.9+. Open index.html only after integrity preflight succeeds. Begin with low system volume. No device action; no driver install, flash, reset or deployment. Originals may be loud. Do not treat offline audition as physical USB evidence.

Actual Linux preflight on complete extracted package: 1585 files PASS. Synthetic fixture: 1 positive, 14 negative cases PASS (unsafe Windows and traversal paths, case collisions, file/directory collision, manifest collision, payload mutation, extra/missing files, manifest mutation and symlink). Preflight uses a pinned manifest digest and exact file set. Windows execution NOT-RUN. Independent software admission, external VID/PID allocation, physical streaming/timing, install and release remain HOLD.
