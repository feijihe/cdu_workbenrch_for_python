from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict, Any
import yaml
from app.models.Sensor import PressureSensor


class Pressure(Plugin):
    name = "Pressures"
    is_sensor = True
    sensors: Dict[str, PressureSensor] = {}
    computed_sensors: Dict[str, str] = {}
    SensorClass = PressureSensor

    def __init__(self, properties: Dict[str, Any], config: Dict[str, Any]):
        super().__init__(properties, config)
        self.names = ["Supply_Pressure_P1", "Supply_Pressure_P2"]
