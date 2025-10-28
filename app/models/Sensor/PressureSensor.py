from . import Sensor
from typing import Dict, Any


class PressureSensor(Sensor):
    data: Dict
    def __init__(self, name: str, config: Dict):
        super()

    def close(self):
        pass
    
    def open(self):
        pass

    @property
    def state(self) -> int:
        return self.state


    def get_formatted_data(self) -> Dict:
        res = {}
        oem = {}
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        name_split = self.name.split("_")
        res['@odata.id'] = f'/redfish/v1/Thermal/Pressures/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = f'{self.name}'
        res["Name"] = f'{name_split[0]} {name_split[-1]}'
        oem['Reading'] = (self.data["value"] / 1000 - 4) * 0.8
        oem['ReadingUnit'] = 'PSI'
        oem['PhysicalContext'] = 'Pressure'
        oem['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }
        res["Oem"] = oem

        return res
