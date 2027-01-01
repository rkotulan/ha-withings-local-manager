"""Ledger invariants without a running Home Assistant."""

import sys
import types
import unittest
from copy import deepcopy
from pathlib import Path

pkg = types.ModuleType("manager_records")
pkg.__path__ = [
    str(
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "withings_local_manager"
    )
]
sys.modules[pkg.__name__] = pkg
from manager_records.model import Invalid
from manager_records.records import FORMAT, move, projected, pulse_status, restore


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.at = 1700000000
        self.key = str(self.at)
        self.data = {"a": {"rows": {self.key: [72, 10] + [None] * 9}, "excluded": []}}
        self.people = {"a", "b"}

    def test_pulse_is_an_observation_not_a_transfer_result(self):
        row = self.data["a"]["rows"][self.key]
        profile = {"id": "a", "screens": ["weight", "heart_rate"]}
        link = {"base": {"profiles": [profile]}}
        self.assertEqual(pulse_status(link, "a", row)["state"], "missing")
        self.assertIsNone(pulse_status(link, "guest", row))
        self.assertEqual(pulse_status(link, "b", row)["setting"], "unknown")
        for flag in ("screens_unconfirmed", "local_only", "pending"):
            self.assertEqual(pulse_status({**link, flag: True}, "a", row)["setting"], "unknown")
        profile["screens"] = ["weight", "fat_mass"]
        row[5] = 0
        self.assertEqual(pulse_status(link, "a", row), {"state":"missing","setting":"off"})
        profile["screens"].append("heart_rate")
        self.assertEqual(pulse_status(link, "a", row), {"state":"missing","setting":"on"})
        row[5] = 72
        self.assertEqual(pulse_status(link, "a", row), {"state": "received", "bpm": 72})

    def test_move_masks_and_undo(self):
        changed = move(self.data, "a", self.at, "b", self.people)
        self.assertIn(self.at, projected(changed, "a")[1])
        self.assertEqual(projected(changed, "b")[0][self.key], [72] + [None] * 10)
        undone = move(changed, "a", self.at, "", self.people)
        self.assertEqual(projected(undone, "a"), projected(self.data, "a"))
        self.assertFalse(projected(undone, "b")[0])

    def test_pulse_archive(self):
        wait = {"a": {"rows": {}, "excluded": [], "pulses": {self.key: 73}}}
        archive = {"format": FORMAT, "data": wait}
        restored, count = restore(self.data, archive, self.people)
        self.assertEqual(count, 0)
        self.assertEqual(restored["a"]["rows"][self.key][5], 73)
        restored, count = restore(wait, {"format": FORMAT, "data": self.data}, self.people)
        self.assertEqual(count, 1)
        self.assertEqual(restored["a"]["rows"][self.key][5], 73)
        self.assertNotIn("pulses", restored["a"])
        for invalid in (False, 0, -1, "77", float("inf")):
            wait["a"]["pulses"][self.key] = invalid
            with self.assertRaises(Invalid):
                restore({}, archive, self.people)

    def test_conflict_is_atomic(self):
        bad = deepcopy(self.data)
        bad["a"]["rows"][self.key][0] = 60
        with self.assertRaises(Invalid):
            restore(self.data, {"format": FORMAT, "data": bad}, self.people)
        self.assertEqual(self.data["a"]["rows"][self.key][0], 72)
        with self.assertRaises(Invalid):
            restore({}, {"format": FORMAT, "data": self.data}, {"b"})

    def test_late_original_wins_after_restore(self):
        changed = move(self.data, "a", self.at, "b", self.people)
        with self.assertRaises(Invalid):
            restore(
                {"b": self.data["a"]}, {"format": FORMAT, "data": changed}, self.people
            )
        changed["b"] = {"rows": {self.key: [71] + [None] * 10}, "excluded": []}
        restored, n = restore({}, {"format": FORMAT, "data": changed}, self.people)
        self.assertEqual(n, 2)
        self.assertEqual(projected(restored, "b")[0][self.key][0], 71)
        with self.assertRaises(Invalid):
            move(restored, "b", self.at, "a", self.people)

    def test_duplicate_import_does_not_undo_correction(self):
        current = move(self.data, "a", self.at, "b", self.people)
        updated, n = restore(
            current, {"format": FORMAT, "data": self.data}, self.people
        )
        self.assertEqual((updated, n), (current, 0))
