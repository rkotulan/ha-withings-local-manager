"""Pass synthetic settings from the HA encoder to the offline C++ client."""

import subprocess
import sys
from pathlib import Path

from test_roster import encode


def run(binary: Path) -> None:
    for count in (1, 5, 8):
        members = []
        users = []
        for i in range(count):
            initials = f"P{i}"
            screens = ["weight"]
            if count != 5 or i in (0, 2):
                screens.extend(
                    ["heart_rate", "fat_mass", "muscle_mass", "visceral_fat"]
                )
            members.append(
                {
                    "id": f"{i + 1:032x}",
                    "initials": initials,
                    "name": f"Example {i}",
                    "birth_date": "",
                    "height_cm": 172,
                    "weight_kg": 70,
                    "sex": "unspecified",
                    "screens": screens,
                }
            )
            users.append(
                {"id": 101 + i, "sn": initials, "fn": f"Example {i}", "ft": []}
            )
        for include_users in (False, True):
            wire = encode({"profiles": members, "users": users}, include_users)
            result = subprocess.run(
                [str(binary.resolve()), "--replay"],
                input=wire + "\n",
                text=True,
                capture_output=True,
                check=True,
                timeout=10,
            )
            assert "PASS simulated ACKs" in result.stdout
            assert ("for 0 user packets" in result.stdout) != include_users
            packets = (sum(len(m["screens"]) for m in members) + 7) // 8
            assert f"and {packets} screen packets" in result.stdout
        print(f"PASS {count} profiles, full and screen-only transfer")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
