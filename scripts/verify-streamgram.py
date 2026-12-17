#!/usr/bin/env python3
"""Verify the built app actually contains the pinned offline runtime."""
import hashlib
import json
from pathlib import Path
import plistlib
import subprocess
import sys


def verify(app):
    resources = app / "StreamGram"
    integrity = json.loads((resources / "integrity.json").read_text())
    actual = {str(p.relative_to(resources)) for p in resources.rglob("*") if p.is_file()}
    if actual != set(integrity) | {"integrity.json"}:
        raise ValueError("Bundled files differ from the prepared resource manifest")
    for name, expected in integrity.items():
        file = resources / name
        if file.is_symlink() or not file.resolve().is_relative_to(resources.resolve()):
            raise ValueError(f"Unsafe bundled resource: {name}")
        with file.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                raise ValueError(f"Bundled resource changed: {name}")
    versions = json.loads((Path(__file__).resolve().parents[1] / "streamgram/versions.json").read_text())
    if json.loads((resources / "versions.json").read_text()) != versions:
        raise ValueError("Built app uses a different runtime pin")
    metadata = json.loads((resources / "server/streamgram-release.json").read_text())
    if metadata["commit"] != versions["streamgram"]["commit"]:
        raise ValueError("Built app has the wrong StreamGram source commit")
    framework = app / "Frameworks/NodeMobile.framework"
    with (framework / "Info.plist").open("rb") as source:
        info = plistlib.load(source)
    binary = framework / info["CFBundleExecutable"]
    result = subprocess.check_output(["xcrun", "lipo", "-archs", str(binary)], text=True)
    if "arm64" not in result.split():
        raise ValueError("Embedded Node runtime lacks arm64")
    print(f"Verified {len(integrity)} bundled files, pinned StreamGram and embedded arm64 Node runtime")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
