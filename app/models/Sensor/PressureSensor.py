from . import Sensor
from typing import Dict, Any


class PressureSensor(Sensor):
    data: Dict = {}
    index: int = 600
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

    def get_cdu_data(self) -> dict:
        res = {}
        res.update(self.data)
        name_split = self.name.split("_")
        res["name"] = name_split[0]
        res["label"] = name_split[-1]
        res["value"] = (res["value"] / 1000 - 4) * 0.8 # 电流值转换为压力值，集体公式需验证
        res["unit"] = "PSI"
        res["type"] = "pressure"

        return res

    def get_redfish_data(self) -> Dict:
        res = {}
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Pressures/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = self.name
        res["Name"] = self.name
        res['Reading'] = (self.data["value"] / 1000 - 4) * 0.8
        res['ReadingUnits'] = 'PSI'
        res['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }

        return res
