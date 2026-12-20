"""Watch published StreamGram archives. Only --apply may push or dispatch."""
import argparse
import hashlib
import json
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

UPSTREAM = "ohadhaviv92/streamgram"
FORK = "ohadhaviv92/Nuvio-Enhanced-iOS-StreamGram"
BRANCH = "streamgram-ios"
WORKFLOW = "streamgram-release.yml"
PINS = Path("streamgram/versions.json")
CONFIG = Path("iosApp/Configuration/Version.xcconfig")
TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?")


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def api(repo, path):
    return json.loads(run("gh", "api", f"repos/{repo}/{path}"))


def latest(releases):
    return max((r for r in releases if not r["draft"] and r["published_at"]
                and TAG.fullmatch(r["tag_name"])),
               key=lambda r: (r["published_at"], r["id"]))


def verify_archive(path, pin):
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != pin["sha256"]:
            raise ValueError("StreamGram archive checksum mismatch")
    with tarfile.open(path, "r:gz") as archive:
        manifests = [m for m in archive if m.name in ("streamgram-release.json", "./streamgram-release.json")]
        if len(manifests) != 1 or not manifests[0].isfile() or manifests[0].size > 1024 * 1024:
            raise ValueError("Expected one StreamGram release manifest")
        metadata = json.load(archive.extractfile(manifests[0]))
        if any(metadata[k] != pin[k] for k in ("version", "commit")):
            raise ValueError("StreamGram archive does not match its release tag")


def fetch_pin(release):
    tag = release["tag_name"]
    name = f"streamgram-{tag}-portable.tar.gz"
    url = f"https://github.com/{UPSTREAM}/releases/download/{tag}/{name}"
    asset, = [a for a in release["assets"] if a["browser_download_url"] == url]
    if not re.fullmatch("sha256:[a-f0-9]{64}", asset.get("digest") or ""):
        raise ValueError("Missing GitHub asset digest")
    pin = dict(version=tag[1:], commit=api(UPSTREAM, f"commits/{tag}")["sha"],
               url=url, sha256=asset["digest"].split(":")[1])
    with tempfile.TemporaryDirectory() as tmp:
        run("gh", "release", "download", tag, "--repo", UPSTREAM, "--pattern", name, "--dir", tmp)
        verify_archive(Path(tmp) / name, pin)
    return pin


def bump(config):
    values = dict(line.split("=", 1) for line in config.splitlines() if "=" in line)
    version = values["MARKETING_VERSION"]
    base, _, revision = version.partition(".sg.")
    if not TAG.fullmatch("v" + base):
        raise ValueError("Unexpected iOS marketing version")
    new = f"{base}.sg.{int(revision or 0) + 1}"
    build = int(values["CURRENT_PROJECT_VERSION"]) + 1
    config = re.sub(r"^CURRENT_PROJECT_VERSION=.*$", f"CURRENT_PROJECT_VERSION={build}", config, flags=re.M)
    return re.sub(r"^MARKETING_VERSION=.*$", f"MARKETING_VERSION={new}", config, flags=re.M), new


def dispatch(tag):
    print(f"Starting release build for {tag}")
    run("gh", "workflow", "run", WORKFLOW, "--repo", FORK, "--ref", tag,
        "-f", "distribution=publish", "-f", "configuration=Release", "-f", "bundle_credentials=false")


def resume(tag):
    # Successful releases outlive workflow history. Never rebuild a published tag.
    published = json.loads(run("gh", "release", "list", "--repo", FORK,
                               "--limit", "100", "--json", "tagName"))
    if any(r["tagName"] == tag for r in published):
        print(f"{tag} already released")
        return
    sha = run("git", "rev-parse", f"refs/tags/{tag}^{{commit}}")
    runs = api(FORK, f"actions/workflows/{WORKFLOW}/runs?head_sha={sha}&event=workflow_dispatch")
    attempts = [r for r in runs["workflow_runs"] if r["head_branch"] in (None, tag)]
    if any(r["status"] != "completed" or r["conclusion"] == "success" for r in attempts):
        print(f"{tag} already running or completed")
    elif len(attempts) >= 2:
        raise RuntimeError(f"Automatic retry exhausted. Inspect IPA build for {tag} and rerun manually.")
    else:
        dispatch(tag)


def sync(apply):
    pins = json.loads(PINS.read_text())
    current = "v" + pins["streamgram"]["version"]
    pages = json.loads(run("gh", "api", "--paginate", "--slurp", f"repos/{UPSTREAM}/releases?per_page=100"))
    releases = [r for page in pages for r in page]
    release = latest(releases)
    tag = release["tag_name"]
    print(f"Pinned {current}, newest published {tag}")
    if tag == current:
        if not apply:
            if fetch_pin(release) != pins["streamgram"]:
                raise ValueError("Published archive differs from the current pin")
            print("Preview verified the current portable archive. No changes.")
        elif pins.get("iosSync", {}).get("source") == tag:
            resume(pins["iosSync"]["tag"])
        else:
            print("Already current. No build needed.")
        return
    previous = next(r for r in releases if r["tag_name"] == current)
    if (release["published_at"], release["id"]) <= (previous["published_at"], previous["id"]):
        raise ValueError("Refusing to roll back the current pin")
    pins["streamgram"] = fetch_pin(release)
    config, version = bump(CONFIG.read_text())
    ios_tag = "streamgram-ios-v" + version
    print(f"Verified {tag} for {ios_tag}")
    if not apply:
        print("Preview only. No changes.")
        return
    pins["iosSync"] = {"source": tag, "tag": ios_tag, "prerelease": release["prerelease"]}
    PINS.write_text(json.dumps(pins, indent=2) + "\n")
    CONFIG.write_text(config)
    run("git", "-c", "user.name=github-actions[bot]",
        "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit", "-m", f"Bundle StreamGram {tag} for iOS {version}", "--", str(PINS), str(CONFIG))
    run("git", "push", "--atomic", "origin", f"HEAD:refs/heads/{BRANCH}", f"HEAD:refs/tags/{ios_tag}")
    dispatch(ios_tag)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    sync(parser.parse_args().apply)
