"""AirCard 770S hardware for ESPHome's host platform: screen, touch, backlight, power key and the side rail."""
import esphome.codegen as cg
from esphome.components import display, font
import esphome.config_validation as cv
from esphome.const import CONF_ID

aircard_ns = cg.esphome_ns.namespace("aircard")

FbDisplay = aircard_ns.class_("FbDisplay", display.Display, cg.Component)
Rail = aircard_ns.class_("Rail", display.Display, cg.Component)
CONFIG_SCHEMA = cv.Schema({
    cv.GenerateID(): cv.declare_id(Rail),
    cv.Required("screen"): cv.use_id(FbDisplay),
    cv.Required("icons"): cv.use_id(font.Font),
}).extend(cv.polling_component_schema("never"))


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    cg.add(var.set_screen(await cg.get_variable(config["screen"])))
    cg.add(var.set_icons(await cg.get_variable(config["icons"])))
