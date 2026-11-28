#!/usr/bin/env python3
"""Check private ESP32-S3 espefuse dumps for the one authorized PHY bit change."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

DUMP_LINE = re.compile(r"^\s*(BLOCK\w+)\s+\([^)]*\)\s+\[\s*\d+\s*\]\s+dump:\s+([0-9a-fA-F ]+)\s*$")


def parse_dump(path: Path) -> dict[str, list[int]]:
    blocks: dict[str, list[int]] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = DUMP_LINE.match(line)
        if match:
            blocks[match.group(1)] = [int(word, 16) for word in match.group(2).split()]
    if not blocks:
        raise SystemExit(f"no eFuse blocks found in {path}")
    return blocks


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path, help="private pre-change espefuse dump")
    parser.add_argument("after", type=Path, help="private post-change espefuse dump")
    parser.add_argument("summary", type=Path, help="private post-change espefuse summary")
    parser.add_argument("output", type=Path, help="sanitized JSON receipt")
    args = parser.parse_args()

    before, after = parse_dump(args.before), parse_dump(args.after)
    if before.keys() != after.keys():
        raise SystemExit("eFuse block sets changed")
    changes = []
    for block in before:
        if len(before[block]) != len(after[block]):
            raise SystemExit(f"word count changed in {block}")
        for index, (old, new) in enumerate(zip(before[block], after[block])):
            mask = old ^ new
            if mask:
                changes.append((block, index, mask))

    expected = [("BLOCK0", 3, 1 << 25)]
    if changes != expected:
        raise SystemExit(f"unexpected eFuse delta: {changes!r}")
    summary = args.summary.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"USB_PHY_SEL \(BLOCK0\).*?internal PHY is assigned to USB OTG.*?\(0b1\)", summary, re.S):
        raise SystemExit("post-change eFuse summary does not show USB_PHY_SEL=1")

    receipt = {
        "specimen": "USB-DSP-PHYSICAL-001",
        "result": "PASS",
        "post_change_usb_phy_sel": 1,
        "changed_fields": ["USB_PHY_SEL"],
        "raw_delta": [{"block": "BLOCK0", "word_index": 3, "xor_mask": "0x02000000"}],
        "other_efuse_bits_changed": False,
        "private_raw_dumps": True,
    }
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
