import esphome.codegen as cg
from esphome.components import display
import esphome.config_validation as cv
from esphome.const import CONF_ID, PLATFORM_HOST

from . import aircard_ns

FbDisplay = aircard_ns.class_("FbDisplay", display.Display, cg.Component)
CONFIG_SCHEMA = cv.All(
    display.FULL_DISPLAY_SCHEMA.extend({cv.GenerateID(): cv.declare_id(FbDisplay)}),
    cv.only_on(PLATFORM_HOST),
)


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await display.register_display(var, config)
    await display.add_writer(var, config)
