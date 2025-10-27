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
        return {"Fans": [sensor.state for sensor in self.sensors.values()]}
