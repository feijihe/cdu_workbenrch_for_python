from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
from app import setting_object
import yaml


class Flow(Plugin):
    name = "Flows"
    is_sensor = True

    def __init__(self):
        super().__init__()
        self.names = ["Flow_Rate"]
        with open('app/configuration/sensors/flow.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)

        # self.data = self.read_modbus_by_config(self.merged_config)
        self.data = []

    def get_data(self):
        res = []
        for i in range(len(self.data)):
            res.append(self._format_data(self.data[i], self.names[i]))
        return res

    def get_data_by_id(self, name: str):
        res = self.data[self.names.index(name)]

        return self._format_data(res, name)

    def validate_query(self, name): 
        is_valid_pass = self.validate(name)
        if not is_valid_pass:
            return False, {
                    "code": 1,
                    "message": "Invalid pressure type",
                },

        return True, None

    def get_sensor_state(self) -> Dict:
        sensor_state = {}
        for i in range(len(self.data)):
            state_value = {}
            state_value['value'] = self.data[i]['value']
            state_value['state'] = self.calculate_state(self.data[i])
            sensor_state[f'F{i+1}'] = state_value

        return sensor_state

    def calculate_state(self, data: Dict) -> int:
        config = setting_object.config['FlowConfig']["Config"][0]

        if data['value'] >= config["LowAlarmLimit"] and data['value'] <= config["HighAlarmLimit"] :
            return sensor_state['work']

        return sensor_state['error']

    def _format_data(self, data: Dict, name: str) -> Dict:
        res = {}
        res.update(data)
        oem = {}
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        name_split = name.split("_")
        res['@odata.id'] = f'/redfish/v1/Thermal/{self.name}/{name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = f'{name}'
        res["Name"] = f'{name_split[0]} {name_split[-1]}'
        oem['Reading'] = (data["value"] / 1000 - 4) * 0.7
        oem['ReadingUnit'] = 'L/Min'
        oem['PhysicalContext'] = 'FlowRate'
        oem['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }
        res["Oem"] = oem

        return res

    def update_data(self, data):
        self.data = data