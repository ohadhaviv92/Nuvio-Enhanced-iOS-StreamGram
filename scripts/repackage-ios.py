"""Reuse a verified unsigned build only for matching iOS release inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile

REPO = "ohadhaviv92/Nuvio-Enhanced-iOS-StreamGram"
BUNDLE = "com.shontimedia.nuvio.streamgram"
BASE = Path("build/ios-base.ipa")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def api(endpoint):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{endpoint}"]))


def trusted(run):
    branch = run["head_branch"] or ""
    return (run["head_repository"]["full_name"] == REPO
            and run["event"] in ("push", "workflow_dispatch")
            and run["path"] == ".github/workflows/streamgram-release.yml"
            and run["conclusion"] == "success"
            and (branch == "streamgram-ios" or branch.startswith("streamgram-ios-v")))


def restore(name):
    if not re.fullmatch("ios-native-v1-[0-9a-f]{64}", name):
        raise ValueError("Invalid native build key")
    artifacts = api(f"actions/artifacts?name={name}&per_page=30")["artifacts"]
    for item in artifacts:
        if item["expired"] or item["name"] != name:
            continue
        run = api(f"actions/runs/{item['workflow_run']['id']}")
        if not trusted(run):
            continue
        BASE.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BASE.parent) as tmp:
            package = Path(tmp) / "artifact.zip"
            with package.open("wb") as dest:
                subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{item['id']}/zip"],
                               stdout=dest, check=True, timeout=300)
            if item["digest"] != "sha256:" + digest(package):
                raise ValueError("GitHub artifact digest mismatch")
            with zipfile.ZipFile(package) as archive:
                ipa, = [f for f in archive.namelist()
                        if re.fullmatch(r"nuvio-streamgram-[0-9A-Za-z.-]+-release\.ipa", f)]
                base = Path(archive.extract(ipa, tmp))
                if archive.read(ipa + ".sha256").decode().split() != [digest(base), ipa]:
                    raise ValueError("Base IPA checksum mismatch")
                base.replace(BASE)
            print(f"Using verified IPA from {run['html_url']}")
            return True
    return False


def extract(ipa, root):
    with zipfile.ZipFile(ipa) as archive:
        for item in archive.infolist():
            path = Path(item.filename)
            if (not path.parts or path.parts[0] != "Payload" or ".." in path.parts
                    or stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError("Unexpected IPA entry")
    subprocess.run(["unzip", "-q", str(ipa), "-d", str(root)], check=True)
    app, = (root / "Payload").iterdir()
    if app.suffix != ".app":
        raise ValueError("Expected one iOS app")
    return app


def update_bundle(bundle, identifier, version, build):
    path = bundle / "Info.plist"
    info = plistlib.loads(path.read_bytes())
    if info["CFBundleIdentifier"] != identifier or (bundle / "_CodeSignature").exists():
        raise ValueError("Expected unsigned Nuvio app and widget")
    if identifier == BUNDLE and "UILaunchScreen" in info["UILaunchScreen"]:
        raise ValueError("Nested launch screen")
    binary = bundle / info["CFBundleExecutable"]
    if not os.access(binary, os.X_OK) or "arm64" not in subprocess.check_output(
            ["xcrun", "lipo", "-archs", str(binary)], text=True).split():
        raise ValueError(f"Missing arm64 executable in {bundle.name}")
    info.update(CFBundleShortVersionString=version, CFBundleVersion=build)
    path.write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY, sort_keys=False))


def fixed_settings(folder):
    pins = json.loads((folder / "versions.json").read_text())
    pins.pop("streamgram")
    pins.pop("iosSync", None)
    return pins, json.loads((folder / "build-environment.json").read_text())


def repackage(ipa, output):
    config = Path("iosApp/Configuration/Version.xcconfig").read_text()
    values = dict(line.split("=", 1) for line in config.splitlines() if "=" in line)
    version, build = values["MARKETING_VERSION"], values["CURRENT_PROJECT_VERSION"]
    if not re.fullmatch(r"[0-9][0-9A-Za-z.-]+", version) or not build.isdecimal():
        raise ValueError("Invalid app version")
    resources = Path("build/streamgram/StreamGram")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        root = Path(tmp).resolve()
        app = extract(ipa, root)
        old = app / "StreamGram"
        if fixed_settings(old) != fixed_settings(resources):
            raise ValueError("Base runtime or credential settings do not match")
        widget = app / "PlugIns/DownloadsWidgetExtension.appex"
        update_bundle(app, BUNDLE, version, build)
        update_bundle(widget, BUNDLE + ".DownloadsWidgetExtension", version, build)
        shutil.rmtree(old)
        shutil.copytree(resources, old)
        subprocess.run(["python3", "scripts/verify-streamgram.py", str(app)], check=True)
        name = f"nuvio-streamgram-{version}-release.ipa"
        subprocess.run(["zip", "-qry", name, "Payload"], cwd=root, check=True)
        subprocess.run(["unzip", "-tq", name], cwd=root, check=True)
        checksum = digest(root / name)
        (root / name).replace(output / name)
        (output / (name + ".sha256")).write_text(f"{checksum}  {name}\n")
        print(f"Repackaged {name}, build {build}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore")
    args = parser.parse_args()
    if args.restore:
        try:
            hit = restore(args.restore)
        except (OSError, subprocess.SubprocessError, zipfile.BadZipFile, KeyError, ValueError) as exc:
            print(f"::warning::Cannot verify saved build ({exc}). Compiling from source.")
            hit = False
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print("hit=" + str(hit).lower(), file=out)
    else:
        repackage(BASE, Path("build/ios-ipa"))
