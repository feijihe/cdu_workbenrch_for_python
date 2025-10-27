from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
from app import setting_object
import yaml
from app.models.Sensor import FlowSensor


class Flow(Plugin):
    name = "Flows"
    is_sensor = True
    sensors: Dict[str, FlowSensor] = {}

    def __init__(self):
        super().__init__()
        self.names = ["Flow_Rate"]
        with open('app/configuration/sensors/flow.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)

        self.init_sensors()

    def init_sensors(self):
        """初始化传感器"""
        for id, config in self.config['devices'].items():
            self.sensors[id] = FlowSensor(id, config)

    def get_data_by_id(self, id) -> Dict:
        data = self.data[int(id) - 1]
        
        return self._format_data(data, id)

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
        for sensor in self.sensors.values():
            state_value = {}
            state_value['value'] = sensor.data['value']
            state_value['state'] = sensor.state
            sensor_state[sensor.name] = state_value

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
