"""Offline tests for the iOS release watcher. Never use GitHub credentials."""
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("watch", Path(__file__).with_name("sync-streamgram-ios.py"))
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)


def release(number, draft=False):
    return dict(id=number, published_at=f"2026-12-{number:02d}", draft=draft,
                tag_name=f"v1.{number}.0-beta.1", prerelease=True)


class Watcher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        watch.PINS.parent.mkdir()
        watch.CONFIG.parent.mkdir(parents=True)
        watch.PINS.write_text(json.dumps({"streamgram": {"version": "1.2.0-beta.1"}, "node": {}}))
        watch.CONFIG.write_text("CURRENT_PROJECT_VERSION=167\nMARKETING_VERSION=1.1.0-beta.9\n")
        self.releases = [release(2), release(5, True), release(4), release(3)]
        self.calls = []

    def mock_gh(self, *args):
        if args[0] == "gh":
            self.calls.append(args)
            if args[1] == "api":
                return json.dumps([self.releases])
            if args[1] == "release":
                return "[]"
            self.assertEqual(args[1:3], ("workflow", "run"))
            return ""
        return subprocess.check_output(args, text=True).strip()

    def test_current(self):
        self.releases = [release(2)]
        with patch.object(watch, "run", self.mock_gh):
            watch.sync(True)
        self.assertEqual(len(self.calls), 1)

    def test_archive(self):
        path = Path("server.tar.gz")
        pin = {"version": "1.2.0", "commit": "a" * 40}
        with tarfile.open(path, "w:gz") as archive:
            data = json.dumps(pin).encode()
            member = tarfile.TarInfo("./streamgram-release.json")
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
        pin["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        watch.verify_archive(path, pin)
        with self.assertRaisesRegex(ValueError, "release tag"):
            watch.verify_archive(path, dict(pin, commit="b" * 40))
        with self.assertRaisesRegex(ValueError, "checksum"):
            watch.verify_archive(path, dict(pin, sha256="0" * 64))

    def test_push_and_retry(self):
        def git(*args):
            return watch.run("git", *args)
        git("init", "-q", "-b", watch.BRANCH)
        git("init", "-q", "--bare", "remote.git")
        git("remote", "add", "origin", "remote.git")
        git("add", "iosApp", "streamgram")
        git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "start")
        pin = {"version": "1.4.0-beta.1"}
        with patch.object(watch, "run", self.mock_gh), patch.object(watch, "fetch_pin", return_value=pin) as fetch:
            watch.sync(False)
            self.assertEqual(git("diff"), "")
            watch.sync(True)
            fetch.assert_called_with(release(4))
            tag = "streamgram-ios-v1.1.0-beta.9.sg.1"
            self.assertIn(tag, self.calls[-1])
            self.assertIn("bundle_credentials=false", self.calls[-1])
            self.assertEqual(git("rev-parse", "HEAD"), git("--git-dir=remote.git", "rev-parse", tag))
            self.assertIn("CURRENT_PROJECT_VERSION=168", watch.CONFIG.read_text())
            self.assertEqual(watch.bump(watch.CONFIG.read_text())[1], "1.1.0-beta.9.sg.2")
            self.assertTrue(json.loads(watch.PINS.read_text())["iosSync"]["prerelease"])
            git("fetch", "-q", "--tags", "origin")
            attempt = dict(head_branch=tag, status="completed", conclusion="failure")
            with patch.object(watch, "api", return_value={"workflow_runs": [attempt]}):
                watch.sync(True)
                self.assertIn(tag, self.calls[-1])
                attempt["status"] = "in_progress"
                watch.sync(True)
                self.assertEqual(self.calls[-1][1], "release")
            self.assertEqual(git("rev-list", "--count", "HEAD"), "2")


if __name__ == "__main__":
    unittest.main()
