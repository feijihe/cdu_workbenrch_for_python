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
        from app import alarm_config
        
        config = alarm_config.config[self.name]
        for key, cfg in config.items():
            if key not in self.data:
                return sensor_state['no_work']
            value = self.data[key]
            for item in cfg:
                if 'min' in item and value < item['min']:
                    return sensor_state['warning']
                if 'max' in item and value > item['max']:
                    return sensor_state['warning']
        return sensor_state['work']

    def get_cdu_data(self):
        res = {}
        for key in self.keys:
            res[key] = self._format_data(key)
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
