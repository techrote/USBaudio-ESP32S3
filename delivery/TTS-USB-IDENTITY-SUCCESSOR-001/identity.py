#!/usr/bin/env python3
"""Pinned source overlay and compiled descriptor qualification; never flashes."""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import tempfile

ROWS = {
    "TTS-01-microvox": ("beb2ec2848fc8a38d6114e6a23272c74b08365f1", "1c70cb5a16952348113e2221f87f5000e7a3adad", 0x80B1, 0x80C1, 15310607513),
    "TTS-02-lpc-speak": ("beb2ec2848fc8a38d6114e6a23272c74b08365f1", "813c7891cb16490c71780ddb6a44a3247e1ebc01", 0x80B2, 0x80C2, 15310722092),
    "TTS-03-neurovox": ("b0502f2906abd6c74510d47e343c95e3d074ce97", "38e4ac40cbbff68ccb3e3481ba3521e84f199b8a", 0x80B3, 0x80C3, 15316805976),
    "TTS-04-polyglot": ("9c18ff8f18bda6f53c337afc8be6933c09f62b6d", "b0c559ec437defe0c8f0b2f85d38a1a181fcc878", 0x80B4, 0x80C4, 15316641474),
}
DESC = "support/tts-uac-cdc/usb_descriptors.c"
DESC_BLOB = "60721505ed22aad41473a838877dd4afa2a9bbd0"
CONFIG_SHA = "918b4a7d89575c4a1673396d743c60487177a1209163377ff772e4ab17695ec0"
PREFIX = bytes.fromhex("12010002ef0201403a30")
SUFFIX = bytes.fromhex("000101020301")
RESERVED = {0x8001, 0x8051, *range(0x80A1, 0x80A7), *range(0x80B1, 0x80B7), *range(0x80F5, 0x80FD)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def substitute(data, old, new):
    require(data.count(old) == 1, "missing or ambiguous source preimage")
    return data.replace(old, new, 1)


def device(pid):
    return PREFIX + pid.to_bytes(2, "little") + SUFFIX


def verify_device(data, pid):
    hits = [m.start() for m in re.finditer(re.escape(PREFIX) + b".." + re.escape(SUFFIX), data, re.S)]
    require(len(hits) == 1, "expected exactly one matching device descriptor family")
    offset = hits[0]
    require(data[offset:offset+18] == device(pid), "incorrect device descriptor/PID")
    return offset


def verify_configuration(data):
    hits = []
    for m in re.finditer(b"\x09\x02\xd3\x00\x04\x01\x00\x80\x32", data):
        offset = m.start()
        cfg = data[offset:offset+211]
        if len(cfg) == 211 and sha(cfg) == CONFIG_SHA:
            hits.append(offset)
    require(len(hits) == 1, "expected exactly one unchanged authenticated configuration")
    return hits[0]


def verify_ledger():
    pids = [row[3] for row in ROWS.values()]
    require(len(set(pids)) == 4 and not set(pids) & RESERVED, "allocation collision")
    require(set(range(0x80F5, 0x80FD)).issubset(RESERVED), "FX-05 through FX-12 repo-local reservations incomplete")


def prepare(root, specimen, out):
    pin, cmake_blob, old, new, artifact = ROWS[specimen]
    require(git(root, "rev-parse", "HEAD") == pin, "wrong source checkout")
    require(not git(root, "status", "--porcelain", "--untracked-files=all"), "source checkout not pristine")
    cmake = f"specimens/tts/{specimen}/firmware/main/CMakeLists.txt"
    edits = [
        (cmake, cmake_blob, f"set(TTS_PID 0x{old:04x})".encode(), f"set(TTS_PID 0x{new:04x})".encode()),
        (DESC, DESC_BLOB, b"#define TTS_USB_PID 0x80B1", b'#error "TTS_USB_PID must be supplied by the specimen"'),
    ]
    changes = []
    staged = []
    for path, expected, before, after in edits:
        original = (root / path).read_bytes()
        require(blob(original) == expected, f"unexpected original blob: {path}")
        corrected = substitute(original, before, after)
        staged.append((path, corrected))
        changes.append({"path": path, "before_blob": expected, "after_blob": blob(corrected), "after_sha256": sha(corrected)})
    # Validate both preimages before any mutation.
    for path, corrected in staged:
        (root / path).write_bytes(corrected)
    require(set(git(root, "diff", "--name-only").splitlines()) == {cmake, DESC}, "unexpected changed paths")
    git(root, "add", "--", cmake, DESC)
    tree = git(root, "write-tree")
    # Deterministic, locally materialized commit; candidate + pin + tree also identify it.
    import os
    env = dict(os.environ, GIT_AUTHOR_NAME="TTS identity overlay", GIT_AUTHOR_EMAIL="overlay@example.invalid",
               GIT_COMMITTER_NAME="TTS identity overlay", GIT_COMMITTER_EMAIL="overlay@example.invalid",
               GIT_AUTHOR_DATE="2026-11-30T00:00:00Z", GIT_COMMITTER_DATE="2026-11-30T00:00:00Z")
    commit = subprocess.check_output(["git", "-C", str(root), "commit-tree", tree, "-p", pin, "-m",
                                      f"TTS USB identity successor {specimen}"], env=env, text=True).strip()
    git(root, "checkout", "--detach", commit)
    require(not git(root, "status", "--porcelain", "--untracked-files=all"), "overlay checkout not clean")
    out.mkdir(parents=True, exist_ok=True)
    (out / "overlay.json").write_text(json.dumps({
        "specimen": specimen, "original_source": pin, "original_artifact": artifact,
        "overlay_commit_local": commit, "overlay_tree": tree, "changes": changes,
        "old_pid": f"{old:04X}", "new_pid": f"{new:04X}", "vid": "303A",
        "allocation_scope": "repository-local lab only; external permission not established",
        "physical": "NOT-RUN", "deployment": "HOLD"
    }, indent=2) + "\n", encoding="utf-8")


def audit(specimen, out):
    pin, _, old, new, artifact = ROWS[specimen]
    overlay = json.loads((out / "overlay.json").read_text())
    receipt = json.loads((out / f"{specimen}-target-receipt.json").read_text())
    require(overlay["original_source"] == pin and overlay["original_artifact"] == artifact, "overlay input mismatch")
    require(receipt["source_sha"] == overlay["overlay_commit_local"], "target source mismatch")
    require(receipt["specimen"] == specimen and receipt["target"] == "esp32s3" and receipt["no_psram"] is True, "target identity mismatch")
    files = receipt["flash_tuple"]
    require(len(files) == 3 and len({int(f["offset"], 0) for f in files}) == 3, "unexpected flash tuple")
    app = None
    for f in files:
        p = (out / f["artifact_path"]).resolve()
        require(p.is_relative_to(out.resolve()) and p.is_file(), "invalid flash member")
        data = p.read_bytes()
        require(len(data) == f["bytes"] and sha(data) == f["sha256"], "flash member hash mismatch")
        if int(f["offset"], 0) == 0x10000:
            app = data
    require(app is not None, "missing application image")
    off = verify_device(app, new)
    cfg = verify_configuration(app)
    (out / "identity-receipt.json").write_text(json.dumps({
        "result": "PASS", "specimen": specimen, "overlay": overlay,
        "application_sha256": sha(app), "device_offset": off, "device_hex": device(new).hex(),
        "configuration_offset": cfg, "configuration_length": 211, "configuration_sha256": CONFIG_SHA,
        "original_pid_absent": True, "physical_enumeration": "NOT-RUN", "deployment": "HOLD"
    }, indent=2) + "\n", encoding="utf-8")


def selftest():
    verify_ledger()
    count = 0
    def rejects(fn):
        nonlocal count
        try:
            fn()
        except ValueError:
            count += 1
        else:
            raise RuntimeError("negative control unexpectedly admitted")
    for _, _, old, new, _ in ROWS.values():
        require(verify_device(b"fixture" + device(new) + b"tail", new) == 7, "positive device control failed")
        count += 1
        rejects(lambda: verify_device(device(old), new))
        rejects(lambda: verify_device(device(new) + device(new), new))
        rejects(lambda: verify_device(device(new) + device(old), new))
        rejects(lambda: verify_device(device(new)[:-1], new))
    require(substitute(b"before", b"before", b"after") == b"after", "substitution failed")
    count += 1
    rejects(lambda: substitute(b"other", b"before", b"after"))
    rejects(lambda: substitute(b"beforebefore", b"before", b"after"))
    rejects(lambda: verify_configuration(b"\x09\x02\xd3\x00\x04\x01\x00\x80\x32" + bytes(202)))
    print(f"{count} identity/overlay regression controls PASS; synthetic fixtures, not firmware")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["prepare", "audit", "selftest"])
    p.add_argument("--specimen", choices=ROWS)
    p.add_argument("--root", type=pathlib.Path)
    p.add_argument("--out", type=pathlib.Path)
    a = p.parse_args()
    verify_ledger()
    if a.action == "selftest":
        selftest()
    else:
        require(a.specimen and a.out, "specimen and output required")
        if a.action == "prepare":
            require(a.root is not None, "source root required")
            prepare(a.root, a.specimen, a.out)
        else:
            audit(a.specimen, a.out)


if __name__ == "__main__":
    main()
