#!/usr/bin/env python3
"""Exercise the real packaged Nest server and CommonCrypto adapter on macOS."""
import json
import base64
import importlib.util
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / "build/streamgram/StreamGram"
BINDING = ROOT / "build/streamgram/nuvio_cifrante.node"
PLATFORM = subprocess.check_output(["node", "-p", "process.platform + '-' + process.arch"], text=True).strip()
config_spec = importlib.util.spec_from_file_location("runtime_config", ROOT / "scripts/validate-ios-runtime-config.py")
runtime_config = importlib.util.module_from_spec(config_spec)
config_spec.loader.exec_module(runtime_config)


class RuntimeConfigurationTest(unittest.TestCase):
    def test_missing_backend_configuration_cannot_produce_a_full_ipa(self):
        with self.assertRaisesRegex(ValueError, "cannot log in"):
            runtime_config.validate({})

    def test_privileged_key_cannot_be_bundled(self):
        payload = base64.urlsafe_b64encode(json.dumps({"role": "service_role"}).encode()).decode().rstrip("=")
        with self.assertRaisesRegex(ValueError, "Never bundle"):
            runtime_config.validate({"NUVIO_SUPABASE_URL": "https://example.com", "NUVIO_SUPABASE_ANON_KEY": f"header.{payload}.signature"})

    def test_public_configuration_is_accepted(self):
        runtime_config.validate({"NUVIO_SUPABASE_URL": "https://example.com", "NUVIO_SUPABASE_ANON_KEY": "sb_publishable_public-client-key"})


def free_port():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return server.getsockname()[1]


class EmbeddedServerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.process = None
        self.port = free_port()
        # Test-only native loading stays outside the shipping bootstrap/resources.
        self.preload = self.home / "preload.cjs"
        self.preload.write_text("const binding = require(process.env.NUVIO_SG_TEST_BINDING);\n"
                                "const linked = process._linkedBinding;\n"
                                "process._linkedBinding = name => name === 'nuvio_cifrante' ? binding : linked(name);\n")
        slot = self.home / "test-modules/@cifrante" / PLATFORM
        slot.mkdir(parents=True)
        shutil.copyfile(ROOT / "streamgram/crypto/index.cjs", slot / "index.js")

    def tearDown(self):
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.temp.cleanup()

    def launch(self):
        self.process = subprocess.Popen(["node", "--require", str(self.preload), str(RESOURCES / "bootstrap.cjs")], env={
            **os.environ, "NUVIO_SG_DATA": str(self.home), "NUVIO_SG_PORT": str(self.port),
            "NUVIO_SG_TEST_BINDING": str(BINDING), "NODE_PATH": str(self.home / "test-modules"),
        }, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def state(self, expected, command_id=None):
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                state = json.loads((self.home / "state.json").read_text())
                if state["status"] == expected and (command_id is None or state.get("commandId") == command_id):
                    return state
                if state["status"] == "failed" and expected != "failed":
                    self.fail(str(state))
            except (FileNotFoundError, json.JSONDecodeError):
                pass
            time.sleep(0.1)
        self.fail(f"Timed out waiting for {expected}")

    def command(self, action, **options):
        command_id = str(uuid.uuid4())
        temporary = self.home / "command.tmp"
        temporary.write_text(json.dumps({"id": command_id, "action": action, **options}))
        temporary.replace(self.home / "command.json")
        return command_id

    def get(self, route):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{route}", timeout=3) as response:
            return response.read()

    def test_setup_manifest_stop_wake_and_process_relaunch(self):
        # Synthetic account verifies the manifest handoff without using Telegram credentials.
        data = self.home / "data"
        data.mkdir()
        token = "test-account-not-a-real-credential"
        config = {"users": {token: {"token": token, "phone": "+10000000000", "sessionString": "synthetic-not-a-session"}}}
        (data / "config.json").write_text(json.dumps(config))
        self.launch()
        state = self.state("running")
        self.assertEqual(state["crypto"]["status"], "passed")
        self.assertTrue(state["manifestAvailable"])
        self.assertTrue(self.get("/").lower().startswith(b"<!doctype html>"))
        self.assertEqual(json.loads(self.get("/health"))["status"], "healthy")
        manifest = json.loads(self.get(f"/{token}/manifest.json"))
        self.assertIn("stream", manifest["resources"])
        exported = json.loads((self.home / "addon.json").read_text())
        self.assertEqual(exported["manifestUrl"], f"http://127.0.0.1:{self.port}/{token}/manifest.json")
        command_id = self.command("setLan", lan=True)
        self.assertEqual(self.state("running", command_id)["listeningHost"], "0.0.0.0")
        command_id = self.command("setLan", lan=False)
        self.assertEqual(self.state("running", command_id)["listeningHost"], "127.0.0.1")
        command_id = self.command("setAccount", account=token)
        self.assertTrue(self.state("running", command_id)["manifestAvailable"])
        self.command("stop")
        self.state("stopped")
        self.assertFalse((self.home / "addon.json").exists())
        self.command("wake")
        self.state("running")
        self.assertEqual(json.loads(self.get(f"/{token}/manifest.json"))["id"], manifest["id"])
        self.process.terminate()
        self.process.wait(timeout=5)
        (self.home / "state.json").unlink()
        self.launch()
        self.state("running")
        self.assertEqual(json.loads((data / "config.json").read_text())["users"], config["users"])
        self.assertNotIn(token, (self.home / "events.log").read_text())

    def test_port_conflict_is_reported(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", self.port))
            server.listen()
            self.launch()
            state = self.state("failed")
            self.assertIn("Port", state["error"])
            self.assertIn("in use", state["error"])


if __name__ == "__main__":
    subprocess.run(["xcrun", "clang", "-dynamiclib", "-undefined", "dynamic_lookup", "-DNUVIO_NODE_CRYPTO_TEST",
                    str(ROOT / "streamgram/crypto/NuvioNodeCrypto.c"), "-o", str(BINDING)], check=True)
    unittest.main()
