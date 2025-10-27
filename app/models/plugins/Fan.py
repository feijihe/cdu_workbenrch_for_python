from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml


class Fan(Plugin):
    name = "Fans"
    data = []
    is_sensor = False

    def __init__(self):
        super().__init__()
        with open('app/configuration/sensors/fan.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)

        # self.data = self.read_modbus_by_config(self.merged_config)

    def get_data(self) -> Dict:
        result = []
        for i in range(len(self.data)):
            result.append(self._format_data(self.data[i], f'{i + 1}'))

        return result

    def get_data_by_id(self, id) -> Dict:
        data = self.data[int(id) - 1]
        
        return self._format_data(data, id)

    def validate_query(self, name):
        """校验查询参数是否合法"""
        is_valid_pass = self.validate(name)
        if not is_valid_pass:
            return False, {
                    "code": 1,
                    "message": "Invalid name",
                },

        return  True, None

    def validate_body(self, values):
        error_respone = {
            'code': 1,
            'message': ''
        }
        """校验请求体是否合法"""
        if values.get("Status"):
            if values["Status"] not in ['On', 'Off']:
                error_respone['message'] = "Invalid Status"
                return False, error_respone
        if values.get("DutyCycle"):
            if not isinstance(values["DutyCycle"], int):
                error_respone["message"] = "Invalid DutyCycle"
                return False, error_respone
        if values.get("Speed"):
            if not isinstance(values["Speed"], int):
                error_respone['message'] = "Invalid Speed"
                return False, error_respone
        if 'Status' not in values and 'DutyCycle' not in values and 'Speed' not in values:
            error_respone['message'] = "Invalid body"
            return False, error_respone

        return True, None
    
    def get_sensor_state(self) -> Dict:
        return {"Fans": [self.calculate_state(d) for d in self.data]}

    def calculate_state(self, data: Dict) -> int:
        from app import setting_object

        if data['Speed'] <= setting_object.config['AlarmConfig']["FanNoSpeedAlarm"] or data['Current'] <= setting_object.config['AlarmConfig']["FanNoCurrentAlarm"]:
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
        res["Name"] = f'Fan {id}'

        return res

    def update_data(self, data):
        self.data = data
