#!/usr/bin/env bash

set -euo pipefail

repository_root="$(cd "$(dirname "$0")/.." && pwd -P)"
version_file="${repository_root}/iosApp/Configuration/Version.xcconfig"
version=""
while (( $# )); do
    case "$1" in
        --with-credentials) export STREAMGRAM_BUNDLE_CREDENTIALS=1 ;;
        --without-credentials) export STREAMGRAM_BUNDLE_CREDENTIALS=0 ;;
        --help|-h)
            echo "Usage: scripts/build-ios-ipa.sh [app-version] [--with-credentials|--without-credentials]"
            echo "Credentials: streamgram.env.local or STREAMGRAM_ENV_FILE; environment overrides file values."
            exit 0 ;;
        -*) echo "Unknown option: $1" >&2; exit 1 ;;
        *)
            if [[ -n "$version" ]]; then echo "Only one app version is allowed." >&2; exit 1; fi
            version="$1" ;;
    esac
    shift
done
version="${version:-$(sed -nE 's/^[[:space:]]*MARKETING_VERSION[[:space:]]*=[[:space:]]*([^[:space:]#]+).*$/\1/p' "${version_file}" | head -n 1)}"
export STREAMGRAM_BUNDLE_CREDENTIALS="${STREAMGRAM_BUNDLE_CREDENTIALS:-0}"
credential_suffix=""
if [[ "$STREAMGRAM_BUNDLE_CREDENTIALS" = 1 ]]; then credential_suffix="-configured"; fi
configuration="${IOS_CONFIGURATION:-Release}"
case "${configuration}" in
    Debug)
        configuration_slug="debug"
        ;;
    Release)
        configuration_slug="release"
        ;;
    *)
        echo "Unsupported iOS configuration: ${configuration}" >&2
        exit 1
        ;;
esac
derived_data="${IOS_DERIVED_DATA_PATH:-${repository_root}/build/ios-derived-full-${configuration_slug}}"
output_directory="${IOS_IPA_OUTPUT_DIR:-${repository_root}/build/ios-ipa}"
clang_module_cache="${CLANG_MODULE_CACHE_PATH:-${derived_data}/ModuleCache.noindex}"
swiftpm_module_cache="${SWIFTPM_MODULECACHE_OVERRIDE:-${derived_data}/SwiftPMModuleCache.noindex}"

if [[ ! "${version}" =~ ^[0-9A-Za-z][0-9A-Za-z._-]*$ ]]; then
    echo "Invalid IPA version: ${version}" >&2
    exit 1
fi

cd "${repository_root}"
python3 scripts/validate-ios-runtime-config.py
python3 scripts/streamgram-build-config.py
python3 scripts/prepare-streamgram.py
build_environment=(
    env
    -u TELEGRAM_API_ID
    -u TELEGRAM_API_HASH
    -u TMDB_BEARER_TOKEN
    NUVIO_IOS_DISTRIBUTION=full
    CLANG_MODULE_CACHE_PATH="${clang_module_cache}"
    SWIFTPM_MODULECACHE_OVERRIDE="${swiftpm_module_cache}"
)
if [[ -n "${NUVIO_KOTLIN_NATIVE_JVMARGS:-}" ]]; then
    build_environment+=("ORG_GRADLE_PROJECT_kotlin.native.jvmArgs=${NUVIO_KOTLIN_NATIVE_JVMARGS}")
fi
if [[ "${configuration}" = Release ]]; then
    # Match CI: the whole-program devirtualization pass exhausts the heap here.
    build_environment+=("ORG_GRADLE_PROJECT_nuvio.ios.releaseDisablePhases=${NUVIO_IOS_RELEASE_DISABLE_PHASES:-DevirtualizationAnalysis,Devirtualization,RemoveRedundantCallsToStaticInitializersPhase}")
fi
xcode_build_settings=()
ios_sdk_version="$(xcrun --sdk iphoneos --show-sdk-version)"
if (( ${ios_sdk_version%%.*} >= 27 )); then
    xcode_build_settings+=('SWIFT_ACTIVE_COMPILATION_CONDITIONS=$(inherited) NUVIO_HAS_IOS27_SDK')
