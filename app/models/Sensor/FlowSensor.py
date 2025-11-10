from . import Sensor
from typing import Dict, Any


class FlowSensor(Sensor):
    data: Dict = {}
    index: int = 500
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
        return self.state
    
    def get_cdu_data(self) -> dict:
        res = {}
        res.update(self.data)
        name_split = self.name.split("_")
        res["name"] = name_split[0]
        res["label"] = name_split[-1]
        res["value"] = self._format_data("value")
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