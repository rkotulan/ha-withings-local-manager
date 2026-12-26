"""Exercise the settings codec without importing Home Assistant."""

import sys
import types
import unittest
from copy import deepcopy
from pathlib import Path

pkg = types.ModuleType("manager_codec")
pkg.__path__ = [
    str(
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "withings_local_manager"
    )
]
sys.modules[pkg.__name__] = pkg
from manager_codec.model import Invalid
from manager_codec.roster import build, encode


class CodecTest(unittest.TestCase):
    def setUp(self):
        self.p = {
            "id": "a" * 32,
            "name": "Test",
            "initials": "ABC",
            "birth_date": "1990-01-02",
            "sex": "female",
            "height_cm": 170,
            "weight_kg": 70,
            "screens": ["weight"],
        }
        self.base = {
            "profiles": [self.p],
            "users": [{"id": 1, "sn": "ABC", "fn": "Original", "metadata": [12]}],
        }

    def plan(self, profiles, archive=None):
        return build(self.base, profiles, "UTC", 1800000000, archive)

    def test_screens(self):
        self.assertEqual(self.plan([self.p]), ("same", self.base))
        self.assertEqual(
            encode(self.base, False),
            "01050c001a05160012000000420000000100000000000000000b0101000000",
        )
        mode, b = self.plan([{**self.p, "screens": ["weight", "heart_rate"]}])
        self.assertEqual(mode, "screens")
        self.assertEqual(b["users"], self.base["users"])
        self.assertTrue(encode(b, True).endswith(encode(b, False)))

    def test_stable_ids(self):
        old = deepcopy(self.base)
        new = {**self.p, "id": "b" * 32, "name": "Žofie", "initials": "Z"}
        mode, b = self.plan([{**self.p, "height_cm": 188}, new])
        self.assertEqual(mode, "profiles")
        first, second = b["users"]
        self.assertEqual(first, {**old["users"][0], "ht": 1.88})
        self.assertNotEqual(second["id"], 1)
        self.assertEqual(second["fn"], "Zofie")
        self.assertEqual(
            self.plan([self.p, new], {new["id"]: [new, second]})[1]["users"][1], second
        )
        self.assertEqual(old, self.base)

    def test_mismatch(self):
        for profiles in (
            [],
            [{**self.p, "id": "b" * 32}],
            [{**self.p, "weight_kg": 201}],
            [{**self.p, "sex": "unspecified"}],
        ):
            with self.assertRaises(Invalid):
                self.plan(profiles)
