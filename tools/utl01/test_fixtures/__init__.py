"""Exact, offline UAC component fixtures for the UTL-01 overlay tests."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path


FIXTURE_ROOT = Path(__file__).resolve().parent / "uac_device_uac"
COMPONENT_COMMIT = "58c2f852125cb1606c2137fc9b697efc3ce1c3d0"
COMPONENT_VERSION = "1.3.2"

# These hashes are intentionally pinned in code as well as recorded in
# provenance.json. A changed fixture cannot bless itself by editing metadata.
UPSTREAM_PRISTINE_SHA256 = {
    "usb_device_uac.c": "a74ec3ce51c92e668d4f24a22cce7d8e11446cc83554a79078c0f0b05c00ac52",
    "include/usb_device_uac.h": "823e7004083bbeda2605dd35d82f5093fdd59181f3b317b9c1e2c86b967171c4",
}
FIXTURE_SHA256 = {
    "idf_component.yml": "1c4a778eac80b01e1521a47a9141386cd394907885386093bc47cd4ad8613aea",
    "usb_device_uac.c": "6babfbef957acce67c930502d43accda20c3f2df3e87c2851aa29275da622ab6",
    "include/usb_device_uac.h": "2a0d6322a3da8f9ea36dfef8a53a4972b9b652f28f858d3f180e77e6c49e90eb",
    "license.txt": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
}
PROVENANCE_SCHEMA = "utl01-pinned-espressif-uac-fixture-1"


def _normalized(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(_normalized(data)).hexdigest()


def _read_verified(fixture_root: Path, relative_path: str) -> bytes:
    expected = FIXTURE_SHA256[relative_path]
    path = fixture_root / relative_path
    try:
        content = path.read_bytes()
    except OSError as error:
        raise ValueError(f"pinned UAC fixture file is missing or unreadable: {relative_path}") from error
    actual = _sha256(content)
    if actual != expected:
        raise ValueError(
            f"pinned UAC fixture sha256 mismatch for {relative_path}: "
            f"expected {expected}, found {actual}"
        )
    return _normalized(content)


def _validate_provenance(fixture_root: Path) -> None:
    metadata_path = fixture_root / "provenance.json"
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("pinned UAC fixture provenance is missing or invalid") from error

    if metadata.get("schema") != PROVENANCE_SCHEMA:
        raise ValueError("pinned UAC fixture provenance schema does not match")
    upstream = metadata.get("upstream", {})
    if (upstream.get("commit") != COMPONENT_COMMIT
            or upstream.get("version") != COMPONENT_VERSION
            or upstream.get("path") != "components/usb/usb_device_uac"):
        raise ValueError("pinned UAC fixture provenance does not identify the expected Espressif source")
    if upstream.get("pristine_sha256") != UPSTREAM_PRISTINE_SHA256:
        raise ValueError("pinned UAC fixture provenance has unexpected upstream source hashes")
    if metadata.get("fixture_sha256") != FIXTURE_SHA256:
        raise ValueError("pinned UAC fixture provenance has unexpected fixture hashes")


def copy_verified_component(destination: Path, fixture_root: Path = FIXTURE_ROOT) -> Path:
    """Copy the exact pinned lifecycle preimage into an isolated test directory."""
    fixture_root = Path(fixture_root)
    _validate_provenance(fixture_root)
    contents = {
        relative_path: _read_verified(fixture_root, relative_path)
        for relative_path in FIXTURE_SHA256
    }

    manifest = contents["idf_component.yml"].decode("utf-8")
    if (not re.search(r"(?m)^version:\s*1\.3\.2\s*$", manifest)
            or COMPONENT_COMMIT not in manifest):
        raise ValueError("pinned UAC fixture manifest does not identify UAC 1.3.2 at the expected commit")

    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for relative_path, content in contents.items():
        target = destination / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return destination


__all__ = ["FIXTURE_ROOT", "copy_verified_component"]
