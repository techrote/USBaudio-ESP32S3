#!/usr/bin/env python3
"""Check local Markdown links in the UTL-01 documentation touch set."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = [
    ROOT / "README.md",
    ROOT / "docs/UTL01-CHECKPOINT-20261205.md",
    ROOT / "evidence/UTL-01/README.md",
    ROOT / "specimens/utilities/UTL-01-sequence-signal/host/native_wasapi_renderer/README.md",
    ROOT / "specimens/utilities/UTL-01-sequence-signal/README.md",
    ROOT / "docs/rag/UTL-01-SEQUENCE-SIGNAL.md",
    ROOT / "docs/rag/README.md",
    ROOT / "docs/SPECIMEN-CATALOG.md",
]
LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def main() -> int:
    failures: list[str] = []
    checked = 0
    archive_manifest = ROOT / "evidence/UTL-01/physical/wav-evidence-archive-20261205.json"
    archive = json.loads(archive_manifest.read_text(encoding="utf-8"))
    archived_files = {entry["path"] for entry in archive["files"]}
    archived_links = 0
    for document in DOCS:
        if not document.is_file():
            failures.append(f"missing document: {document.relative_to(ROOT)}")
            continue
        for target in LINK.findall(document.read_text(encoding="utf-8")):
            target = target.strip().split("#", 1)[0]
            if not target or "://" in target or target.startswith("mailto:"):
                continue
            checked += 1
            destination = (document.parent / target).resolve()
            if not destination.exists():
                try:
                    relative = destination.relative_to(ROOT).as_posix()
                except ValueError:
                    relative = ""
                if relative in archived_files and archive["release"].get("uploaded"):
                    archived_links += 1
                else:
                    failures.append(f"{document.relative_to(ROOT)} -> {target}")
    receipt = {
        "schema": "utl01-doc-link-audit-1",
        "verdict": "FAIL" if failures else "PASS",
        "documents": [str(path.relative_to(ROOT)) for path in DOCS],
        "relative_links_checked": checked,
        "links_resolved_through_archive_manifest": archived_links,
        "missing_links": failures,
    }
    print(json.dumps(receipt, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
