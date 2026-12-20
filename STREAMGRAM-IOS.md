# Nuvio StreamGram for iOS

An Enhanced-based iPhone/iPad fork with StreamGram and an iOS Node runtime
bundled in the IPA. This is based on NuvioMobile-Enhanced, not the tvOS app.

## LiveContainer source

Add this URL in LiveContainer’s Sources screen and refresh it to see available IPAs.

```text
https://raw.githubusercontent.com/ohadhaviv92/Nuvio-Enhanced-iOS-StreamGram/streamgram-ios/livecontainer.json
```

Each published StreamGram IPA has a separate entry so you can select older versions.
All versions share an app identifier. Back up your data before downgrading.
The source refreshes after releases and IPA workflow runs, daily and on manual dispatch.
To regenerate it locally, run `python3 scripts/livecontainer-source.py` with GitHub CLI authenticated.

## Use

Settings → Integrations → StreamGram:

1. Enable StreamGram and open setup.
2. Set your Telegram API ID/hash and TMDB token if they were not bundled, then link Telegram.
3. Keep Public URL at `http://127.0.0.1:8770` for playback on this device.
4. The linked account's addon appears automatically in Nuvio. Results use the
   existing addon/catalog/stream pipeline and existing player.
5. With multiple Telegram accounts, select one in the StreamGram settings.

The server is available while Nuvio is active. iOS can suspend it in the
background. On return, the host checks health and recovers the server if needed.
Configuration and sessions are saved in Application Support/StreamGram/data.
Disabling the server preserves them. Updates with the same bundle ID preserve
this container. The separate compatibility app has its own container.

Local network access is off by default in the full app. Enable it to open
`http://<iPhone Wi-Fi address>:8770/` from another device. If iOS asks, allow
Local Network access; denied access can be changed in iOS Settings. Keep the
playback Public URL at loopback. LAN setup is optional.

## Implementation

- App name: **Nuvio StreamGram**; bundle ID: `com.shontimedia.nuvio.streamgram`.
  The downloads widget uses the same prefix. Official/Enhanced builds can coexist.
- StreamGram 1.2.0, commit `2f0a7cfa90fdd995e0412e517045ab0f45e0321f`.
- iOS NodeMobile 24.20.0-0, commit `9011fa4364d33b6f5e05d1408051b7e08ffb8dae`.
- Download URLs, versions and SHA-256 hashes are in `streamgram/versions.json`.
  Build preparation verifies the portable server's embedded source revision.
- JS, dependencies, setup assets, notices and Node are bundled at build time.
  There is no first-run package download, npm install or in-app code updater.
- The host initializes Node exactly once per process on a dedicated thread.
  Stop closes the Nest application and Telegram clients. Start/recovery creates
  a new Nest application inside that existing Node instance.
- Native AES-IGE/CTR uses CommonCrypto via an N-API binding adapted from the
  pinned tvOS reference. Startup checks correctness and cifrante's native backend.
- Swift publishes state to Compose; Settings uses existing Nuvio components.
  Enablement, account choice, LAN access and addon preference persist locally.
- Addon registration uses the existing addon repository. Its private loopback
  URL remains a runtime entry and is excluded from storage/cloud-sync payloads.
  When the host stops or the account changes, its old entry is removed.
- Diagnostics show status, startup time, RSS, AES checks and a bounded event log.
  Event logs contain no sessions/account URLs. Loopback URL paths are redacted
  by the existing app logger. Startup failures and port conflicts have messages.
- Settings includes the bundled GPL/MIT/dependency notices. Source and license
  references are in `streamgram/THIRD_PARTY_NOTICES.md`.

## Dependency inventory

The portable release contains 210 package manifests, recorded with their exact
versions/licenses in the generated `dependencies.json`. All upstream notices
are retained, with supplemental MIT texts for consola and tr46. Node's complete
license/third-party notices are also bundled.

teleproto 1.237.0 uses cifrante 0.8.1. Desktop `.node` addons cannot load on iOS.
The portable package omits those binaries; the build adds JS adapters in the
`darwin-arm64`/`ios-arm64` slots to the statically linked CommonCrypto bridge.
WebSocket acceleration addons are optional. No ffmpeg, ffprobe, subprocess
server or package-manager process is needed. The build rejects dynamic native
binaries/symlinks among server resources.

