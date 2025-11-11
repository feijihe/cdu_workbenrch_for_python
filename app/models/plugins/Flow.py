from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict, Any
import yaml
from app.models.Sensor import FlowSensor


class Flow(Plugin):
    name = "Flows"
    is_sensor = True
    sensors: Dict[str, FlowSensor] = {}
    computed_sensors: Dict[str, str] = {}
    SensorClass = FlowSensor

    def __init__(self, properties: Dict[str, Any], config: Dict[str, Any]):
        super().__init__(properties, config)
