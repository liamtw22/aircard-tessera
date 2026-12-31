import esphome.codegen as cg
from esphome.components import output
import esphome.config_validation as cv
from esphome.const import CONF_ID

from . import aircard_ns


def part(name):
    return output.FLOAT_OUTPUT_SCHEMA.extend(
        {cv.Required(CONF_ID): cv.declare_id(aircard_ns.class_(name, output.FloatOutput, cg.Component))}
    ).extend(cv.COMPONENT_SCHEMA)


CONFIG_SCHEMA = cv.typed_schema({"backlight": part("Backlight"), "led": part("Led")}, default_type="backlight")


async def to_code(config):
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    await output.register_output(var, config)
