# Windows compact evaluator 001 — returned evidence adjudication (Draft/HOLD)

2026-12-02. Population lane only. Original [Windows run 46771258230](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46771258230) remains **FAIL** at the full Speech JSON equality check. Its final extraction recheck and evidence upload succeeded. Speech handoff #38 comment 7329802494 confirmed the runtime metadata discrepancy. No hosted rerun, firmware or historical workflow changes.

Obtain the original compact companion (SHA256 eb336c0b93876afdba08a0952797bb2b8fd151bab49b24728eb37d86773bfc1b) and [actual returned artifact 15551527526](https://github.com/techrote/USBaudio-ESP32S3/actions/runs/46771258230/artifacts/15551527526). Run:

    python adjudicate.py USBaudio-Windows-evaluator-001-HOLD.zip github-actions-artifact-15551527526.zip

The actual executed receipt is in receipt.json. This checks pinned archive hashes, exact manifests/inventories, all Windows rebuilt payload bytes by digest, unchanged extraction receipt, native self-check equality, all replay log digests and step identities, and exact Speech semantics. The only permitted difference is the two top-level runtime version strings, both retained and bound to the actual runtime inventory. All 48 ordered control records and all other fields must match with strict JSON type fidelity. This is retrospective evidence consistency, not a new Windows execution or independent acceptance.

For a future Windows workflow successor, import compare_speech and read_json from this exact helper instead of the old full JSON equality assertion; pass actual and reference receipts plus the separately captured Python and Node version strings. Do not edit the frozen workflow or rerun it solely for this difference. Regression probes executed against the real returned records: missing, wrong and malformed runtime; missing or failing control; changed counter; integer-to-float coercion; wrong helper blob; physical promotion; extra field; reversed controls; duplicate JSON key; NaN. All 13 refused. The actual archived pair passed.

The original gallery is not included. Independent acceptance, physical enumeration/streaming, deployment, release and merge remain HOLD. Next actionable delivery: recover the exact original 423,395,180-byte gallery (SHA256 536a9952b7c37813bca82861b1429a6a5f44515d47f55b6a3a836b246a964955) or a separately pinned reproducible source collection without relabeling it; keep the compact companion unchanged.
