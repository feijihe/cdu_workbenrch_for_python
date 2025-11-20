from . import Sensor, sensor_state
from typing import Dict
from app.models.Emiter import emiter

class PumpSensor(Sensor):
    name: str = ''
    data: Dict = {}
    type: str = 'pump'

    def __init__(self, name: str, config: Dict, default_config: Dict):
        super().__init__(name, config, default_config)
        self.count = 0
        self.param_defaults = self.default_config.get('param_defaults', {})

    def close(self):
        duty_address = self.config['DutyCycle']['address']
        # status_address = self.config['Status']['address']

        emiter.emit('modbus_client_write', 'write_registers', duty_address, [0])
        # emiter.emit('modbus_client_write', 'write_coil', status_address, [bool(0)])
    
    def open(self, duty_cycle: int = 20):
        duty_address = self.config['DutyCycle']['address']
        # status_address = self.config['Status']['address']

        emiter.emit('modbus_client_write', 'write_registers', duty_address, [duty_cycle])
        # emiter.emit('modbus_client_write', 'write_coil', status_address, [bool(0)])

    @property
    def state(self) -> int:
        from app import setting_object
        
        config = setting_object.config['AlarmConfig']
        if not self.data.get('Speed') or not self.data.get('Current'):
            return sensor_state['error']
        if self.data['Speed'] <= config["PumpNoSpeedAlarm"] or self.data['Current'] <= config["PumpNoCurrentAlarm"]:
            return sensor_state['warning']
        else:
            return sensor_state['work']
    
    def calcul_state(self, value=None) -> int:
        from app import setting_object
        
        config = setting_object.config['AlarmConfig']
        if not self.data.get('Speed') or not self.data.get('Current'):
            return sensor_state['error']
        if self.data['Speed'] <= config["PumpNoSpeedAlarm"] or self.data['Current'] <= config["PumpNoCurrentAlarm"]:
            return sensor_state['warning']
        else:
            return sensor_state['work']
    
    def get_cdu_data(self) -> dict:
        res = {}
        res['DutyCycle'] = self._format_data("DutyCycle")
        res['Speed'] = self._format_data("Speed")
        res['Current'] = self._format_data("Current")
        # res['state'] = 1
        # res['Status'] = 1 if self.data['Status'] else 0
        res['state'] = self.state
        res['Status'] = 1 if self.state == sensor_state['work'] else 0
        res["Id"] = f'{self.name}'
        res["Name"] = f'Pump {self.name}'
        return res


    def get_redfish_data(self) -> Dict:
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

    def update_data(self, data: Dict):
        self.data = data
        # from app import alarm_log
        # if 'Speed' in self.data and self.state == sensor_state['error']:
        #     self.count += 1
        #     print(f'Pump {self.name} 产生告警')
        #     alarm_log.add_real_time_alarm(options={
        #         'type': 'LeakageLiquid',
        #         'severity': 'Low',
        #         'description': f'Pump {self.name} is working abnormal',
        #         'value': self.data['Speed'],
        #         'status': 'Active'
        #     })
        #     if self.count == 10:
        #         print('save log to file')
        #         alarm_log.save_log_2_file()
        # return super().update_data(data)
