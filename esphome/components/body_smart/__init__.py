# SPDX-License-Identifier: MIT
"""Body Smart WBS13 client and isolated installation state reader."""

import base64

import esphome.codegen as cg
import esphome.final_validate as fv
from esphome.core import CORE
import esphome.config_validation as cv
from esphome.const import CONF_ID

from esphome.components import ble_client, esp32_ble_tracker, sensor, text_sensor, withings_manager

DEPENDENCIES = ["ble_client", "withings_manager", "esp32_ble_tracker"]
AUTO_LOAD = ["sensor", "text_sensor"]
BodySmart = cg.esphome_ns.namespace("body_smart").class_(
    "BodySmart", cg.Component, ble_client.BLEClientNode, esp32_ble_tracker.ESPBTDeviceListener
)

# Keep the indices aligned with METRICS in protocol.h
METRICS = {
    "weight": ("kg", 2),
    "fat_mass": ("kg", 2),
    "muscle_mass": ("kg", 2),
    "water": ("kg", 2),
    "bone_mass": ("kg", 2),
    "heart_rate": ("bpm", 0),
    "visceral_fat": ("", 1),
    "bmr": ("kcal/day", 0),
    "metabolic_age": ("y", 0),
    "fat_ratio": ("%", 1),
    "fat_free_mass": ("kg", 2),
}
MEMBER = cv.Schema(
    {
        cv.Required("user_id"): cv.int_range(min=1, max=0xFFFFFFFE),
        cv.Optional("ignore_timestamp", default=0): cv.uint32_t,
        cv.Optional("measured_at"): text_sensor.text_sensor_schema(),
        **{
            (cv.Required if name == "weight" else cv.Optional)(
                name
            ): sensor.sensor_schema(
                unit_of_measurement=unit,
                accuracy_decimals=digits,
                state_class="measurement",
            )
            for name, (unit, digits) in METRICS.items()
        },
    }
)


def validate_key_transport(config):
    if config["address_from_ha"]:
        clients = fv.full_config.get().get("ble_client", [])
        if not any(
            str(client["id"]) == str(config["ble_client_id"])
            and str(client["mac_address"]) == "00:00:00:00:00:00"
            and not client["auto_connect"] for client in clients
        ):
            raise cv.Invalid("address_from_ha needs an idle BLE client with a zero address")
    if config["allow_key_update"]:
        api = fv.full_config.get().get("api") or {}
        if not (api.get("encryption") or {}).get("key"):
            raise cv.Invalid("allow_key_update requires a configured api.encryption.key")
    return config


FINAL_VALIDATE_SCHEMA = validate_key_transport


def validate_members(config):
    if config["allow_takeover"] and not (config["learn_members"] and config["address_from_ha"]):
        raise cv.Invalid("allow_takeover requires learn_members and address_from_ha")
    if config["provision_key"] and (
        not config["allow_pairing"] or not config["allow_key_update"]
        or "association_key" in config or config["inspect_only"]
        or config["learn_members"] or config["managed_members"]
    ):
        raise cv.Invalid("provision_key requires allow_pairing and allow_key_update, without a compiled key, inspection, learning or managed members")
    if config["address_from_ha"] and (
        not config["allow_key_update"] or "association_key" in config
        or "device_address" in config or config["inspect_only"]
    ):
        raise cv.Invalid("address_from_ha requires managed key storage and no static identity or key")
    has_key = "association_key" in config or config["allow_key_update"]
    if config["managed_members"]:
        if (not config["address_from_ha"] or not config["store_history"]
                or config["learn_members"] or "members" in config):
            raise cv.Invalid("managed_members needs address_from_ha and store_history without static or learning mode")
        return config
    if config["learn_members"]:
        if (
            not has_key or "members" in config
            or not config["store_history"] or config["inspect_only"]
            or config["allow_settings"] or config["allow_screens"]
            or config["persist_history"]
        ):
            raise cv.Invalid("learn_members requires a key source and RAM history, without static members, inspection or settings writes")
        return config
    if config["inspect_only"]:
        if has_key or "members" in config or any(
            config[k] for k in ("allow_pairing", "allow_screens", "allow_settings", "store_history", "persist_history")
        ):
            raise cv.Invalid("inspect_only excludes association keys, members, pairing completion, writes and history")
        return config
    if not has_key or "members" not in config:
        raise cv.Invalid("Normal operation requires association_key or allow_key_update, and members")
    if config["persist_history"] and not config["store_history"]:
        raise cv.Invalid("persist_history requires store_history")
    if len({m["user_id"] for m in config["members"]}) != len(config["members"]):
        raise cv.Invalid("Each device user ID must occur only once")
    return config


