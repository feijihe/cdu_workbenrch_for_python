from . import Sensor, sensor_state
from app.models.Emiter import emiter


class ValveSensor(Sensor):
    data: dict = {}
    type: str = 'valve'

    def __init__(self, name: str, parent_path: str, config: dict, default_config: dict):
        super().__init__(name, parent_path, config, default_config)
        self.param_defaults = self.default_config.get('param_defaults', {})

    def close(self):
        self.open(0)
    
    def open(self, duty_cycle: int = 100):
        emiter.emit('plugin_control_by_name', 'Valves', {
            "DutyCycle": duty_cycle
        }, self.name, False)
    
    def calcul_state(self) -> int:
        # 电压为0时，状态为错误, 电压最小值为 ≈ 0.9V
        if 'Voltage' in self.data and self.data['Voltage'] == 0:
            return sensor_state['error']
        # 占空比为0时，状态为无工作
        if 'DutyCycle' in self.data and self.data['DutyCycle'] == 0:
            return sensor_state['no_work']
        return super().calcul_state()
    
    def _format_data(self, key: str, data=None):
        result = super()._format_data(key, data)
        if key == 'Opening':
            return max(min(result, 100), 0) # 开度范围限制在 0-100
        return result
    
    def get_cdu_data(self):
        res = {}
        for key in self.keys:
            res[key] = self._format_data(key)
        res['state'] = self.state
        # res['Status'] = 1 if self.state == sensor_state['work'] else 0
        res["Id"] = self.name
        res["Name"] = self.name

        return res

    def get_redfish_data(self) -> dict:
        res = {}
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Valves/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res['Status'] = {
            "Health": "Ok",
            "State": "Enabled",
        }
        duty_cycle_reading = self._format_data("DutyCycle")
        res['DutyCycle'] = {
            "Reading": duty_cycle_reading,
            "Desired": duty_cycle_reading,
            "Min": 0,
            "Max": 100,
            "Units": self.param_defaults.get('DutyCycle', {}).get('unit', '%'),
        }
        res['Actions'] = {
            "#Valve.ResetMetrics": {
                "target": f'/redfish/v1/Chassis/1/Thermal/Valves/{self.name}/Actions/Valve.ResetMetrics',
                "title": 'Reset Valve Metrics'
            },
            "#Cdu.ValveControl": {
                'target': f'/redfish/v1/Chassis/1/Thermal/Valves/{self.name}/Actions/Cdu.ValveControl',
                'title': 'Control Valve Operation',
                'DutyCycleControl@Redfish.AllowableRange': {
                    "From": 0,
                    'To': 100
                }
            }
        }
        res["Id"] = f'{self.name}'
        res["Name"] = f'Valve {self.name}'

        return res
