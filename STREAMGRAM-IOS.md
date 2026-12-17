# Nuvio StreamGram for iOS

This fork is based on NuvioMobile-Enhanced, **not** the tvOS app. The production
app has its own display name (`Nuvio StreamGram`) and bundle identifier
(`com.shontimedia.nuvio.streamgram`), including a matching downloads widget ID.
The original Enhanced app and this fork can be installed side by side.
Upstream `nuvio`/`stremio` URL handlers remain inherited; resolve callback routing
between simultaneously installed variants before a production release.

## Current implementation and required gate

The supplied plan requires a real-device runtime proof **before** adding
production settings or addon integration. This implementation supplies the
isolated compatibility target and offline packaging needed to run that gate.
It does not enable embedded hosting in the main Nuvio app yet.

Implemented:

- Independent Enhanced Git checkout and branch, without changing the enclosing project.
- Pinned StreamGram portable release (source commit, version and SHA-256).
- Pinned **iOS** NodeMobile 24 runtime with arm64 device/simulator slices and SHA-256.
- JavaScript server, setup assets, dependencies and notices bundled at build time.
  No first-run installer, npm, package updater or source-code download.
- CommonCrypto AES-IGE/CTR binding adapted from the pinned tvOS reference.
  Startup tests 128/192/256-bit keys, encrypt/decrypt, in-place IGE and split CTR;
  verifies that cifrante selects the linked native backend.
- Dedicated `StreamGramPoC` iPhone/iPad app with setup WKWebView, runtime status,
  safe diagnostics, startup/RSS/crypto metrics, stop/start and wake recovery.
- Private Application Support storage for configuration, Telegram session data,
  addon handoff, lifecycle commands and status. Session files survive relaunch.
- One Node initialization per process; stop closes Nest and Telegram clients.
  Restart recreates the Nest server inside the existing Node instance.
- Foreground health check and recovery; no background hosting entitlement/promise.
- Automated real-server tests and CI producing an unsigned PoC IPA plus checksum.

## Build the compatibility IPA

Requirements: macOS, Xcode with the iOS SDK, Python 3.12+; Node 22.22.2 for the
desktop integration tests. The production Kotlin/MPV build is not needed for
this isolated runtime test.

```sh
python3 scripts/prepare-streamgram.py
python3 scripts/test-streamgram.py
scripts/build-streamgram-poc.sh
```

Output: `build/streamgram-ipa/streamgram-poc-0.1.0.ipa` and `.ipa.sha256`.
The default IPA is unsigned and requires your normal signing/sideloading tool.
The compatibility workflow uploads artifacts, not a production GitHub Release.

For Xcode device signing, sign in under Xcode Settings > Accounts, choose your
own Team under the `StreamGramPoC` target's Signing & Capabilities, select the
iPhone and Run. Alternatively, once your Apple account is configured:

```sh
STREAMGRAM_DEVELOPMENT_TEAM=YOUR_TEAM_ID scripts/build-streamgram-poc.sh
```

Do not commit signing certificates, account credentials or provisioning profiles.
The main Nuvio app retains upstream build settings; choose your own team for
device builds. This prototype does not require an embedded JIT entitlement.

## Dependency compatibility inventory

The pinned release includes 209 package manifests. `dependencies.json` in the
built resources records their exact versions and licenses; `integrity.json`
records every bundled resource hash. `verify-streamgram.py` checks the built
app against that resource manifest and the source pin, and requires arm64 Node.

- NestJS/Express, QR generation and the management UI run from bundled JS/assets.
- teleproto 1.237.0 uses cifrante 0.8.1. Its desktop native `.node` addons cannot
  be loaded on iOS. The portable package omits them; the build adds JS adapters
  in the `darwin-arm64` and `ios-arm64` slots to the statically linked N-API bridge.
- WebSocket acceleration addons such as bufferutil/utf-8-validate are optional;
  the pinned runtime package includes no dynamic native addons. The build fails
  if `.node`, `.so`, `.dll`, `.dylib` or `.exe` files appear among server resources.
- No ffmpeg, ffprobe, package-manager process or child server is required.
- Node's cryptography and Apple's CommonCrypto provide the native crypto paths.
  Real-device Telegram login, throughput, memory pressure and suspension remain
  required checks; a simulator result cannot establish those properties.

See `streamgram/THIRD_PARTY_NOTICES.md` and bundled license texts. The exact
portable package and Node artifacts are checksum-pinned in `streamgram/versions.json`.
Update pins deliberately, review dependency/license changes, rebuild the IPA,
and rerun the gate. StreamGram updates ship in a new IPA, never inside the app.

## Validation recorded on 2026-12-17

