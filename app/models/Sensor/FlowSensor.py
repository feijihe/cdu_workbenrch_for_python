from . import Sensor, sensor_state
from typing import Dict

class FlowSensor(Sensor):
    data: Dict = {}
    type: str = 'flow'

    def __init__(self, name: str, config: Dict, default_config: Dict):
        super().__init__(name, config, default_config)  
        self.param_defaults = self.default_config.get('param_defaults', {})

    def close(self):
        pass
    
    def open(self):
        pass

    @property
    def state(self) -> int:
        return self.calcul_state()
    
    def calcul_state(self, value=None) -> int:
        flow = value if value is not None else self._format_data("value")
        if flow >= -4 and flow <= 400:
            return sensor_state['work']
        if (flow < -4 and flow > -10) or (flow > 400 and flow < 800):
            return sensor_state['warning']
        else:
            return sensor_state['error']
    
    def get_cdu_data(self) -> dict:
        res = {}
        for key in self.keys:
            res[key] = self._format_data(key)
        res["name"] = self.name
        res["label"] = ''
        res["unit"] = self.param_defaults.get('value', {}).get('unit', 'L/Min')
        res["type"] = self.type
        res["is_sensor"] = 1

        return res

    def get_redfish_data(self) -> Dict:
        res = {}
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Flows/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = self.name
        res["Name"] = self.name
        res['Reading'] = self._format_data("value")
        res['ReadingUnits'] = self.param_defaults.get('value', {}).get('unit', 'L/Min')
        res['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }

        return res