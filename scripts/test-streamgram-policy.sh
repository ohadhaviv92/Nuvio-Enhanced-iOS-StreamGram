#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd -P)"
cd "$root"
init_script="$(mktemp -t streamgram-policy.XXXXXX)"
trap 'rm -f "$init_script"' EXIT
# Upstream host tests have unrelated compilation failures. Scope this invocation
# to the new policy tests without changing the repository's source sets on disk.
cat > "$init_script" <<'GRADLE'
gradle.projectsEvaluated {
    def app = gradle.rootProject.project(':composeApp')
    def kotlin = app.extensions.getByName('kotlin')
    kotlin.sourceSets.getByName('commonTest').kotlin.setSrcDirs([app.file('src/commonTest/kotlin/com/nuvio/app/features/streamgram')])
    kotlin.sourceSets.getByName('androidHostTest').kotlin.setSrcDirs([])
}
GRADLE
NUVIO_IOS_DISTRIBUTION=full ./gradlew --no-configuration-cache -I "$init_script" \
    :composeApp:testAndroidHostTest --tests com.nuvio.app.features.streamgram.EmbeddedStreamGramPolicyTest "$@"
