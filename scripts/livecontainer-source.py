"""Build a LiveContainer catalog from published StreamGram IPA assets."""
import json
import re
import subprocess
from pathlib import Path

REPO = "ohadhaviv92/Nuvio-Enhanced-iOS-StreamGram"
ICON = (f"https://raw.githubusercontent.com/{REPO}/streamgram-ios/"
        "iosApp/iosApp/Assets.xcassets/AppIcon.appiconset/app-icon-1024.png")


def catalog(releases):
    apps = []
    for release in releases:
        if release["draft"] or not release["published_at"]:
            continue
        tag = release["tag_name"]
        if not tag.startswith("streamgram-ios-v"):
            continue
        version = tag[len("streamgram-ios-v"):]
        if not re.fullmatch(r"[0-9][0-9A-Za-z.+-]*", version):
            continue
        for asset in release["assets"]:
            if asset["state"] != "uploaded" or not asset["size"]:
                continue
            base = f"nuvio-streamgram-{version}-release"
            if asset["name"] not in (base + ".ipa", base + "-configured.ipa"):
                continue
            configured = asset["name"].endswith("-configured.ipa")
            # LiveContainer installs versions[0] from each row.
            apps.append({
                "name": f"Nuvio StreamGram {version}" + (" • Configured" if configured else ""),
                "bundleIdentifier": "com.shontimedia.nuvio.streamgram",
                "developerName": "ohadhaviv92",
                "subtitle": "Bundled Telegram and TMDB credentials" if configured else "Enter Telegram and TMDB credentials in setup",
                "localizedDescription": "Nuvio with StreamGram for iPhone and iPad.",
                "iconURL": ICON,
                "versions": [{
                    "version": version, "date": release["published_at"],
                    "downloadURL": asset["browser_download_url"], "size": asset["size"],
                }],
            })
    apps.sort(key=lambda app: app["versions"][0]["date"], reverse=True)
    return {"name": "Nuvio StreamGram", "identifier": "com.shontimedia.nuvio.streamgram.source",
            "website": f"https://github.com/{REPO}/releases", "iconURL": ICON,
            "subtitle": "iOS releases • Newest first", "apps": apps}


if __name__ == "__main__":
    pages = json.loads(subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", f"repos/{REPO}/releases?per_page=100"
    ]))
    source = catalog(r for page in pages for r in page)
    Path(__file__).resolve().parents[1].joinpath("livecontainer.json").write_text(
        json.dumps(source, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
