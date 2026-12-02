## JOINT-COMMISSIONING-PREP-001 — Draft/HOLD

Staging only, not a new evaluator archive. Based on exact #42 09cd5084288240b6d7f3a1cf3109ccc4c14dec3c. Claim #42 comment 7339740992. Keep 003 frozen; bundle this functionality only in a finite successor after qualified Speech handoff. Copies of controller and matched generator are exact Git blobs from beb2ec28 and 083fc0a4 respectively. No firmware changes.

From this directory, with the exact conditioned Speech donor and an absent staging directory, run:

    python matched.py TTS-conditioned-evaluator-001-HOLD.zip matched.html
    python stage.py TTS-conditioned-evaluator-001-HOLD.zip matched.html tts_serial.py requirements.txt staged

The output is four additive files for the speech subtree. In a new distribution only, incorporate them under speech/, link the comparison and physical guide from the root gallery/start guide, and include them in the new manifests. Regenerate the page, pins and guide against any changed donor before use; do not overlay the old files onto a corrected POLYGLOT distribution. No stale receipt validator included; correction requested from Speech at #39 comment 7339756358.

Local actual donor staging PASS; stage.py executed at Git blob 1ce07022d9420e03250f25a7e1c022db49c70776, SHA256 ce0b4ed3c48de5b7ded4917d2572a2dc0ccf61241b25cc8e16e664e4b767f5fe. Controller and dependency exact Git blob check, matched page exact SHA256, 12 packaged flash file identity checks; generated guide SHA256 ab4763cf216db1e91d29efc6438a0084233a8fb269bac41ff3f4579b73ea1f34. Five negative cases refused: wrong donor, page, controller, dependency, existing destination. Python pyserial unavailable locally; no CDC execution, browser playback, Windows successor or physical claim. No new hosted CI or archive required for this staging step. Existing #42 native Windows and independent distribution evidence apply to 003 only. All deployment, physical, release and merge HOLD.
