from . import Sensor
from typing import Dict, Any
from app.models.Emiter import emiter


class TemperatureSensor(Sensor):
    data: Dict = {}
    index: int = 400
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
        # emiter.emit('mb_server_set_values', 'holding_registers', )

    @property
    def state(self) -> int:
        return self.state

    def get_cdu_data(self) -> dict:
        res = {}
        res.update(self.data)
        name_split = self.name.split("_")
        res['value'] = self._format_data('value')
        res["name"] = name_split[-1]
        res["label"] = name_split[0]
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

