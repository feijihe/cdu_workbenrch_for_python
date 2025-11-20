from . import Sensor, sensor_state
from typing import Dict


class TemperatureSensor(Sensor):
    data: Dict = {}
    type: str = 'temperature'

    def __init__(self, name: str, config: Dict, default_config: Dict):
        super().__init__(name, config, default_config)  
        self.data = {}
        self.param_defaults = self.default_config.get('param_defaults', {})

    def close(self):
        pass
    
    def open(self):
        pass

    def update_data(self, data):
        self.data = data

    @property
    def state(self) -> int:
        return self.calcul_state()
    
    def calcul_state(self, value=None) -> int:
        temp = value if value is not None else self._format_data('value')
        if temp < -10 or temp > 80:
            return sensor_state['error']
        if temp > 60:
            return sensor_state['warning']
        return sensor_state['work']

    def get_cdu_data(self) -> dict:
        res = {}
        res.update(self.data)
        res['value'] = self._format_data('value')
        res["name"] = self.name
        res["label"] = ''
        res["unit"] = self.param_defaults.get('value', {}).get('unit', '℃')
        res["type"] = self.type
        res["is_sensor"] = 1

        return res

    # 格式化数据
    def get_redfish_data(self) -> Dict:
        res = {}

        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Temperatures/{self.name}'
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = self.name
        res["Name"] = self.name
        res['Reading'] = self._format_data('value')
        res['ReadingUnits'] = self.param_defaults.get('value', {}).get('unit', '℃')
        res['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }

        return res

