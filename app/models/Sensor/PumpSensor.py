from typing import Any
from . import Sensor, sensor_state
from app.models.Emiter import emiter

class PumpSensor(Sensor):
    name: str = ''
    data: dict[str, Any] = {}
    type: str = 'pump'
    param_defaults: dict[str, Any]

    def __init__(self, name: str, parent_path: str, config: dict[str, Any], default_config: dict[str, Any]):
        super().__init__(name, parent_path, config, default_config)
        self.is_init = True
        self._fan_info = {
            "address": 784,
            "state": None,
            "count": 3
        }
        self.param_defaults = self.default_config.get('param_defaults', {})
        self.error_config = {
            5500: {
                "value": 4,
                "description": "堵转故障",
            },
            6000: {
                "value": 5,
                "description": "欠压故障",
            },
            6500: {
                "value": 6,
                "description": "过压故障",
            },
            7000: {
                "value": 7,
                "description": "过流故障",
            },
            7500: {
                "value": 8,
                "description": "空转故障",
            },
            8000: {
                "value": 9,
                "description": "过温故障",
            },
            8500: {
                "value": 10,
                "description": "缺相故障",
            },
            9000: {
                "value": 11,
                "description": "PWM通讯信号丢失",
            },
        }

    def close(self):
        from app.utils import set_timeout

        current_duty_cycle = self._format_data('DutyCycle')
        if current_duty_cycle == 0:
            return

        def close_pump(duty):
            if duty <= 0:
                self.open(0)
                return 0
            self.open(duty)
            set_timeout(close_pump, 0.5, duty - 5)
        close_pump(current_duty_cycle - 5)
    
    def open(self, value: float = 20):
        self._change_fan_state(not value == 0)
        emiter.emit('plugin_control_by_name', 'Pumps', {
            'DutyCycle': value
        }, self.name, False)
    
    def _change_fan_state(self, state: bool):
        if self._fan_info['state'] is not None and self._fan_info['state'] == state:
            return
        emiter.emit('modbus_client_write', 'write_coils', self._fan_info["address"], [state] * self._fan_info["count"])
        self._fan_info['state'] = state

    def calcul_state(self) -> int:
        if 'Fg' in self.data:
            fg = int(round(self.data['Fg'] / 100, 0) * 100)
            if fg == 0:
                return sensor_state['no_work']
            if fg in self.error_config:
                if self.is_init and fg == 9000:
                    self.is_init = False
                    self.open(0)
                return self.error_config[fg]['value']
        # 电压为0时，状态为错误, 电压最小值为 ≈ 0.9V
        if 'Voltage' in self.data and self.data['Voltage'] == 0:
            return sensor_state['error']
        # 占空比为0时，状态为无工作
        if 'DutyCycle' in self.data and self.data['DutyCycle'] == 0:
            return sensor_state['no_work']
            
        return super().calcul_state()
    
    def get_cdu_data(self) -> dict:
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
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Pumps/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res['Status'] = {
            # "Health": "Ok" if self.data['Status'] else "Warning",
            # "State": "Enabled" if self.data['Status'] else "Disabled",
            "Health": "Ok" if self.state == sensor_state['work'] else "Warning",
            "State": "Enabled" if self.state == sensor_state['work'] else "Disabled",
        }
        if 'DutyCycle' in self.data:
            duty_cycle_reading = self._format_data("DutyCycle")
            res['DutyCycle'] = {
                "Reading": duty_cycle_reading,
                "Desired": duty_cycle_reading,
                "Min": 0,
                "Max": 100,
                "Units": self.param_defaults.get('DutyCycle', {}).get('unit', '%'),
            }
        if 'Speed' in self.data:
            res['Speed'] = {
                "Reading": self._format_data("Speed"),
                "Min": 2000,
                "Max": 16000,
                "Units": self.param_defaults.get('Speed', {}).get('unit', 'RPM'),
            }
        if 'Current' in self.data:
            res['ElectricalCurrent'] = {
                "Reading": self._format_data("Current"),
                "Min": 0,
                "Max": 1,
                "Units": self.param_defaults.get('Current', {}).get('unit', 'Amps'),
            }
        if 'DutyCycle' in self.data and 'Speed' in self.data:
            res['Actions'] = {
                "#Pump.ResetMetrics": {
                    "target": f'/redfish/v1/Chassis/1/Thermal/Pumps/{self.name}/Actions/Pump.ResetMetrics',
                    "title": 'Reset Pump Metrics'
                },
                "#Cdu.PumpControl": {
                    'target': f'/redfish/v1/Chassis/1/Thermal/Pumps/{self.name}/Actions/Cdu.PumpControl',
                    'title': 'Control Pump Operation',
                    'PowerControl@Redfish.AllowableValues': ['On', 'Off'],
                    'DutyCycleControl@Redfish.AllowableRange': {
                        "From": 0,
                        'To': 100
                    }
                }
            }
        res["Id"] = f'{self.name}' 
        res["Name"] = f'Pump {self.name}'

        return res
