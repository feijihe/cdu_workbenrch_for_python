from .. import Sensor, sensor_state
from typing import Dict


class ReadOnlySensor(Sensor):
    def __init__(self, name: str, config: Dict, default_config: Dict):
        super().__init__(name, config, default_config)
        self.data = {}
        self.param_defaults = self.default_config.get('param_defaults', {})


    def close(self):
        pass

    def open(self):
        pass

    @property
    def state(self) -> int:
        value = self.data.get('value', None)
        max_value = self.param_defaults.get('value', {}).get('max', None)
        min_value = self.param_defaults.get('value', {}).get('min', None)
        
        if value is None:
            return sensor_state['no_work']
        
        if max_value is not None and value > max_value:
            return sensor_state['error']
        if min_value is not None and value < min_value:
            return sensor_state['error']
        return sensor_state['work']

    def get_cdu_data(self):
        res = {}
        res.update(self.data)
        res['value'] = self._format_data('value')
        res["name"] = self.name
        res["label"] = self.name
        res["unit"] = self.param_defaults.get('value', {}).get('unit', ' ')
        res["type"] = self.param_defaults.get('type')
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
        res['ReadingUnits'] = self.param_defaults.get('value', {}).get('unit', ' ')
        res['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }

        return res
