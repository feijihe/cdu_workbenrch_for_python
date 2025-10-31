from . import Sensor
from typing import Dict, Any


class FlowSensor(Sensor):
    data: Dict
    def __init__(self, name: str, config: Dict):
        self.name = name
        self.config = config
        self.data = {}
        super().__init__(name, config)  

    def close(self):
        pass
    
    def open(self):
        pass

    @property
    def state(self) -> int:
        return self.state

    def get_formatted_data(self) -> Dict:
        res = {}
        res.update(self.data)
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Flows/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = self.name
        res["Name"] = self.name
        res['Reading'] = (self.data["value"] / 1000 - 4) * 0.7
        res['ReadingUnits'] = 'L/Min'
        res['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }

        return res