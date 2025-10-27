from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml


class Temperature(Plugin):
    name = "Temperatures"
    is_sensor = True

    def __init__(self):
        super().__init__()
        with open('app/configuration/sensors/temperature.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)
        # self.data = self.read_modbus_by_config(self.merged_config)
        self.data = []

        self.names = ["Supply_Temperature_T1", "Return_Temperature_T2", "Ambient_T3"]
        self.labels = ["Supply", "Return", "Ambient"]

    def get_data(self):
        result = []

        for i in range(len(self.data)):
            result.append(self._format_data(self.data[i], self.names[i]))
        return result

    def get_data_by_id(self, name: str):
        result = self.data[self.names.index(name)]
        _format_data = self._format_data(result, name)

        return self._format_data(result, name)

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
        for i in range(len(self.data)):
            state_value = {}
            data = self._format_data(self.data[i], self.names[i])
            state_value['value'] = data['value']
            state_value['state'] = self.calculate_state(data)
            sensor_state[f'T{i+1}'] = state_value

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

    def update_data(self, data):
        self.data = data