- PASS: Xcode 26.3 builds the PoC for generic arm64 iOS hardware (unsigned).
- PASS: arm64 iOS simulator launches the **embedded iOS Node 24 framework**;
  StreamGram serves `/health` and its bundled setup page.
- PASS: simulator native crypto self-test and cifrante bridge selection.
- PASS: macOS tests run the packaged Nest server, serve setup/health and a
  synthetic account manifest, stop/wake the host, retain a synthetic session
  over process relaunch, and report a port conflict.
- PASS: built-app resource verification and IPA archive integrity.
- PASS: GitHub Actions compatibility workflow builds/verifies the IPA and uploads
  the IPA/checksum artifact from commit fadab4f0711959d487dba9f960c85e18bbfed296.
- PASS: PoC IPA transferred over USB, imported and launched using the user's
  existing LiveContainer installation on iPhone 17 / iOS 27.2.1.
- PASS: physical-device Node 24 and native AES self-test; startup 0.7 seconds,
  process RSS 152 MiB initially / 224 MiB after setup. The single-sample IGE
  self-test reported 1005 MiB/s; this is not sustained streaming throughput.
- PASS: physical-device `/health` and bundled setup return HTTP 200 through USB
  forwarding. This verifies device HTTP serving, not Wi-Fi permission behavior.
- NOT RUN: real Telegram linking, physical-device account manifest/stream results,
  device LAN permission/access, device suspension/recovery, real stream playback,
  memory pressure and older supported iPhone/iPad measurements.

The connected iPhone is paired and in Developer Mode. No valid code-signing
identity or provisioning profile is currently configured in the build environment.
The user chose LiveContainer, which imported the unsigned IPA successfully.
LiveContainer's plus button can also import the IPA from its Documents folder.
The prototype's guest container is separate from the existing Nuvio guest.
Simulator synthetic-account tests do not verify Telegram authentication or
usable media streams. LiveContainer validation must not be represented as
validation of an independently signed app installed directly by iOS.

## Physical-device gate procedure

1. Sign/install the PoC IPA through the intended sideloading flow and launch it.
2. Tap Start test. Record model/iOS, startup time, process RSS and AES throughput.
   Expect running and AES passed. RSS includes the SwiftUI app and Node together.
3. Open bundled setup. Enter your own Telegram API ID/hash and TMDB token, protect
   management, and link Telegram. Never put credentials in a GitHub issue/log.
4. Confirm addon status becomes ready. In setup, copy the account's manifest URL
   and verify it returns the StreamGram manifest. The private addon handoff stays
   in Application Support; shared diagnostics contain no account URL/token.
5. Open `http://<iPhone Wi-Fi address>:8770/` from another device on the same LAN.
   Respond to iOS's Local Network prompt; also test denied access and explain
   recovery via iOS Settings. Leave Public URL at the loopback address for Nuvio.
6. Stop/start the server, background/foreground the app, and terminate/relaunch it.
   Check that the stored session survives, setup remains reachable and health
   recovers. StreamGram is not available as an always-on background server.
7. Test port conflict, low-memory recovery and sustained real Telegram streaming.
8. Record results and any fixes here before proceeding to production integration.

## Remaining work after the gate passes

1. Embed the tested host/resources/framework in `iosApp`, exposing status and
   commands to Compose through an iOS bridge. Add production settings for enable,
   status, setup, notices and bundled version. Never call Node start twice.
2. Observe private addon export changes and register/remove the selected account's
   manifest through Nuvio's addon repository. Respect multi-account selection;
   do not silently choose the first account. Verify real results use the existing player.
3. Connect foreground/background behavior to the production app and verify it
   while playing real Telegram media. Test coexistence and OAuth/deep-link routing.
4. Run `scripts/prepare-ios-dependencies.sh` and retain the upstream
   `scripts/build-ios-ipa.sh` packaging flow, adding mandatory offline resource
   verification before packaging. The full Enhanced app has not been built here.
5. Add the fork's release workflow with versioned IPA assets, checksums and notes
   only after the release IPA itself passes the device checklist. Do not reuse the
   upstream feed URLs. An AltStore/SideStore feed is optional and not published yet.

## Updating from Enhanced

The local `upstream` remote points to
`https://github.com/luqmanfadlli/NuvioMobile-Enhanced.git`. Initial base:
`c3774c21185e222c2eec52aa79dd06f89f7d44f4` (Enhanced default branch).
Keep the StreamGram work in separate commits/paths.

```sh
git fetch upstream
git switch streamgram-ios
git merge --no-ff upstream/enhanced
```

Resolve app identity, widget IDs, lifecycle, bridge and workflow conflicts with
the fork requirements intact. Re-run packaging/integration tests and the real
device gate after a runtime/dependency change; build and test the release IPA
after app integration. Never overwrite the entire Xcode project from upstream.
