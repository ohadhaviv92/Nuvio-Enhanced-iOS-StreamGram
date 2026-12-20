"""Identify interchangeable unsigned iOS builds by their inputs, not their version."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def fingerprint(tree, pins, config, settings):
    # Include submodule pointers and all tracked native inputs. Only the updater,
    # release tooling, catalog and generated version fields may vary.
    digest = hashlib.sha256()
    for entry in tree.split(b"\0"):
        if not entry:
            continue
        path = entry.split(b"\t", 1)[1].decode()
        if path in {"streamgram/versions.json", "iosApp/Configuration/Version.xcconfig",
                    "livecontainer.json", "STREAMGRAM-IOS.md", ".gitignore",
                    "scripts/repackage-ios.py", "scripts/test-repackage-ios.py",
                    ".github/workflows/streamgram-release.yml"}:
            continue
        digest.update(entry + b"\0")
    fixed = {k: v for k, v in pins.items() if k not in ("streamgram", "iosSync")}
    config = re.sub(r"(?m)^CURRENT_PROJECT_VERSION=\d+$", "CURRENT_PROJECT_VERSION", config)
    config = re.sub(r"(?m)^(MARKETING_VERSION=.+)\.sg\.\d+$", r"\1", config)
    digest.update(json.dumps([fixed, config, settings], sort_keys=True).encode())
    return digest.hexdigest()


def artifact_name():
    if (os.environ["IOS_CONFIGURATION"] != "Release" or
            os.environ["STREAMGRAM_BUNDLE_CREDENTIALS"] != "0" or
            os.environ["STREAMGRAM_EMBEDDED_SHOW_ENV_CREDENTIALS"] != "0"):
        return ""
    key = fingerprint(
        subprocess.check_output(["git", "ls-tree", "-rz", "HEAD"]),
        json.loads(Path("streamgram/versions.json").read_text()),
        Path("iosApp/Configuration/Version.xcconfig").read_text(),
        [os.environ["DEVELOPER_DIR"], Path("local.properties").read_text()],
    )
    return "ios-native-v1-" + key


if __name__ == "__main__":
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print("name=" + artifact_name(), file=output)
