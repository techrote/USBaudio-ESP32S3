# TTS matched audition — Draft/HOLD

Evidence-only successor to #39, frozen source 749df2948312c275be0d911df18d62a3a3a61b3e. No firmware edits. Input is the prior worker-delivered TTS-corrected-HOLD.zip (SHA256 17c330d2b4bb92c768b234131be7769d2ee5ec9d6e33d3b07c707ac12ddb3994), not a new hosted artifact. This generator intentionally requires that exact input.

Run with standard Python 3:
    python matched.py TTS-corrected-HOLD.zip TTS-matched-HOLD.zip
    python test_matched.py TTS-corrected-HOLD.zip TTS-matched-HOLD.zip

Extract the new ZIP and open index.html with low system volume. Fixed 1/8 amplitude; no loudness normalization or autoplay. Original recordings remain in the frozen input. 17 shared stimuli, 4 primary engine columns plus 3 NEUROVOX research controls (small, static, randomized). Exact comparative_corpus.json Git blob 6148846e3682acaea86df306d147e44e06832924 read at #30/#35/#36 qualified pins; NEUROVOX and POLYGLOT native qualify.py read at respective pins confirms same corpus and controls. Same stimulus does not guarantee identical phoneme mapping or duration. This is not a blinded human test or an intelligibility result.

Author local test receipt retained. ZIP hash can vary by compression library versions; member digests and receipt are authoritative for member equality. No browser playback, physical USB tests, deployment, external VID/PID allocation rights or release qualified. No flash tooling. See #39 for original build and collision correction evidence.
