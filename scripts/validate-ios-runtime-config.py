#!/usr/bin/env python3
"""Require the public Nuvio client configuration before packaging a full IPA."""
import base64
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit


def read_properties(path):
    values = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if not line.strip() or line.lstrip().startswith(("#", "!")) or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().replace("\\:", ":").replace("\\=", "=")
    return values


def validate(values):
    required = ("NUVIO_SUPABASE_URL", "NUVIO_SUPABASE_ANON_KEY")
    missing = [key for key in required if not values.get(key, "").strip()]
    if missing:
        raise ValueError("Missing public Nuvio client configuration: " + ", ".join(missing)
                         + ". Set local.properties/environment, or the NUVIO_LOCAL_PROPERTIES_BASE64 CI secret."
                         + " An IPA without these values cannot log in or load backend catalogs.")
    url = urlsplit(values[required[0]].strip())
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
        raise ValueError("NUVIO_SUPABASE_URL must be a valid backend URL without credentials.")
    key = values[required[1]].strip()
    if key.startswith("sb_publishable_") and len(key) > len("sb_publishable_"):
        return
    try:
        payload = key.split(".")[1]
        role = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("role")
    except (IndexError, ValueError, AttributeError):
        role = None
    if role != "anon":
        raise ValueError("Use a public Supabase publishable/anon key. Never bundle a service-role or secret key.")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    properties = read_properties(root / "local.properties")
    # Match Gradle's precedence: non-empty local.properties, then environment.
    values = {key: properties.get(key, "").strip() or os.environ.get(key, "").strip()
              for key in ("NUVIO_SUPABASE_URL", "NUVIO_SUPABASE_ANON_KEY")}
    try:
        validate(values)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
    print("Validated public Nuvio backend configuration (values not logged).")
