"""Validate distributable examples with disposable settings and local sources."""

import base64
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "custom_components" / "withings_local_manager"))
from node_package import proxy_package


def main():
    source = ROOT / "esphome"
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
        examples = ("first-reading.example.yaml", "body-smart.example.yaml")
        for name in examples:
            shutil.copyfile(source / name, root / name)
        (root / "packages").mkdir()
        (root / "packages/withings.yaml").write_text(
            proxy_package((source / examples[0]).read_text(encoding="utf-8")),
            encoding="utf-8",
        )
        (root / "proxy.yaml").write_text(
            """esphome:
  name: lab-proxy
esp32:
  board: nodemcu-32s
  framework:
    type: esp-idf
    version: 5.5.6
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
logger:
api:
  encryption:
    key: !secret api_encryption_key
  actions:
    - action: existing_action
      then:
        - logger.log: existing
esp32_ble_tracker:
  scan_parameters:
    active: true
bluetooth_proxy:
  active: true
packages:
  withings: !include packages/withings.yaml
""",
            encoding="utf-8",
        )
        for name in (*examples, "proxy.yaml"):
            subprocess.run(
                [sys.executable, "-m", "esphome", "config", name],
                cwd=root,
                env={**os.environ, "ESPHOME_DATA_DIR": str(root / "data")},
                stdout=subprocess.DEVNULL,
                check=True,
            )
            print("Validated", name)
        package = root / "packages/withings.yaml"
        dynamic = package.read_text(encoding="utf-8").replace(
            "!secret scale_ble_address", '"00:00:00:00:00:00"'
        ).replace("  id: scale\n", "  id: scale\n  address_from_ha: true\n")
        package.write_text(dynamic.replace("learn_members: true", "learn_members: true\n  allow_takeover: true"),
                           encoding="utf-8")
        subprocess.run(
            [sys.executable, "-m", "esphome", "compile", "--only-generate", "proxy.yaml"],
            cwd=root,
            env={**os.environ, "ESPHOME_DATA_DIR": str(root / "data")},
            stdout=subprocess.DEVNULL,
            check=True,
        )
        cpp = (root / "data/build/lab-proxy/src/main.cpp").read_text(encoding="utf-8")
        for action in ("existing_action", "wlm_control", "enable_managed_address()", "enable_takeover()"):
            if action not in cpp:
                raise RuntimeError(f"Missing feature in generated firmware: {action}")
        managed = dynamic.replace("learn_members: true", "managed_members: true")
        assert managed != dynamic and "user_id:" not in managed
        package.write_text(managed, encoding="utf-8")
        subprocess.run(
            [sys.executable, "-m", "esphome", "compile", "--only-generate", "proxy.yaml"],
            cwd=root, env={**os.environ, "ESPHOME_DATA_DIR": str(root / "data")},
            stdout=subprocess.DEVNULL, check=True,
        )
        cpp = (root / "data/build/lab-proxy/src/main.cpp").read_text(encoding="utf-8")
        assert "enable_managed_members()" in cpp and "enable_learning()" not in cpp
        print("Validated HA-managed roster without compiled IDs")


if __name__ == "__main__":
    main()
