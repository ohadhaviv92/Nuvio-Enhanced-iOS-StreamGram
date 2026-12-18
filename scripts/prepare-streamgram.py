#!/usr/bin/env python3
"""Build-time only: prepare pinned, offline iOS resources. No npm in the app."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "build/streamgram"


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def download(url, checksum, cache):
    target = cache / checksum
    if target.exists() and digest(target) == checksum:
        return target
    request = urllib.request.Request(url, headers={"User-Agent": "Nuvio-StreamGram-Build"})
    with urllib.request.urlopen(request, timeout=120) as response, target.with_suffix(".tmp").open("wb") as dest:
        shutil.copyfileobj(response, dest)
    if digest(target.with_suffix(".tmp")) != checksum:
        target.with_suffix(".tmp").unlink()
        raise ValueError(f"SHA-256 mismatch for {url}")
    target.with_suffix(".tmp").replace(target)
    return target


def safe_path(name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Unsafe archive member: {name}")


def prepare():
    spec = importlib.util.spec_from_file_location("streamgram_build_config", ROOT / "scripts/streamgram-build-config.py")
    config_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config_module)
    config = config_module.build_config(os.environ)
    versions = json.loads((ROOT / "streamgram/versions.json").read_text())
    OUTPUT.mkdir(parents=True, exist_ok=True)
    cache = OUTPUT / "downloads"
    cache.mkdir(exist_ok=True)
    server = download(versions["streamgram"]["url"], versions["streamgram"]["sha256"], cache)
    node = download(versions["node"]["url"], versions["node"]["sha256"], cache)
    license_file = download(versions["node"]["licenseUrl"], versions["node"]["licenseSha256"], cache)
    with tempfile.TemporaryDirectory(dir=OUTPUT) as temporary:
        stage = Path(temporary)
        resources = stage / "StreamGram"
        app = resources / "server"
        app.mkdir(parents=True)
        with tarfile.open(server) as archive:
            for member in archive.getmembers():
                safe_path(member.name)
                if not (member.isfile() or member.isdir()):
                    raise ValueError(f"Runtime archive contains a link or special file: {member.name}")
            archive.extractall(app, filter="data")
        metadata = json.loads((app / "streamgram-release.json").read_text())
        for key in ("version", "commit"):
            if metadata[key] != versions["streamgram"][key]:
                raise ValueError(f"StreamGram {key} does not match versions.json")
        with zipfile.ZipFile(node) as archive:
            for member in archive.infolist():
                safe_path(member.filename)
                if (member.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError("Node archive contains a symbolic link")
            archive.extractall(stage / "node")
        # iOS reports darwin on some nodejs-mobile versions and ios on others.
        # These are JavaScript adapters to statically linked CommonCrypto, never dylibs.
        for platform in ("darwin", "ios"):
            slot = app / "node_modules/@cifrante" / f"{platform}-arm64"
            slot.mkdir(parents=True)
            shutil.copyfile(ROOT / "streamgram/crypto/index.cjs", slot / "index.js")
            (slot / "package.json").write_text(json.dumps({"name": f"@cifrante/{platform}-arm64", "main": "index.js"}) + "\n")
        shutil.copyfile(ROOT / "streamgram/bootstrap.cjs", resources / "bootstrap.cjs")
        shutil.copyfile(ROOT / "streamgram/build-environment.cjs", resources / "build-environment.cjs")
        config_path = resources / "build-environment.json"
        config_path.write_text(json.dumps(config) + "\n")
        config_path.chmod(0o600)
        shutil.copyfile(ROOT / "streamgram/crypto/check.cjs", resources / "check.cjs")
        shutil.copyfile(ROOT / "streamgram/versions.json", resources / "versions.json")
        shutil.copyfile(ROOT / "streamgram/THIRD_PARTY_NOTICES.md", resources / "THIRD_PARTY_NOTICES.md")
        shutil.copytree(ROOT / "streamgram/licenses", resources / "licenses")
        shutil.copyfile(license_file, resources / "NODE_LICENSE")
        # Include an auditable dependency/license inventory and preserve upstream notices.
        packages = []
        for package in sorted((app / "node_modules").rglob("package.json")):
            content = json.loads(package.read_text())
            if "name" in content and "version" in content:
                packages.append({"name": content["name"], "version": content["version"], "license": content.get("license", "SEE PACKAGE NOTICES"), "path": str(package.relative_to(resources))})
        (resources / "dependencies.json").write_text(json.dumps(packages, indent=2) + "\n")
        forbidden = {".node", ".so", ".dll", ".dylib", ".exe"}
        for file in resources.rglob("*"):
            if file.is_symlink() or file.suffix.lower() in forbidden:
                raise ValueError(f"Unexpected runtime binary/link: {file}")
        hashes = {str(p.relative_to(resources)): digest(p) for p in sorted(resources.rglob("*")) if p.is_file()}
        (resources / "integrity.json").write_text(json.dumps(hashes, indent=2) + "\n")
        for source, destination in ((resources, OUTPUT / "StreamGram"), (stage / "node/NodeMobile.xcframework", OUTPUT / "NodeMobile.xcframework")):
            if destination.exists():
                shutil.rmtree(destination)
            shutil.move(source, destination)
    print(f"Prepared StreamGram {metadata['version']} ({metadata['commit'][:12]}), Node {versions['node']['version']}; {len(packages)} packages")


if __name__ == "__main__":
    prepare()
