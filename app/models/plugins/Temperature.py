from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml
from app.models.Sensor import TemperatureSensor
import re


class Temperature(Plugin):
    name = "Temperatures"
    is_sensor = True
    sensors: Dict[str, TemperatureSensor] = {}
    computed_sensors: Dict[str, str] = {}
    SensorClass = TemperatureSensor

    def __init__(self):
        super().__init__()
        self.init_config()
        self.init_sensors()
    
    def init_config(self):
        with open('app/configuration/sensors/temperature.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)

        computed_devices = self.config.get('computed_devices', None)
        if computed_devices != None:
            for id, config in computed_devices.items():
                expression = config.get('value', {}).get('expression', None) # (Supply_Temperature_T1.value + Supply_Temperature_T2.value) / 2
                if expression == None:
                    continue
                self.computed_sensors[id] = expression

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
