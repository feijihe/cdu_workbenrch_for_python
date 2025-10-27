from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml
from app.models.Sensor.PumpSensor import PumpSensor


class Pump(Plugin):
    name = "Pumps"
    is_sensor = False

    def __init__(self):
        super().__init__()

        with open('app/configuration/sensors/pump.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)
        self.data = []

        for id, config in self.config['devices'].items():
            PumpSensor(id, config)
        print(self.config)

    def get_data(self):
        result = []
        for i in range(len(self.data)):
            result.append(self._format_data(self.data[i], f"{i+1}"))

        return result

    def get_data_by_id(self, id):
        res = self.data[int(id) - 1]

        return self._format_data(res, id)

    def validate_query(self, name):
        is_valid_pass = self.validate(name)
        if not is_valid_pass:
            return False, {
                    "code": 1,
                    "message": "Invalid pump ID, must be 1/2/3",
                }

        return True, None
    
    def validate_body(self, values):
        """校验请求体是否合法"""
        if values.get("Status"):
            if values["Status"] not in ['On', 'Off']:
                return False, {
                    "code": 1,
                    "message": "Invalid Status",
                },
        if values.get("DutyCycle"):
            if not isinstance(values["DutyCycle"], int):
                return False, {
                    "code": 1,
                    "message": "Invalid DutyCycle",
                },
        if values.get("Speed"):
            if not isinstance(values["Speed"], int):
                return False, {
                    "code": 1,
                    "message": "Invalid Speed",
                },
        if 'Status' not in values and 'DutyCycle' not in values and 'Speed' not in values:
            return False, {
                "code": 1,
                "message": "Invalid body",
            },
        
        return True, None

    def get_sensor_state(self) -> Dict:
        sensor_state = {}
        for i in range(len(self.data[:2])):
            sensor_state[f'Pump{i+1}'] = self.calculate_state(self.data[i])

        return sensor_state

    def calculate_state(self, data: Dict) -> int:
        from app import setting_object
        
        config = setting_object.config['AlarmConfig']
        if data['Speed'] <= config["PumpNoSpeedAlarm"] or data['Current'] <= config["PumpNoCurrentAlarm"]:
            return sensor_state['error']
        else:
            return sensor_state['work']

    def _format_data(self, data: Dict, id: str) -> Dict:
        res = {}
        oem = {}
        oem.update(data)
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/{self.name}/{id}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        oem['Status'] = {
            "Health": "Ok" if oem['Status'] else "Warning",
            "State": "Enabled" if oem['Status'] else "Disabled",
        }
        res["Oem"] = oem
        res["Id"] = f'{id}'
        res["Name"] = f'Pump {id}'
        return res

    def update_data(self, data):
        self.data = data
    