CONFIG_SCHEMA = cv.All(
    cv.Schema(
        {
            cv.GenerateID(): cv.declare_id(BodySmart),
            cv.Required("manager_id"): cv.use_id(withings_manager.Manager),
            cv.Optional("allow_pairing", default=False): cv.boolean,
            cv.Optional("allow_screens", default=False): cv.boolean,
            cv.Optional("allow_settings", default=False): cv.boolean,
            cv.Optional("store_history", default=False): cv.boolean,
            cv.Optional("persist_history", default=False): cv.boolean,
            cv.Optional("device_address"): cv.mac_address,
            cv.Optional("address_from_ha", default=False): cv.boolean,
            cv.Optional("inspect_only", default=False): cv.boolean,
            cv.Optional("learn_members", default=False): cv.boolean,
            cv.Optional("allow_takeover", default=False): cv.boolean,
            cv.Optional("managed_members", default=False): cv.boolean,
            cv.Optional("allow_key_update", default=False): cv.boolean,
            cv.Optional("provision_key", default=False): cv.boolean,
            cv.Optional("association_key"): cv.All(
                cv.string_strict, cv.Length(min=32, max=32)
            ),
            cv.Optional("members"): cv.All(
                cv.ensure_list(MEMBER), cv.Length(min=1, max=8)
            ),
            cv.Optional("status"): text_sensor.text_sensor_schema(),
        }
    )
    .extend(cv.COMPONENT_SCHEMA)
    .extend(ble_client.BLE_CLIENT_SCHEMA)
    .extend(esp32_ble_tracker.ESP_BLE_DEVICE_SCHEMA),
    validate_members,
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    await ble_client.register_ble_node(var, config)
    await esp32_ble_tracker.register_ble_device(var, config)
    if config["store_history"]:
        cg.add((await cg.get_variable(config["manager_id"])).enable_history())
    if config["persist_history"]:
        cg.add((await cg.get_variable(config["manager_id"])).enable_persistence())
    cg.add(
        var.configure(
            await cg.get_variable(config["manager_id"]),
            config.get("association_key", ""),
            config["allow_pairing"],
            config["allow_screens"],
            config["allow_settings"],
            str(config["device_address"]).upper() if "device_address" in config else "",
        )
    )
    if config["allow_key_update"]:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        # The scale credential is never needed by the compiler in managed mode.
        secret = base64.b64decode(CORE.config["api"]["encryption"]["key"], validate=True)
        wrapping = HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                        info=b"withings_local_manager/nvs/v1").derive(secret)
        cg.add_define("USE_WLM_KEY_STORE")
        cg.add(var.enable_key_update(wrapping.hex()))
    if config["inspect_only"]:
        cg.add(var.enable_inspection())
    if config["address_from_ha"]:
        cg.add(var.enable_managed_address())
    if config["learn_members"]:
        cg.add((await cg.get_variable(config["manager_id"])).enable_learning())
    if config["allow_takeover"]:
        cg.add((await cg.get_variable(config["manager_id"])).enable_takeover())
    if config["managed_members"]:
        cg.add((await cg.get_variable(config["manager_id"])).enable_managed_members())
    if config["provision_key"]:
        cg.add(var.enable_provisioning())
        cg.add((await cg.get_variable(config["manager_id"])).enable_provisioning())
    if "status" in config:
        cg.add(var.set_status(await text_sensor.new_text_sensor(config["status"])))
    for i, member in enumerate(config.get("members", [])):
        cg.add(var.add_user(member["user_id"], member["ignore_timestamp"]))
        if "measured_at" in member:
            cg.add(
                var.set_clock(
                    i, await text_sensor.new_text_sensor(member["measured_at"])
                )
            )
        for index, name in enumerate(METRICS):
            if name in member:
                cg.add(var.set_metric(i, index, await sensor.new_sensor(member[name])))
