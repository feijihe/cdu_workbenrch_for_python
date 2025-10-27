from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml
from app.models.Sensor import PressureSensor


class Pressure(Plugin):
    name = "Pressures"
    is_sensor = True
    sensors: Dict[str, PressureSensor] = {}

    def __init__(self):
        super().__init__()
        self.names = ["Supply_Pressure_P1", "Supply_Pressure_P2"]
        with open('app/configuration/sensors/pressure.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)
        # self.data = self.read_modbus_by_config(self.merged_config)
        # self.data = []
        self.init_sensors()

    def init_sensors(self):
        """初始化传感器"""
        for id, config in self.config['devices'].items():
            self.sensors[id] = PressureSensor(id, config)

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

        return sensor_state

    def _format_data(self, data: Dict, name: str) -> Dict:
        res = {}
        oem = {}
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        name_split = name.split("_")
        res['@odata.id'] = f'/redfish/v1/Thermal/{self.name}/{name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = f'{name}'
        res["Name"] = f'{name_split[0]} {name_split[-1]}'
        oem['Reading'] = (data["value"] / 1000 - 4) * 0.8
        oem['ReadingUnit'] = 'PSI'
        oem['PhysicalContext'] = 'Pressure'
        oem['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }
        res["Oem"] = oem

        return res
