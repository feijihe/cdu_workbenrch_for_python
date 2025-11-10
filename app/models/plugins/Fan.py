from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict, Any
import yaml
from app.models.Sensor import FanSensor


class Fan(Plugin):
    name = "Fans"
    data = []
    sensors: Dict[str, FanSensor] = {}
    is_sensor = False
    can_write = True
    computed_sensors: Dict[str, str] = {}
    SensorClass = FanSensor

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

        self.init_sensors()

    def get_sensor_state(self) -> Dict:
        return {"Fans": [sensor.state for sensor in self.sensors.values()]}
