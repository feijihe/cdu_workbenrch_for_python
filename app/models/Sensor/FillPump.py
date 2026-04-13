from . import Sensor, sensor_state
from app.models.Emiter import emiter

class FillPumpSensor(Sensor):
    name: str = ''
    data: dict = {}
    type: str = 'fillPump'
    write_key: str = 'Status'

    def __init__(self, name: str, parent_path: str, config: dict, default_config: dict):
        super().__init__(name, parent_path, config, default_config)
        self.count = 0
        self.param_defaults = self.default_config.get('param_defaults', {})

    def close(self):
        result = emiter.emit('plugin_control_by_name', 'FillPumps', {
            self.write_key: 0
        }, self.name, False)
        if result is None:
            return False
        success, _ = result
        return success
    
    def open(self, value: float = 1) -> bool:
        if value == 0:
            self.close()
            return True
        from app import plugin_manager

        liquid_state = plugin_manager.get_sensor_value('Liquids', 'LI1', 'state')
        if liquid_state == sensor_state['error']:
            print(f'[{self.name}- open] Liquid error, can not open fill pump.')
            return False
        return super().open(value)

    def calcul_state(self) -> int:
        return super().calcul_state()
    
    def get_cdu_data(self) -> dict:
        res = {}
        for key in self.keys:
            res[key] = self._format_data(key)
        res['state'] = self.state
        res['type'] = self.type
        # res['Status'] = 1 if self.state == sensor_state['work'] else 0
        res["label"] = self.name
        res["name"] = self.name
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
