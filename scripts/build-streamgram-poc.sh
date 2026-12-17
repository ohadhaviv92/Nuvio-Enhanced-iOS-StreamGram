#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd -P)"
cd "$root"
python3 scripts/prepare-streamgram.py
configuration="${IOS_CONFIGURATION:-Release}"
case "$configuration" in Debug|Release) ;; *) echo "Use Debug or Release" >&2; exit 1;; esac
derived="$root/build/streamgram-device"
signing=(CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY=)
if [[ -n "${STREAMGRAM_DEVELOPMENT_TEAM:-}" ]]; then
    signing=(-allowProvisioningUpdates -allowProvisioningDeviceRegistration "DEVELOPMENT_TEAM=$STREAMGRAM_DEVELOPMENT_TEAM")
fi
xcodebuild -project iosApp/StreamGramPoC/StreamGramPoC.xcodeproj \
    -scheme StreamGramPoC -configuration "$configuration" -sdk iphoneos \
    -destination 'generic/platform=iOS' -derivedDataPath "$derived" "${signing[@]}" build
app="$derived/Build/Products/$configuration-iphoneos/StreamGramPoC.app"
python3 scripts/verify-streamgram.py "$app"
mkdir -p build/streamgram-ipa
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/Payload"
ditto "$app" "$stage/Payload/StreamGramPoC.app"
ipa="$root/build/streamgram-ipa/streamgram-poc-0.1.0.ipa"
rm -f "$ipa"
(cd "$stage" && /usr/bin/zip -qry "$ipa" Payload)
unzip -tq "$ipa"
(cd "$(dirname "$ipa")" && shasum -a 256 "$(basename "$ipa")" > "$(basename "$ipa").sha256")
printf 'Created %s\n' "$ipa"
