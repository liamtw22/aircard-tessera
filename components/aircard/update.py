import esphome.codegen as cg
from esphome.components import update
import esphome.config_validation as cv
from esphome.const import CONF_VERSION

from . import aircard_ns

DEPENDENCIES = ["api"]
Updater = aircard_ns.class_("Updater", update.UpdateEntity, cg.PollingComponent)
CONFIG_SCHEMA = (
    update.update_schema(Updater, device_class="firmware")
    .extend({cv.Required(CONF_VERSION): cv.string_strict, cv.Required("release_url"): cv.string})
    .extend(cv.polling_component_schema("1h"))
)


async def to_code(config):
    var = await update.new_update(config)
    cg.add(var.set_version(config[CONF_VERSION], config["release_url"]))
    await cg.register_component(var, config)
