"""Package the checked commit for manual HA installation and local ESPHome builds."""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
HA = "custom_components/withings_local_manager/"


def archive(target, files):
    # Fixed timestamps and permissions keep the output independent of checkout time.
    with ZipFile(target, "x") as output:
        for name, data in sorted(files.items()):
            item = ZipInfo(name)
            item.external_attr = 0o100644 << 16
            output.writestr(item, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(target) as output:
        if {name: output.read(name) for name in output.namelist()} != files:
            raise ValueError(f"Incorrect archive contents in {target.name}")


def package(destination):
    # Only use committed files. Local secrets, build output and caches stay outside.
    data = subprocess.check_output(
        [
            "git",
            "-c",
            "core.autocrlf=false",
            "archive",
            "--format=zip",
            "HEAD",
            "LICENSE",
            HA,
            "esphome/",
        ],
        cwd=ROOT,
    )
    with ZipFile(io.BytesIO(data)) as source:
        license_data = source.read("LICENSE")
        manager = {"LICENSE": license_data}
        esp = {"LICENSE": license_data}
        for path in source.namelist():
            if path.endswith("/"):
                continue
            if path.startswith(HA):
                name = path.removeprefix(HA)
                if re.fullmatch(
                    r"[\w]+\.py|(?:panel|android)\.js|node\.txt|manifest\.json|strings\.json|translations/[\w-]+\.json|brand/[\w.-]+\.png",
                    name,
                ):
                    manager[name] = source.read(path)
                else:
                    raise ValueError(f"Unexpected integration file: {path}")
            if path.startswith("esphome/"):
                name = path.removeprefix("esphome/")
                if re.fullmatch(
                    r"README\.md|[\w-]+\.example\.yaml|components/(body_smart|withings_manager)/\w+\.(py|h|cpp)",
                    name,
                ):
                    esp[name] = source.read(path)
                else:
                    raise ValueError(f"Unexpected ESPHome file: {path}")

    version = json.loads(manager["manifest.json"])["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Invalid manifest version")
    tag = f"v{version}"
    if os.getenv("GITHUB_REF_TYPE") == "tag" and os.getenv("GITHUB_REF_NAME") != tag:
        raise ValueError(f"Expected tag {tag}")
    for files, required in (
        (
            manager,
            {
                "__init__.py",
                "panel.js",
                "android.js",
                "android.py",
                "detection.py",
                "migration.py",
                "node_package.py",
                "people.py",
                "scales.py",
                "node.txt",
                "translations/cs.json",
                "translations/en.json",
            },
        ),
        (
            esp,
            {
                "components/body_smart/__init__.py",
                "components/withings_manager/__init__.py",
                "components/body_smart/radio.h",
                "components/body_smart/target.h",
                "components/withings_manager/discovery.h",
                "components/withings_manager/models.h",
                "first-reading.example.yaml",
                "body-smart.example.yaml",
            },
        ),
    ):
        if missing := required - files.keys():
            raise ValueError(f"Missing package files: {sorted(missing)}")
    base = f"https://github.com/rkotulan/ha-withings-local-manager/blob/{tag}/"
    esp["README.md"] = (
        esp["README.md"]
        .replace(b"../README.md#", (base + "README.md#").encode())
        .replace(b"../LICENSE", b"LICENSE")
    )

    destination.mkdir(parents=True, exist_ok=False)
    sums = []
    for stem, files in (
        ("withings-local-manager", manager),
        ("body-smart-esphome", esp),
    ):
        target = destination / f"{stem}-{version}.zip"
        archive(target, files)
        sums.append(
            f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {target.name}\n"
        )
    (destination / "SHA256SUMS.txt").write_text(
        "".join(sums), encoding="ascii", newline="\n"
    )


if __name__ == "__main__":
    package(Path(sys.argv[1]))
