from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml
from app.models.Sensor import FanSensor


class Fan(Plugin):
    name = "Fans"
    data = []
    sensors: Dict[str, FanSensor] = {}
    is_sensor = False
    can_write = True

    def __init__(self):
        super().__init__()
        with open('app/configuration/sensors/fan.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)

        self.init_sensors()

    def init_sensors(self):
        """初始化传感器"""
        for id, config in self.config['devices'].items():
            self.sensors[id] = FanSensor(id, config)

    def get_sensor_state(self) -> Dict:
        return {"Fans": [sensor.state for sensor in self.sensors.values()]}
