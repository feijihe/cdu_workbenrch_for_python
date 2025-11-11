from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict, Any
import yaml
from app.models.Sensor import TemperatureSensor
import re


class Temperature(Plugin):
    name = "Temperatures"
    is_sensor = True
    sensors: Dict[str, TemperatureSensor] = {}
    computed_sensors: Dict[str, str] = {}
    SensorClass = TemperatureSensor

    def __init__(self, properties: Dict[str, Any], config: Dict[str, Any]):
        super().__init__(properties, config)
        self.init_config()
    
    def init_config(self):
        computed_devices = self.config.get('computed_devices', None)
        if computed_devices != None:
            for id, config in computed_devices.items():
                expression = config.get('value', {}).get('expression', None) # (Supply_Temperature_T1.value + Supply_Temperature_T2.value) / 2
                if expression == None:
                    continue
                self.computed_sensors[id] = expression
