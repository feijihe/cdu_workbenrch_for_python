from . import Sensor, sensor_state
from typing import Dict
from app.models.Emiter import emiter


class FanSensor(Sensor):
    state = 'working'
    data: Dict = {}
    type: str = 'fan'

    def __init__(self, name: str, config: Dict, default_config: Dict):
        super().__init__(name, config, default_config)
        self.param_defaults = self.default_config.get('param_defaults', {})

    def close(self):
        duty_address = self.config['DutyCycle']['address']
        # status_address = self.config['Status']['address']

        emiter.emit('modbus_client_write', 'write_registers', duty_address, [0])
        # emiter.emit('modbus_client_write', 'write_coil', status_address, [bool(0)])
    
    def open(self):
        duty_address = self.config['DutyCycle']['address']
        # status_address = self.config['Status']['address']
    
        emiter.emit('modbus_client_write', 'write_registers', duty_address, [100])
        # emiter.emit('modbus_client_write', 'write_coil', status_address, [bool(1)])
    
    @property
    def state(self) -> int:
        return self.calcul_state()

    def calcul_state(self, value=None) -> int:
        from app import setting_object
        
        if self.data['Speed'] <= setting_object.config['AlarmConfig']["FanNoSpeedAlarm"] or self.data['Current'] <= setting_object.config['AlarmConfig']["FanNoCurrentAlarm"]:
            return sensor_state['error']
        else:
            return sensor_state['work']
    
    def get_cdu_data(self):
        res = {}
        res['state'] = self.state
        # res['Status'] = 1 if self.data['Status'] else 0
        res['Status'] = 1 if self.state == sensor_state['work'] else 0
        res["Id"] = f'{self.name}'
        res["Name"] = f'Fan {self.name}'
        res['DutyCycle'] = self._format_data("DutyCycle")
        res['Speed'] = self._format_data("Speed")
        res['Current'] = self._format_data("Current")

        return res

    def get_redfish_data(self) -> Dict:
        res = {}
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Fans/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        res['Status'] = {
            # "Health": "Ok" if self.data['Status'] else "Warning",
            # "State": "Enabled" if self.data['Status'] else "Disabled",
            "Health": "Ok" if self.state == sensor_state['work'] else "Warning",
            "State": "Enabled" if self.data['Status'] else "Disabled",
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
