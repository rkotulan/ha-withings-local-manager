"""Validate distributable examples with disposable settings and local sources."""

import base64
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    source = Path(__file__).resolve().parents[1] / "esphome"
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        shutil.copytree(
            source / "components",
            root / "components",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        values = {
            "wifi_ssid": "test",
            "wifi_password": "example-only",
            "scale_ble_address": "02:00:00:00:00:01",
            "scale_association_key": secrets.token_hex(16),
        }
        for prefix in ("", "body_smart_start_"):
            values[prefix + "wlm_access"] = secrets.token_hex(32)
            values[prefix + "api_encryption_key"] = base64.b64encode(
                secrets.token_bytes(32)
            ).decode()
        (root / "secrets.yaml").write_text(
            "".join(f'{key}: "{value}"\n' for key, value in values.items())
            + "scale_user_1: 101\nscale_user_2: 102\n",
            encoding="utf-8",
        )
        for name in ("first-reading.example.yaml", "body-smart.example.yaml"):
            shutil.copyfile(source / name, root / name)
            subprocess.run(
                [sys.executable, "-m", "esphome", "config", name],
                cwd=root,
                env={**os.environ, "ESPHOME_DATA_DIR": str(root / "data")},
                stdout=subprocess.DEVNULL,
                check=True,
            )
            print("Validated", name)


if __name__ == "__main__":
    main()
