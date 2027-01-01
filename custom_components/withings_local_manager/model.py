"""Local WBS13 profile plans. No wire data, device credentials or measurements."""

import math
import re
from copy import deepcopy
from datetime import UTC, date, datetime
from uuid import uuid4

FORMAT = "withings-local-manager/1"
SCREENS = ("weight", "fat_mass", "muscle_mass", "visceral_fat", "heart_rate")
PROFILE_FIELDS = {
    "id",
    "name",
    "initials",
    "birth_date",
    "sex",
    "height_cm",
    "weight_kg",
    "screens",
}
MAX_PROFILES = 8
AUTO_LIMIT = 20
MANUAL_LIMIT = 10


class Invalid(ValueError):
    """Stable error code, without submitted personal data."""


def require(condition, code="invalid"):
    if not condition:
        raise Invalid(code)


def validate_profiles(profiles):
    """Return a detached copy, rejecting ambiguous identities and unknown fields."""
    require(isinstance(profiles, list) and len(profiles) <= MAX_PROFILES)
    ids, initials = set(), set()
    for p in profiles:
        require(isinstance(p, dict) and p.keys() == PROFILE_FIELDS)
        for key in ("id", "name", "initials", "birth_date", "sex"):
            require(isinstance(p[key], str))
        require(re.fullmatch(r"[a-f0-9]{32}", p["id"]) and p["id"] not in ids)
        ids.add(p["id"])
        name = p["name"]
        require(0 < len(name) <= 40 and name == name.strip() and name.isprintable())
        require(re.fullmatch("[A-Z0-9]{1,3}", p["initials"]))
        require(p["initials"] not in initials, "duplicate")
        initials.add(p["initials"])
        require(p["sex"] in ("male", "female", "unspecified"))
        if p["birth_date"]:
            try:
                dob = date.fromisoformat(p["birth_date"])
            except ValueError:
                raise Invalid("date") from None
            require(dob.isoformat() == p["birth_date"] and dob <= date.today(), "date")
        for field in ("height_cm", "weight_kg"):
            v = p[field]
            require(type(v) in (float, int) and 0 < v <= 300 and math.isfinite(v))
        screens = p["screens"]
        require(isinstance(screens, list) and screens and screens[0] == "weight")
        require(
            all(s in SCREENS for s in screens) and len(set(screens)) == len(screens)
        )
    return deepcopy(profiles)


def initial():
    return {"revision": uuid4().hex, "profiles": [], "backups": []}


def check_state(state):
    require(
        isinstance(state, dict)
        and state.keys() - {"review_required", "prepared"} == {"profiles", "backups", "revision"}
        and state.get("review_required", True) is True
    )
    require(isinstance(state["revision"], str) and isinstance(state["backups"], list))
    validate_profiles(state["profiles"])
    require(isinstance(state.get("prepared", []), list)
            and all(pid in {p["id"] for p in state["profiles"]} for pid in state.get("prepared", [])))
    ids = set()
    for saved in state["backups"]:
        require(
            isinstance(saved, dict)
            and saved.keys() == {"id", "created", "kind", "profiles"}
        )
        require(
            isinstance(saved["id"], str)
            and re.fullmatch("[a-f0-9]{32}", saved["id"])
            and saved["id"] not in ids
        )
        ids.add(saved["id"])
        require(
            saved["kind"] in ("manual", "auto") and isinstance(saved["created"], str)
        )
        validate_profiles(saved["profiles"])


def snapshot(state, kind):
    items = state["backups"]
    same = [b for b in items if b["kind"] == kind]
    if kind == "manual":
        require(len(same) < MANUAL_LIMIT, "limit")
    elif len(same) >= AUTO_LIMIT:
        items.remove(same[-1])
    items.insert(
        0,
        {
            "kind": kind,
            "created": datetime.now(UTC).isoformat(),
            "id": uuid4().hex,
            "profiles": deepcopy(state["profiles"]),
        },
    )


def transition(current, request, *, scale_backup=None, readers=None):
    """Apply one revision-checked operation. Callers persist before publishing."""
    require(request.get("revision") == current["revision"], "stale")
    state = deepcopy(current)
    action = request["action"]
    profiles = state["profiles"]
    if action == "backup":
        snapshot(state, "manual")
    elif action == "delete_backup":
        target = next(
            (b for b in state["backups"] if b["id"] == request.get("target")), None
        )
        require(target is not None)
        state["backups"].remove(target)
    else:
        if action == "restore":
            # Never persist the protected snapshot among removable HA drafts.
            source = state["backups"]
            if scale_backup:
                source = [scale_backup, *source]
            target = next((b for b in source if b["id"] == request.get("target")), None)
            require(target is not None, "stale")
            changed = validate_profiles(target["profiles"])
        elif action == "import":
            doc = request.get("data")
            require(
                isinstance(doc, dict)
                and doc.keys() == {"format", "profiles"}
                and doc["format"] == FORMAT
            )
            changed = validate_profiles(doc["profiles"])
        elif action == "edit_reader":
            pid = request.get("target")
            require(readers and pid in readers and all(p["id"] != pid for p in profiles), "stale")
            item = request.get("data")
            require(isinstance(item, dict) and "id" not in item)
            changed = validate_profiles([*profiles, dict(item, id=pid)])
        elif action == "add":
            item = request.get("data")
            require(isinstance(item, dict) and "id" not in item)
            changed = validate_profiles([*profiles, dict(item, id=uuid4().hex)])
        elif action in ("edit", "delete"):
            changed = deepcopy(profiles)
            index = next(
                (i for i, p in enumerate(profiles) if p["id"] == request.get("target")),
                None,
            )
            require(index is not None)
            if action == "delete":
                changed.pop(index)
            else:
                item = request.get("data")
                require(isinstance(item, dict) and "id" not in item)
                changed[index] = dict(item, id=profiles[index]["id"])
                validate_profiles(changed)
        else:
            raise Invalid("invalid")
        if request.get("prepare_member"):
            require(action in ("edit", "edit_reader") and not request.get("sync"))
            member = next(p for p in changed if p["id"] == request["target"])
            require(member["birth_date"] and member["sex"] != "unspecified", "details")
            if member["id"] not in state.setdefault("prepared", []):
                state["prepared"].append(member["id"])
        elif action in ("restore", "import"):
            state.pop("prepared", None)
        elif action in ("edit", "delete") and request["target"] in state.get("prepared", []):
            state["prepared"].remove(request["target"])
        if profiles == changed and state == current:
            return current
        if profiles != changed:
            snapshot(state, "auto")
        state["profiles"] = changed
        if action in ("delete", "restore", "import"):
            state["review_required"] = True
    state["revision"] = uuid4().hex
    return state
