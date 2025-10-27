from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml
from app.models.Sensor import TemperatureSensor


class Temperature(Plugin):
    name = "Temperatures"
    is_sensor = True
    sensors: Dict[str, TemperatureSensor] = {}

    def __init__(self):
        super().__init__()
        with open('app/configuration/sensors/temperature.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)
        self.init_sensors()

    def init_sensors(self):
        """初始化传感器"""
        for id, config in self.config['devices'].items():
            self.sensors[id] = TemperatureSensor(id, config)

    def validate_query(self, name):
        is_valid_pass = self.validate(name)
        if not is_valid_pass:
            return False, {
                    "code": 1,
                    "message": "Invalid temperature type",
                }
        return True, None

    def get_sensor_state(self) -> Dict:
        sensor_state = {}
        for sensor in self.sensors.values():
            state_value = {}
            state_value['value'] = sensor.data['value']
            state_value['state'] = sensor.state
            sensor_state[sensor.name] = state_value

        return sensor_state

    def calculate_state(self, data: Dict) -> int:
        return sensor_state['work']

    # 格式化数据
    def _format_data(self, data: Dict, name: str) -> Dict:
        res = {}
        oem = {}
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/{self.name}/{name}'
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = f'{name}'
        res["Name"] = name.split("_")[-1]
        oem['ReadingCelsius'] = (data["value"] / 1000 - 4) * 0.85
        oem['ReadingUnit'] = '℃'
        oem['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }
        res["Oem"] = oem

        return res
