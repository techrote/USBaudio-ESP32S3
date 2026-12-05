#!/usr/bin/env python3
"""Check UTL-01 overlay idempotence and reject marker-only tampering."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from apply_uac_lifecycle_patch import apply


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component-dir", required=True, type=Path)
    args = parser.parse_args()
    result = apply(args.component_dir)
    if not result["already_applied"]:
        raise SystemExit("overlay was not already applied by the target build")

    with tempfile.TemporaryDirectory(prefix="utl01-overlay-check-") as temporary:
        copy = Path(temporary) / "component"
        shutil.copytree(args.component_dir, copy)
        source = copy / "usb_device_uac.c"
        content = source.read_bytes()
        invocation = b"        s_uac_device->user_cfg.set_interface_cb(itf, alt, s_uac_device->user_cfg.cb_ctx);\n"
        if content.count(invocation) != 1:
            raise SystemExit("expected exactly one lifecycle callback invocation to mutate")
        source.write_bytes(content.replace(invocation, b"", 1))
        try:
            apply(copy)
        except ValueError as error:
            rejection = str(error)
        else:
            raise SystemExit("marker-only altered component was incorrectly accepted")

    print(json.dumps({
        "schema": "utl01-lifecycle-overlay-check-1",
        "verdict": "PASS",
        "idempotent_postimage": True,
        "marker_only_tamper_rejected": True,
        "rejection": rejection,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
