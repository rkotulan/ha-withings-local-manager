"""Body Smart profile transaction controller for ESPHome."""

import esphome.codegen as cg
import esphome.config_validation as cv
from esphome.const import CONF_ID

DEPENDENCIES = ["api"]
AUTO_LOAD = ["json"]
wm = cg.esphome_ns.namespace("withings_manager")
Manager = wm.class_("Manager", cg.Component)
CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(Manager),
        cv.Required("access"): cv.All(cv.string_strict, cv.Length(min=32, max=96)),
    }
).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    cg.add(var.set_access(config["access"]))