`integrity.json` records all bundled resource hashes. The IPA builder checks
those files, source pins and the presence of embedded arm64 Node before packaging.
To update StreamGram, review new source/dependencies/licenses, change the pins,
rerun the tests/device checks, and ship a new IPA.

## Build

Requirements: macOS, Xcode with iOS SDK, Java 17, Python 3.12+. Canonical
CI releases use macOS 15 Intel with Xcode 26.3 and the compatibility guards;
SDK 27 builds retain Enhanced’s newer fold/vertical-bar hooks. Desktop host
tests use Node 22.22.2. The Gradle project also needs a valid Android SDK location
while configuring the multiplatform build (`ANDROID_HOME` or `sdk.dir`).

Create an ignored `local.properties` (or set equivalent environment variables)
with `NUVIO_SUPABASE_URL` and `NUVIO_SUPABASE_ANON_KEY` from the Nuvio backend's
public client configuration. These are required for Nuvio login/catalogs; use a
publishable/anon key, never a service-role/secret key. The build now refuses to
produce a full IPA with missing or privileged client configuration.

For optional Telegram/TMDB build inputs, copy the root `streamgram.env.example`
to the ignored root `streamgram.env.local` and follow the
[README credential instructions](README.md#build-with-streamgram-120).
`--with-credentials` validates and bundles all three values; the default or
`--without-credentials` omits them even if present on the build machine.
Embedded mode stays enabled in either variant. The optional
`STREAMGRAM_EMBEDDED_SHOW_ENV_CREDENTIALS=1` shows masked fields in embedded setup.
Credentials in configured IPAs are extractable by recipients.

```sh
scripts/prepare-ios-dependencies.sh
python3 scripts/test-streamgram.py
scripts/test-streamgram-policy.sh
IOS_CONFIGURATION=Debug scripts/build-ios-ipa.sh
# Distributable configuration:
IOS_CONFIGURATION=Release scripts/build-ios-ipa.sh
# Include Telegram/TMDB credentials from streamgram.env.local:
IOS_CONFIGURATION=Release scripts/build-ios-ipa.sh --with-credentials
```

Output: `build/ios-ipa/nuvio-streamgram-<version>-<configuration>.ipa` and a
portable `.ipa.sha256`. IPAs are unsigned. Sign using your sideloading tool or
import into LiveContainer. Never commit signing credentials/profiles.
Configured IPA names append `-configured` before `.ipa` so the two variants
can coexist. The bundled StreamGram server is 1.2.0; the Nuvio app version
continues to use `Version.xcconfig`.
Release builds use the same Kotlin phase exclusions as CI to avoid the
devirtualization pass exhausting the Java heap. Advanced builds can override
the list with `NUVIO_IOS_RELEASE_DISABLE_PHASES`.

The isolated runtime test remains available:

```sh
scripts/build-streamgram-poc.sh
```

It produces `build/streamgram-ipa/streamgram-poc-0.1.0.ipa`. Its Xcode project is
`iosApp/StreamGramPoC/StreamGramPoC.xcodeproj`. If using Xcode device signing,
configure your Apple account/team, or supply `STREAMGRAM_DEVELOPMENT_TEAM` to
that script. LiveContainer can import its IPA with the plus button. The PoC
and full app use separate data containers.

## CI and releases

- **StreamGram iOS compatibility IPA** (`streamgram-poc.yml`): checksum-pinned
  preparation, real-server/crypto/lifecycle tests, unsigned PoC IPA artifact.
- **Build Nuvio StreamGram IPA** (`streamgram-release.yml`): full Enhanced build
  using hosted Xcode 26.3 on `macos-15-intel`, verified resources, unsigned IPA
  and checksum. Intel runners avoid ARM pool capacity failures and provide
  14 GB of memory for Kotlin/Native. Dependency preparation initializes only
  MPVKit; Android/vendor submodules are not fetched for the iOS release.
  Push `streamgram-ios-v<MARKETING_VERSION>` to build a Release IPA and publish
  it with its SHA-256 checksum. Tags must match `Version.xcconfig`; versions
  containing a hyphen are marked as prereleases. Reruns replace the same assets.
  Manual runs offer `artifact`, `draft` or `publish`; default is artifact only.
  Manual release distribution requires Release configuration and the default
  branch (or a matching version tag).
  `bundle_credentials` defaults off; enable it with repository Actions secrets
  `STREAMGRAM_TELEGRAM_API_ID`, `STREAMGRAM_TELEGRAM_API_HASH`, and
  `STREAMGRAM_TMDB_BEARER_TOKEN`. `show_env_credentials` controls masked fields.
- App release history points to this fork. Its version parser recognizes the
  fork tag prefix. iOS retains upstream’s manual sideload-update behavior.
- Release tags use `streamgram-ios-v<version>` in this fork's repository.
  Release notes include app source SHA and pinned server/runtime revisions.

  ```sh
  # Commit and push the version/app changes first, then push the matching tag:
  version="$(sed -n 's/^MARKETING_VERSION=//p' iosApp/Configuration/Version.xcconfig)"
  git tag -a "streamgram-ios-v${version}" -m "Nuvio StreamGram ${version}"
  git push origin "streamgram-ios-v${version}"
  ```

- The upstream release/store-feed writers are disabled in this fork. Optional
  AltStore/SideStore feed publication has not been added; upstream feeds do not
  describe this fork. Do not publish a build as device-validated until the
  release IPA itself passes the remaining checklist.
- The `NUVIO_LOCAL_PROPERTIES_BASE64` repository secret is required for the
  public Nuvio backend client configuration. It is configured for this fork.
  Optional provider keys can use the same properties file. Signing secrets are
  not needed. The backend client values are never printed in build checks.

## StreamGram 1.2.0 validation on 2026-12-18

- PASS: checksum-verified 1.2.0 portable release with source revision matching the pin.
- PASS: four credential-option tests covering opt-in, opt-out, file/environment
  precedence, validation and clearing inherited credentials at runtime.
- PASS: five runtime/backend tests, including the real packaged 1.2.0 server's
  startup, crypto adapter, addon export, stop/wake and process relaunch.
- PASS: unsigned arm64 Release IPA with embedded mode on and Telegram/TMDB
  credentials omitted; 6,379 bundled resources verified, ZIP integrity and
  final SHA-256 checked. Built locally with Xcode 26.3 and CI's Kotlin phase exclusions.
- PENDING: build with real Telegram/TMDB credentials once supplied, and physical
  device installation/playback checks for this 1.2.0 IPA. Desktop/runtime and
  bundle checks do not establish device playback validation.

## Earlier validation on 2026-12-17

Runtime gate completed before production settings were added:

- PASS: generic arm64 iPhone/iPad PoC build and arm64 iOS simulator launch.
- PASS: embedded iOS Node 24, native AES correctness/backend and bundled setup.
- PASS: real-server desktop tests: setup/health, synthetic account manifest,
  stop/wake, persistence across process relaunch, port conflict, LAN rebinding,
  account selection and event-log credential exclusion; missing backend and
  privileged-key rejection, plus public-client configuration acceptance.
- PASS: GitHub compatibility CI builds/verifies/uploads the IPA and checksum.
- PASS: PoC IPA imported/launched in the user's LiveContainer on iPhone 17,
  iOS 27.2.1. Observed startup 0.7 seconds; process RSS 152 MiB initially,
  224 MiB after setup. Single-sample AES-IGE check: 1005 MiB/s, not sustained
  streaming throughput or a representative older-device benchmark.
- PASS: physical-device health/setup HTTP responses through USB forwarding.
  User completed Telegram linking; the exported real account manifest returned
  HTTP 200 with catalog/meta/stream resources. Its token was not logged.
- PASS: physical-device stop/wake restored the real linked account and addon.
- PASS: full app's integrated Kotlin code compiles for arm64 iOS hardware.
- PASS: the shared Swift host also builds after production integration.
- PASS: complete integrated Debug IPA build, bundle/integrity verification,
  and LiveContainer import alongside the existing Nuvio app.
- FOUND/FIXED: the first integrated test IPA omitted the public Nuvio backend
  configuration, breaking login/catalogs. The corrected build uses the working
  workspace client configuration; backend health returned HTTP 200. A new
  preflight and tests prevent missing/privileged keys from being packaged.
- IN PROGRESS: corrected full-app login/catalog/playback checks and Release IPA.
  New UIKit hooks are guarded for SDK 26 compatibility, while the canonical
  release workflow uses the official `xcode-27` runner with Xcode 27.1.
- PASS: three focused Kotlin tests for loopback URL policy, path credential
  redaction and fork release-tag parsing. The broader inherited host test target
  currently fails compilation in unrelated download/player/navigation tests;
  `test-streamgram-policy.sh` isolates this fork’s policy tests without changing
  the repository’s test source sets on disk.

Still required before claiming complete release validation: installation and
launch of the integrated release IPA; real Nuvio search/stream playback; full
app background/foreground and termination recovery; Wi-Fi permission denial;
low-memory behavior; older iPhone/iPad measurements. LiveContainer results are
not validation of an independently signed app installed directly by iOS.

The inherited `nuvio`/`stremio` URL schemes are retained for existing integrations.
If multiple variants are installed, iOS can route those schemes to another
variant; test OAuth/deep-link routing before distributing broadly. Embedded
addon registration uses the direct internal bridge rather than an external scheme.

## Merge Enhanced updates

The `upstream` remote points to
`https://github.com/luqmanfadlli/NuvioMobile-Enhanced.git`. Initial base:
`c3774c21185e222c2eec52aa79dd06f89f7d44f4`. Fork work is on `streamgram-ios`.

```sh
git fetch upstream
git switch streamgram-ios
git merge --no-ff upstream/enhanced
```

Keep the fork's app/widget IDs, StreamGram bridge/settings/resources and release
workflow when resolving conflicts. Do not replace the whole Xcode project.
Rerun tests and device checks after runtime/dependency changes, and test the
release IPA itself after app integration changes.

## Hourly StreamGram updates

The **Sync StreamGram iOS release** workflow checks the public release list at
minute 37 of each UTC hour. It takes the newest publication, including betas
and release candidates, and skips drafts. It does not merge upstream code.
To test without publishing, run the workflow on `streamgram-ios` with **preview**
checked, or run `python3 scripts/sync-streamgram-ios.py` with GitHub CLI authenticated
and Python 3.12 or later. The preview checks the portable archive even if the
version is unchanged. Offline tests run with `python3 scripts/test-sync-streamgram-ios.py`.

For a new release the watcher verifies the GitHub digest and archive manifest
against the tag commit. It updates `streamgram/versions.json` and
`iosApp/Configuration/Version.xcconfig`, increments the build number and adds
a revision such as `1.1.0-beta.9.sg.1`. It pushes the branch and tag together
and starts **Build Nuvio StreamGram IPA** on that tag with credentials disabled.
The IPA is a prerelease when either the iOS base or StreamGram is a prerelease.

If the build fails, the next check retries the same tag once while that
StreamGram release is still current. Inspect the IPA workflow logs and rerun
the failed job manually if both attempts fail. A newer publication supersedes
a pending retry. To pause automatic updates, disable the sync workflow.

## Reusing a compiled iOS release

**Build Nuvio StreamGram IPA** defaults to `auto`. An ordinary StreamGram update
can reuse an unsigned Release IPA from a successful run of this same workflow.
The artifact must come from this fork's default branch or a StreamGram iOS
release tag. The workflow checks both the GitHub artifact digest and the IPA
checksum. It never downloads an arbitrary IPA from a user-supplied URL.

The native key includes the tracked app and widget sources, submodules,
runtime dependencies, base app version, Xcode path and client configuration.
StreamGram pins, the build number, the `.sg.N` revision, the catalog and selected
packaging files can change. Changes to compiler options in the release workflow
must also bump the key prefix in `scripts/ios-native-key.py`. Artifacts have
a requested retention of 90 days. A missing, expired or unverified artifact
falls back to a full build. Debug and credential-enabled builds always compile.

On reuse, the workflow tests the new server, replaces the entire StreamGram
directory, updates the app and Downloads widget plists, checks the unsigned arm64
executables and resource hashes, then produces the IPA and its checksum. The
app reads its version from the main bundle. Kotlin policy tests run on full
builds. A failed runtime or package verification stops publication.

To test without publishing, select **artifact** and **reuse-only**. This fails
quickly if no matching build is available. Select **artifact** and **full**
to refresh the compiled base without creating a GitHub release.
