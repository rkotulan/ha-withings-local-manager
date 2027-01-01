"""Keep the panel, HA manifest, node template and ESP32 response in sync."""

import json
import unittest
from pathlib import Path


class ReleaseTest(unittest.TestCase):
    def test_published_version(self):
        root = Path(__file__).resolve().parents[1]
        manager = root / "custom_components/withings_local_manager"
        version = json.loads((manager / "manifest.json").read_text(encoding="utf-8"))[
            "version"
        ]
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        for path, marker in (
            (manager / "__init__.py", f'?v={version}"'),
            (manager / "node.txt", f"ref: v{version}\n"),
            (manager / "panel.js", f'const VERSION = "{version}";'),
            (manager / "panel.js", "GitHub · v${VERSION}<"),
            (
                root / "esphome/components/withings_manager/control.h",
                f'|{version}|") + WBS13::code',
            ),
            (root / "esphome/components/withings_manager/models.h", 'code = "WBS13"'),
            (root / "README.md", f"GitHub · v{version}"),
            (root / "README.cs.md", f"GitHub · v{version}"),
            (root / "esphome/README.md", f"ref: v{version}\n"),
        ):
            with self.subTest(path=path):
                self.assertIn(marker, path.read_text(encoding="utf-8"))
        # Older versions are also listed, so verify the first heading specifically.
        heading = (root / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(heading, f"# Withings Local Manager v{version}")
