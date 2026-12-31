import esphome.codegen as cg
from esphome.components import binary_sensor
import esphome.config_validation as cv

from . import aircard_ns

PowerKey = aircard_ns.class_("PowerKey", binary_sensor.BinarySensor, cg.Component)
CONFIG_SCHEMA = binary_sensor.binary_sensor_schema(PowerKey).extend(cv.COMPONENT_SCHEMA)


async def to_code(config):
    var = await binary_sensor.new_binary_sensor(config)
    await cg.register_component(var, config)
