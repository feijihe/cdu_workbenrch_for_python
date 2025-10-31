from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml
from app.models.Sensor import PumpSensor


class Pump(Plugin):
    name = "Pumps"
    is_sensor = False
    sensors: Dict[str, PumpSensor] = {}
    can_write = True

    def __init__(self):
        super().__init__()

        with open('app/configuration/sensors/pump.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)

        self.init_sensors()

    def init_sensors(self):
        """初始化传感器"""
        for id, config in self.config['devices'].items():
            self.sensors[id] = PumpSensor(id, config)

    def validate_query(self, name):
        is_valid_pass = self.validate(name)
        if not is_valid_pass:
            return False, message
        return self.write_modbus(body, id)

    def get_sensor_state(self) -> Dict:
        sensor_state = {}
        for sensor in self.sensors.values():
            sensor_state[sensor.name] = sensor.state

        return sensor_state
