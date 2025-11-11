from . import Sensor, sensor_state
from typing import Dict, Any
from app.models.Emiter import emiter


class ValveSensor(Sensor):
    state = 'working'
    data: Dict = {}
    index: int = 200
    type: str = 'valve'

    def __init__(self, name: str, config: Dict, default_config: Dict):
        super().__init__(name, config, default_config)
        self.param_defaults = self.default_config.get('param_defaults', {})

    def close(self):
        duty_address = self.config['DutyCycle']['address']
        status_address = self.config['Status']['address']

        emiter.emit('modbus_client_write', 'write_registers', duty_address, [0])
        emiter.emit('modbus_client_write', 'write_coil', status_address, [bool(0)])
    
    def open(self):
        duty_address = self.config['DutyCycle']['address']
        status_address = self.config['Status']['address']
    
        emiter.emit('modbus_client_write', 'write_registers', duty_address, [100])
        emiter.emit('modbus_client_write', 'write_coil', status_address, [bool(1)])
    
    @property
    def state(self) -> int:
        from app import setting_object
        
        if self.data['Speed'] <= setting_object.config['AlarmConfig']["FanNoSpeedAlarm"] or self.data['Current'] <= setting_object.config['AlarmConfig']["FanNoCurrentAlarm"]:
            return sensor_state['error']
        else:
            return sensor_state['work']
    
    def get_cdu_data(self):
        res = {}
        res['state'] = 1
        res['Status'] = 1 if self.data['Status'] else 0
        res["Id"] = f'{self.name}'
        res["Name"] = f'Valve {self.name}'
        res['DutyCycle'] = self._format_data("DutyCycle")

        return res

    def get_redfish_data(self) -> Dict:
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
