"""Opt-in transfer of existing ESPHome sensors. Never edit HA storage files."""

import hashlib
import json
from pathlib import Path

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import entity_sources

from .const import DOMAIN
from .history import bindings
from .model import require
from .sensor import FIELDS
from .wizard import validate_address


def _read(directory):
    path = directory / f"{DOMAIN}_migration.json"
    if not path.is_file():
        return None
    plan = json.loads(path.read_text(encoding="utf-8-sig"))
    require(plan["format"] == "withings-entity-transfer/1")
    require(plan["direction"] in ("import", "restore"))
    return plan


def _check(plan, data, weights, entry_id):
    require(plan["manager"] == entry_id and plan["node"] == data["node"])
    require(not data.get("local_only") and not data.get("pending"))
    require(not data.get("screens_unconfirmed"))
    validate_address(plan["address"], plan["identity"])
    for k, field in (("scale_address", "address"), ("scale_identity", "identity")):
        require(k not in data or data[k] == plan[field], "wrong_scale")
    expected = {
        (p["id"], key)
        for p in data["base"]["profiles"]
        for key in FIELDS
        if len(p["screens"]) > 1 or key in ("weight", "measured_at")
    }
    rows = plan["entities"]
    require(expected and len(rows) == len(expected))
    require({(r["profile"], r["field"]) for r in rows} == expected)
    require(len({r["entity"] for r in rows}) == len(rows))
    require(len({r["unique"] for r in rows}) == len(rows))
    require(weights == {
        r["entity"]: r["profile"] for r in rows if r["field"] == "weight"
    })


async def apply_plan(hass, entry, bridge):
    """Run before sensor setup, with ESPHome unloaded. Replaying a plan is safe."""
    directory = Path(hass.config.path())
    plan = await hass.async_add_executor_job(_read, directory)
    if plan is None:
        return
    importing = plan["direction"] == "import"
    reg = er.async_get(hass)
    # The plan may remain in /config. A successful transfer must survive
    # later entity renames and deletions. Still retry a registry rollback.
    fingerprint = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    was_applied = bridge.data.get("completed_transfer") == fingerprint

    def already_moved(row):
        item = reg.async_get(row["uuid"])
        if item is None:
            return was_applied
        return (
            item.id == row["uuid"]
            and item.config_entry_id == (entry.entry_id if importing else plan["source"])
            and item.platform == (DOMAIN if importing else "esphome")
            and item.unique_id == (
                row["profile"] + "_" + row["field"] if importing else row["unique"]
            )
        )

    if (
        plan["manager"] == entry.entry_id
        and bool(bridge.data.get("native_sensors")) == importing
        and all(already_moved(row) for row in plan["entities"])
    ):
        return
    weights = await hass.async_add_executor_job(
        bindings, directory / f"{DOMAIN}_history.json"
    )
    _check(plan, bridge.data, weights, entry.entry_id)
    source = hass.config_entries.async_get_entry(plan["source"])
    require(source and source.domain == "esphome")
    moves, metadata = [], {}
    for row in plan["entities"]:
        eid = row["entity"]
        item = reg.async_get(eid)
        require(item and item.id == row["uuid"] and item.domain == "sensor")
        src = ("esphome", plan["source"], row["unique"], plan["device"])
        uid = row["profile"] + "_" + row["field"]
        dst = (DOMAIN, entry.entry_id, uid, None)
        current = (item.platform, item.config_entry_id, item.unique_id, item.device_id)
        require(current in (src, dst) and item.config_subentry_id is None)
        target = dst if importing else src
        if current != target:
            require(eid not in entity_sources(hass), "pending")
            require(reg.async_get_entity_id("sensor", target[0], target[2]) is None)
            moves.append((eid, current, target))
        state_class = (item.capabilities or {}).get("state_class")
        require(state_class in (None, "measurement"))
        require(item.original_device_class in (None, "weight", "timestamp"))
        metadata[uid] = {
            "class": item.original_device_class,
            "unit": item.unit_of_measurement,
            "measurement": state_class == "measurement",
        }

    updated = dict(bridge.data, completed_transfer=fingerprint)
    if importing:
        updated.update(native_sensors=True, sensor_metadata=metadata,
                       scale_address=plan["address"], scale_identity=plan["identity"])
    else:
        updated.pop("sensor_metadata", None)
        updated.pop("native_sensors", None)
    if not moves and updated == bridge.data:
        return

    def transfer(eid, target):
        platform, owner, unique, device = target
        reg.async_update_entity_platform(
            eid, platform, new_config_entry_id=owner, new_unique_id=unique,
            new_device_id=device,
        )

    completed = []
    try:
        for eid, current, target in moves:
            transfer(eid, target)
            completed.append((eid, current))
        await bridge.commit(updated)
    except BaseException:
        for eid, original in reversed(completed):
            transfer(eid, original)
        raise
