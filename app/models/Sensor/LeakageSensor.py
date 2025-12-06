from . import Sensor, sensor_state
from typing import Dict


class LeakageSensor(Sensor):
    data: Dict = {}
    type: str = 'leakage'

    def __init__(self, name: str, config: Dict, default_config: Dict):
        super().__init__(name, config, default_config)
        self.param_defaults = self.default_config.get('param_defaults', {})

    def close(self):
        pass
    
    def open(self):
        pass
    
    def calcul_state(self) -> int:
        if not self.data['value']:
            return sensor_state['error']
        return sensor_state['work']

    def get_cdu_data(self) -> dict:
        res = {}
        for key in self.keys:
            res[key] = self._format_data(key)
        res["name"] = self.name
        res["label"] = ''
        res["unit"] = self.param_defaults.get('value', {}).get('unit', 'PSI')
        res["type"] = self.type
        res["is_sensor"] = 0

        return res

    def get_redfish_data(self) -> Dict:
        res = {}
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Pressures/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = self.name
        res["Name"] = self.name
        res['Reading'] = self._format_data('value')
        res['ReadingUnits'] = self.param_defaults.get('value', {}).get('unit', 'PSI')
        res['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }

        return res
