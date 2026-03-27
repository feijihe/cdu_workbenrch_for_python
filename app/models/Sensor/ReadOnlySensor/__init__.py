from .. import Sensor, sensor_state
from app.utils import to_i16

class ReadOnlySensor(Sensor):
    data: dict = {}

    def __init__(self, name: str, parent_path: str, config: dict, default_config: dict):
        super().__init__(name, parent_path, config, default_config)
        self.param_defaults = self.default_config.get('param_defaults', {})
        self.error_count = 0

    def close(self):
        pass

    def open(self, value: int): # type: ignore
        pass

    def calcul_state(self) -> int:
        key = self.keys[0]
        value = self.data.get(key)
        if value is None:
            return sensor_state['no_work']
        value = to_i16(value)
        # if self.name == 'LE1' or self.name == 'LI1':
        #     return sensor_state['work']
        if self.name not in ['LE1', 'LI1'] and (abs(value - 0) < 40):
            self.error_count = 0
            return sensor_state['error']
        if self.type == 'temperature' and (value < -200 or value > 1200):
            self.error_count = 0
            return sensor_state['error']
        if self.type == 'pht' and value == -20000:
            return sensor_state['error']
        self.error_count += 1
        if self.state == sensor_state['error'] and self.error_count <= 3:
            return sensor_state['error']
    
        return super().calcul_state()
    
    # @property
    # def is_error(self):
    #     key = self.keys[0]
    #     value = self.data.get(key)
    #     if value is None:
    #         return False
    #     value = to_i16(value)
    #     if abs(value - 0) < 8 or abs(value + 2000) < 8:
    #         return True
    #     return False

    def get_cdu_data(self) -> dict:
        res = {}
        for key in self.keys:
            res[key] = self._format_data(key)
        res['state'] = self.state
        res["name"] = self.name
        res["label"] = ''
        res["unit"] = self.param_defaults.get('value', {}).get('unit', '')
        res["type"] = self.type
        res["is_sensor"] = 1

        return res

    def get_redfish_data(self) -> dict:
        res = {}
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/{self.parent_path}/{self.name}'
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res["Id"] = self.name
        res["Name"] = self.name
        res['Reading'] = self._format_data('value')
        res['ReadingUnits'] = self.param_defaults.get('value', {}).get('unit', '')
        res['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }

        return res
