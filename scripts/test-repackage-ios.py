"""Check native reuse rules without building an app, downloading or publishing."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


native = load("ios-native-key")
package = load("repackage-ios")
VERSION = "CURRENT_PROJECT_VERSION=168\nMARKETING_VERSION=1.1.0-beta.9.sg.1\n"
PINS = {"streamgram": {"version": "1.3.0"}, "node": {"version": "24"}}
TREE = b"hash\tcomposeApp/App.kt\0old\tstreamgram/versions.json\0old\tiosApp/Configuration/Version.xcconfig\0"
RUN = dict(head_repository={"full_name": package.REPO}, event="workflow_dispatch",
           path=".github/workflows/streamgram-release.yml", conclusion="success",
           head_branch="streamgram-ios", html_url="local-test")


class NativeReuse(unittest.TestCase):
    def test_new_streamgram_revision_matches(self):
        key = native.fingerprint(TREE, PINS, VERSION, ["config"])
        updated = dict(PINS, streamgram={"version": "1.4.0"}, iosSync={"tag": "new"})
        version = VERSION.replace("168", "169").replace(".sg.1", ".sg.2")
        self.assertEqual(key, native.fingerprint(TREE.replace(b"old", b"new"), updated, version, ["config"]))
        self.assertNotEqual(key, native.fingerprint(TREE, PINS, version.replace("beta.9", "beta.10"), ["config"]))
        self.assertNotEqual(key, native.fingerprint(TREE.replace(b"hash", b"changed"), PINS, VERSION, ["config"]))
        self.assertNotEqual(key, native.fingerprint(TREE, dict(PINS, node={}), VERSION, ["config"]))
        self.assertNotEqual(key, native.fingerprint(TREE, PINS, VERSION, ["different"]))

    def test_only_streamgram_pin_can_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            versions = root / "versions.json"
            environment = root / "build-environment.json"
            versions.write_text(json.dumps(PINS))
            environment.write_text("{}")
            original = package.fixed_settings(root)
            versions.write_text(json.dumps(dict(PINS, streamgram={}, iosSync={})))
            self.assertEqual(original, package.fixed_settings(root))
            environment.write_text('{"STREAMGRAM_EMBEDDED": "0"}')
            self.assertNotEqual(original, package.fixed_settings(root))

    def test_opt_out(self):
        for env in [dict(IOS_CONFIGURATION="Debug"),
                    dict(IOS_CONFIGURATION="Release", STREAMGRAM_BUNDLE_CREDENTIALS="1"),
                    dict(IOS_CONFIGURATION="Release", STREAMGRAM_BUNDLE_CREDENTIALS="0",
                         STREAMGRAM_EMBEDDED_SHOW_ENV_CREDENTIALS="1")]:
            with patch.dict(os.environ, env):
                self.assertEqual(native.artifact_name(), "")

    def test_run_origin(self):
        self.assertTrue(package.trusted(RUN))
        for override in [dict(event="pull_request"), dict(conclusion="failure"),
                         dict(path="other.yml"), dict(head_branch="feature"),
                         dict(head_repository={"full_name": "fork/project"})]:
            self.assertFalse(package.trusted(dict(RUN, **override)))

    def test_archive_digest_and_ipa_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            key = "ios-native-v1-" + "b" * 64
            data = io.BytesIO()
            name = "nuvio-streamgram-1.1.0-beta.9.sg.1-release.ipa"
            ipa = tmp / "fixture"
            ipa.write_bytes(b"test")
            with zipfile.ZipFile(data, "w") as archive:
                archive.writestr(name, ipa.read_bytes())
                archive.writestr(name + ".sha256", package.digest(ipa) + "  " + name)
            archive_path = tmp / "archive.zip"
            archive_path.write_bytes(data.getvalue())
            item = dict(id=1, name=key, expired=False, workflow_run={"id": 2},
                        digest="sha256:" + package.digest(archive_path))
            def response(path):
                return RUN if "runs/" in path else {"artifacts": [item]}
            def download(*args, stdout, **kwargs):
                stdout.write(data.getvalue())
            with patch.object(package, "BASE", tmp / "base.ipa"), patch.object(package, "api", response), \
                    patch.object(package.subprocess, "run", download):
                self.assertTrue(package.restore(key))
                self.assertEqual(package.BASE.read_bytes(), b"test")
                item["digest"] = "wrong"
                with self.assertRaisesRegex(ValueError, "digest"):
                    package.restore(key)
                item["expired"] = True
                self.assertFalse(package.restore(key))


if __name__ == "__main__":
    unittest.main()