fi
"${build_environment[@]}" \
    xcodebuild \
    -project iosApp/iosApp.xcodeproj \
    -scheme iosApp \
    -configuration "${configuration}" \
    -sdk iphoneos \
    -destination 'generic/platform=iOS' \
    -derivedDataPath "${derived_data}" \
    CODE_SIGNING_ALLOWED=NO \
    CODE_SIGNING_REQUIRED=NO \
    CODE_SIGN_IDENTITY= \
    ${xcode_build_settings[@]+"${xcode_build_settings[@]}"} \
    build

products_directory="${derived_data}/Build/Products/${configuration}-iphoneos"
app_paths=()
while IFS= read -r candidate; do
    app_paths+=("${candidate}")
done < <(/usr/bin/find "${products_directory}" -maxdepth 1 -type d -name '*.app' -print 2>/dev/null | sort)
if (( ${#app_paths[@]} != 1 )); then
    echo "Expected exactly one .app in ${products_directory}, found ${#app_paths[@]}." >&2
    exit 1
fi
app_path="${app_paths[0]}"
python3 scripts/verify-streamgram.py "${app_path}"
app_bundle_name="$(basename "${app_path}")"

built_version="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "${app_path}/Info.plist")"
if [[ "${built_version}" != "${version}" ]]; then
    echo "Built iOS version ${built_version} does not match ${version}." >&2
    exit 1
fi

executable="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "${app_path}/Info.plist")"
architectures="$(xcrun lipo -archs "${app_path}/${executable}")"
if [[ " ${architectures} " != *" arm64 "* ]]; then
    echo "Built iOS application does not contain arm64." >&2
    exit 1
fi
if ! launch_screen_plist="$(plutil -extract UILaunchScreen xml1 -o - "${app_path}/Info.plist" 2>/dev/null)"; then
    echo "Built iOS application does not contain UILaunchScreen." >&2
    exit 1
fi
if [[ "${launch_screen_plist}" == *"<key>UILaunchScreen</key>"* ]]; then
    echo "Built iOS application contains a nested UILaunchScreen." >&2
    exit 1
fi
if [[ -d "${app_path}/_CodeSignature" ]]; then
    echo "Built iOS application is unexpectedly signed." >&2
    exit 1
fi

widget_path="${app_path}/PlugIns/DownloadsWidgetExtension.appex"
if [[ ! -d "${widget_path}" ]]; then
    echo "Built iOS application does not contain the downloads widget." >&2
    exit 1
fi
widget_executable="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleExecutable' "${widget_path}/Info.plist")"
widget_architectures="$(xcrun lipo -archs "${widget_path}/${widget_executable}")"
if [[ " ${widget_architectures} " != *" arm64 "* ]]; then
    echo "Built downloads widget does not contain arm64." >&2
    exit 1
fi

mkdir -p "${output_directory}"
output_directory="$(cd "${output_directory}" && pwd -P)"
package_root="$(mktemp -d "${TMPDIR:-/tmp}/nuvio-ios-ipa.XXXXXX")"
trap 'rm -rf "${package_root}"' EXIT
mkdir -p "${package_root}/Payload"
ditto "${app_path}" "${package_root}/Payload/${app_bundle_name}"

ipa_path="${output_directory}/nuvio-streamgram-${version}-${configuration_slug}${credential_suffix}.ipa"
temporary_ipa="${package_root}/nuvio-streamgram-${version}-${configuration_slug}${credential_suffix}.ipa"
(
    cd "${package_root}"
    /usr/bin/zip -qry "${temporary_ipa}" Payload
)
unzip -tq "${temporary_ipa}"
mv "${temporary_ipa}" "${ipa_path}"
(cd "${output_directory}" && shasum -a 256 "$(basename "${ipa_path}")" > "$(basename "${ipa_path}").sha256")

echo "Created ${ipa_path}"
