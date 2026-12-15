# Copyright (c) Meta Platforms, Inc. and affiliates.
#
# This source code is licensed under the MIT license found in the
# LICENSE file in the root directory of this source tree.

"""Verify the reader tree and analyze the recorded observations."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from collections.abc import Iterator
from contextlib import contextmanager, ExitStack
from pathlib import Path
from typing import Any, NoReturn

OBSERVATIONS = "observations.json"
REFERENCE = "reference.json"
MANIFEST = "TREE.json"
WORKFLOW = ".github/workflows/reader.yml"
FILES = (
    WORKFLOW,
    "CODE_OF_CONDUCT.md",
    "CONTRIBUTING.md",
    "DATA.md",
    "LICENSE",
    "README.md",
    OBSERVATIONS,
    REFERENCE,
    "replay.py",
    "test_replay.py",
)
MAX_BYTES = 65536
POSITIONS = ("1", "2", "3", "4")


def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def reject_constant(_value: str) -> NoReturn:
    raise ValueError("unsupported JSON constant")


def decode(data: bytes) -> Any:
    return json.loads(data, object_pairs_hook=unique, parse_constant=reject_constant)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@contextmanager
def directory(name: str, parent: int | None = None) -> Iterator[int]:
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def regular(parent: int, name: str) -> bytes:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(fd)
        if (
            not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o644
            or before.st_nlink != 1
            or not 0 < before.st_size <= MAX_BYTES
        ):
            raise ValueError(f"invalid regular file, mode, link count or size: {name}")
        data = stream.read(MAX_BYTES + 1)
        if (
            len(data) != before.st_size
            or os.fstat(fd).st_ctime_ns != before.st_ctime_ns
        ):
            raise ValueError(f"file changed during read: {name}")
    return data


def document(value: object, fields: set[str]) -> dict[str, Any]:
    if (
        not isinstance(value, dict)
        or set(value) != fields | {"schema"}
        or type(value["schema"]) is not int
        or value["schema"] != 1
    ):
        raise ValueError("invalid document schema")
    return value


def parse_manifest(blob: bytes) -> dict[str, tuple[int, str]]:
    rows = document(decode(blob), {"files"})["files"]
    if not isinstance(rows, list):
        raise ValueError("invalid manifest rows")
    files: dict[str, tuple[int, str]] = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"path", "bytes", "sha256"}:
            raise ValueError("invalid manifest row")
        name, size, digest = row["path"], row["bytes"], row["sha256"]
        if (
            not isinstance(name, str)
            or name not in FILES
            or name in files
            or type(size) is not int
            or not 0 < size <= MAX_BYTES
            or not isinstance(digest, str)
            or re.fullmatch("[a-f0-9]{64}", digest) is None
        ):
            raise ValueError("invalid or duplicate manifest member")
        files[name] = (size, digest)
    if list(files) != sorted(FILES):
        raise ValueError("manifest membership or order differs")
    return files


def snapshot(root: Path, pin: str) -> tuple[bytes, dict[str, bytes]]:
    if ".." in root.parts:
        raise ValueError("parent traversal in reader path")
    root = root.absolute()
    with ExitStack() as stack:
        fd = stack.enter_context(directory(root.anchor))
        for part in root.parts[1:]:
            fd = stack.enter_context(directory(part, fd))
        manifest = regular(fd, MANIFEST)
        if sha256(manifest) != pin:
            raise ValueError("reader differs from the trusted manifest pin")
        expected = parse_manifest(manifest)
        flat = set(expected) - {WORKFLOW}
        if set(os.listdir(fd)) != flat | {MANIFEST, ".github"}:
            raise ValueError("reader has missing or undeclared files or directories")
        gh = stack.enter_context(directory(".github", fd))
        if set(os.listdir(gh)) != {"workflows"}:
            raise ValueError("unexpected workflow directory contents")
        wf = stack.enter_context(directory("workflows", gh))
        if set(os.listdir(wf)) != {"reader.yml"}:
            raise ValueError("unexpected workflow membership")
        files = {name: regular(fd, name) for name in sorted(flat)}
        files[WORKFLOW] = regular(wf, "reader.yml")
        for name, data in files.items():
            if (len(data), sha256(data)) != expected[name]:
                raise ValueError(f"manifest mismatch: {name}")
        return manifest, files


def rows(value: object) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != set(POSITIONS):
        raise ValueError("incorrect recorded population")
    return value


def run(root: Path, pin: str, action: str) -> dict[str, object]:
    _, files = snapshot(root, pin)
    result: dict[str, object] = {"manifest_sha256": pin, "files": len(files) + 1}
    if action == "replay":
        result["metrics"] = analyze(files[OBSERVATIONS], files[REFERENCE])
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "replay"))
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    try:
        result = run(
            Path(__file__).absolute().parent, args.manifest_sha256, args.action
        )
    except (OSError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


def analyze(observations: bytes, reference: bytes) -> dict[str, object]:
    seen = rows(document(decode(observations), {"rows"})["rows"])
    present = rows(document(decode(reference), {"present"})["present"])
    for key in POSITIONS:
        flags = seen[key]
        if (
            not isinstance(flags, list)
            or len(flags) != 2
            or any(type(v) is not bool for v in flags)
            or type(present[key]) is not bool
        ):
            raise ValueError("invalid presence or observation flag")
    total = len(seen)
    positives = sum(present.values())
    metrics: dict[str, object] = {
        "cases_per_view": total,
        "reference_present": positives,
        "reference_absent": total - positives,
    }
    for index, view in enumerate(("narrower_view", "broader_view")):
        pairs = [(present[key], seen[key][index]) for key in POSITIONS]
        metrics[view] = {
            "true_positive": sum(actual and reported for actual, reported in pairs),
            "false_negative": sum(
                actual and not reported for actual, reported in pairs
            ),
            "false_positive": sum(
                not actual and reported for actual, reported in pairs
            ),
            "true_negative": sum(
                not actual and not reported for actual, reported in pairs
            ),
            "agreement": sum(actual == reported for actual, reported in pairs),
        }
    return metrics


if __name__ == "__main__":
    raise SystemExit(main())
