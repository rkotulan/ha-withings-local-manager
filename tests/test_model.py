"""Run with python -m unittest discover -s tests."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "withings_local_manager"
    ),
)
from model import (
    AUTO_LIMIT,
    FORMAT,
    MANUAL_LIMIT,
    Invalid,
    check_state,
    initial,
    transition,
)

SAMPLE = {
    "name": "Test",
    "initials": "ABC",
    "birth_date": "",
    "sex": "unspecified",
    "height_cm": 172,
    "weight_kg": 72.5,
    "screens": ["weight", "heart_rate"],
}


class TestProfilePlans(unittest.TestCase):
    def setUp(self):
        self.state = initial()

    def apply(self, action, **kw):
        old = deepcopy(self.state)
        updated = transition(
            self.state, dict(action=action, revision=self.state["revision"], **kw)
        )
        self.assertEqual(self.state, old)
        check_state(updated)
        self.state = updated

    def test_edit_restore_and_redo(self):
        self.apply("add", data=SAMPLE)
        ident = self.state["profiles"][0]["id"]
        self.apply("edit", target=ident, data=dict(SAMPLE, screens=["weight"]))
        self.assertEqual(self.state["profiles"][0]["id"], ident)
        self.apply("restore", target=self.state["backups"][0]["id"])
        self.assertEqual(self.state["profiles"][0]["screens"], SAMPLE["screens"])
        self.apply("restore", target=self.state["backups"][0]["id"])
        self.assertEqual(self.state["profiles"][0]["screens"], ["weight"])
        self.apply("delete", target=ident)
        self.assertEqual(self.state["profiles"], [])
        self.apply("restore", target=self.state["backups"][0]["id"])
        self.assertEqual(self.state["profiles"][0]["id"], ident)

    def test_stale_tab(self):
        stale = self.state["revision"]
        self.apply("add", data=SAMPLE)
        with self.assertRaisesRegex(Invalid, "stale"):
            transition(self.state, {"action": "backup", "revision": stale})

    def test_bad_values(self):
        for changes in (
            {"initials": "A BC"},
            {"screens": []},
            {"screens": ["heart_rate", "weight"]},
            {"height_cm": True},
            {"weight_kg": float("inf")},
            {"weight_kg": float("nan")},
            {"screens": ["weight", "weight"]},
            {"screens": ["weight", "unsupported"]},
            {"birth_date": "2025-02-29"},
            {"birth_date": "2999-01-01"},
            {"secret": "not allowed"},
            {"name": " "},
            {"id": "1234"},
            {"name": "\n"},
        ):
            with self.subTest(fields=changes), self.assertRaises(Invalid):
                self.apply("add", data=dict(SAMPLE, **changes))

    def test_limits_and_duplicate(self):
        self.apply("add", data=SAMPLE)
        with self.assertRaisesRegex(Invalid, "duplicate"):
            self.apply("add", data=SAMPLE)
        for i in range(7):
            self.apply("add", data=dict(SAMPLE, initials=str(i)))
        with self.assertRaises(Invalid):
            self.apply("add", data=dict(SAMPLE, initials="ZZZ"))

    def test_json_round_trip_and_rejection(self):
        self.apply("add", data=SAMPLE)
        doc = {"format": FORMAT, "profiles": deepcopy(self.state["profiles"])}
        self.apply("delete", target=doc["profiles"][0]["id"])
        self.apply("import", data=doc)
        self.assertEqual(doc["profiles"], self.state["profiles"])
        for bad in [
            dict(doc, format="other"),
            dict(doc, profiles=[*doc["profiles"]] * 2),
            dict(doc, extra=True),
            dict(doc, profiles=None),
        ]:
            with self.assertRaises(Invalid):
                self.apply("import", data=bad)
        self.assertEqual(doc["profiles"], self.state["profiles"])

    def test_retention(self):
        for _ in range(MANUAL_LIMIT):
            self.apply("backup")
        target = self.state["backups"][0]["id"]
        with self.assertRaisesRegex(Invalid, "limit"):
            self.apply("backup")
        self.apply("add", data=SAMPLE)
        for i in range(AUTO_LIMIT + 5):
            self.apply(
                "edit",
                target=self.state["profiles"][0]["id"],
                data=dict(SAMPLE, name=str(i)),
            )
        self.assertEqual(len(self.state["backups"]), AUTO_LIMIT + MANUAL_LIMIT)
        self.apply("delete_backup", target=target)
        self.apply("backup")
        self.assertEqual(len(self.state["backups"]), AUTO_LIMIT + MANUAL_LIMIT)
