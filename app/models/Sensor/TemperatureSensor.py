from . import Sensor
from typing import Dict, Any


class TemperatureSensor(Sensor):
    data: Dict = {}
    def __init__(self, name: str, config: Dict):
        super()

    def close(self):
        pass
    
    def open(self):
        pass

    @property
    def state(self) -> int:
        return self.state

    # 格式化数据
    def get_formatted_data(self) -> Dict:
        res = {}
        oem = {}
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Temperatures/{self.name}'
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = f'{self.name}'
        res["Name"] = self.name.split("_")[-1]
        oem['ReadingCelsius'] = (self.data["value"] / 1000 - 4) * 0.85
        oem['ReadingUnit'] = '℃'
        oem['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }
        res["Oem"] = oem

        return res

