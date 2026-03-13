from typing import Any
from app.models.Emiter import emiter
from . import Sensor, sensor_state
from typing_extensions import override


class FanSensor(Sensor):
    data: dict[str, Any] = {}
    type: str = 'fan'
    param_defaults: dict[str, Any]

    def __init__(self, name: str, parent_path: str, config: dict[str, Any], default_config: dict[str, Any]):
        super().__init__(name, parent_path, config, default_config)
        self.param_defaults = self.default_config.get('param_defaults', {})

    @override
    def close(self):
        return self.open(0)
    
    @override
    def open(self, value: int = 20):
        emiter.emit('plugin_control_by_name', 'Fans', {
            'DutyCycle': value
        }, self.name, False)

    @override
    def calcul_state(self) -> int:
        if 'DutyCycle' in self.data and self.data['DutyCycle'] == 0:
            return sensor_state['no_work']
        return super().calcul_state()
    
    @override
    def get_cdu_data(self) -> dict[str, Any]:
        res = {}
        for key in self.keys:
            res[key] = self._format_data(key)
        res['state'] = self.state
        res['Status'] = 1 if self.state == sensor_state['work'] else 0
        res["Id"] = self.name
        res["Name"] = self.name

        return res

    @override
    def get_redfish_data(self) -> dict[str, Any]:
        res = {}
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Fans/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res['Status'] = {
            # "Health": "Ok" if self.data['Status'] else "Warning",
            # "State": "Enabled" if self.data['Status'] else "Disabled",
            "Health": "Ok" if self.state == sensor_state['work'] else "Warning",
            "State": "Enabled" if self.state == sensor_state['work'] else "Disabled",
        }
        duty_cycle_reading = self._format_data("DutyCycle")
        res['DutyCycle'] = {
            "Reading": duty_cycle_reading,
            "Desired": duty_cycle_reading,
            "Min": 0,
            "Max": 100,
            "Units": self.param_defaults.get('DutyCycle', {}).get('unit', '%'),
        }
        res['Speed'] = {
            "Reading": self._format_data("Speed"),
            "Min": 2000,
            "Max": 16000,
            "Units": self.param_defaults.get('Speed', {}).get('unit', 'RPM'),
        }
        res['ElectricalCurrent'] = {
            "Reading": self._format_data("Current"),
            "Min": 0,
            "Max": 1,
            "Units": self.param_defaults.get('Current', {}).get('unit', 'Amps'),
        }
        res['Actions'] = {
            "#Fan.ResetMetrics": {
                "target": f'/redfish/v1/Chassis/1/Thermal/Fans/{self.name}/Actions/Fan.ResetMetrics',
                "title": 'Reset Fan Metrics'
            },
            "#Cdu.FanControl": {
                'target': f'/redfish/v1/Chassis/1/Thermal/Fans/{self.name}/Actions/Cdu.FanControl',
                'title': 'Control Fan Operation',
                'PowerControl@Redfish.AllowableValues': ['On', 'Off'],
                'DutyCycleControl@Redfish.AllowableRange': {
                    "From": 0,
                    'To': 100
                }
            }
        }
        res["Id"] = f'{self.name}'
        res["Name"] = f'Fan {self.name}'

        return res
