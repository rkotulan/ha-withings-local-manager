"""Check Home Assistant's integration setup translations."""

import json
import unittest
from pathlib import Path

COMPONENT = (
    Path(__file__).resolve().parents[1] / "custom_components" / "withings_local_manager"
)


def phrases(path):
    def flatten(obj, prefix=""):
        for key, value in obj.items():
            name = f"{prefix}.{key}"
            if isinstance(value, dict):
                yield from flatten(value, name)
            else:
                yield name, value.strip()

    return dict(flatten(json.loads(path.read_text(encoding="utf-8"))))


class TestLanguages(unittest.TestCase):
    def test_setup_translations(self):
        default = phrases(COMPONENT / "strings.json")
        self.assertIn(".config.step.user.description", default)
        self.assertIn(".config.abort.already_configured", default)
        for language in ("cs", "en"):
            with self.subTest(language=language):
                labels = phrases(COMPONENT / "translations" / f"{language}.json")
                self.assertEqual(default.keys(), labels.keys())
                self.assertTrue(all(labels.values()))
                if language == "en":
                    self.assertEqual(default, labels)
