from . import Sensor, sensor_state
from typing import Dict


class PumpSensor(Sensor):
    name: str = ''
    def __init__(self, name: str, config: Dict):
        super()
        self.name = name
        self.config = config
        pass

    def close(self):
        from app import modbus_client_manager

        duty_address = self.config['DutyCycle']['address']
        status_address = self.config['Status']['address']
        try:
            modbus_client_manager.get_connected_client().write_registers(duty_address, values=[0])
            modbus_client_manager.get_connected_client().write_coil(status_address, bool(0))
        except Exception as e:
            print(f"Error closing pump {self.name}: {e}")
        pass
    
    def open(self):
        from app import modbus_client_manager

        duty_address = self.config['DutyCycle']['address']
        status_address = self.config['Status']['address']
        try:
            modbus_client_manager.get_connected_client().write_registers(duty_address, values=[100])
            modbus_client_manager.get_connected_client().write_coil(status_address, bool(1))
        except Exception as e:
            print(f"Error opening pump {self.name}: {e}")
        pass

    @property
    def state(self) -> int:
        from app import setting_object
        
        config = setting_object.config['AlarmConfig']
        if self.data['Speed'] <= config["PumpNoSpeedAlarm"] or self.data['Current'] <= config["PumpNoCurrentAlarm"]:
            return sensor_state['error']
        else:
            return sensor_state['work']

    def get_formatted_data(self) -> Dict:
        res = {}
        oem = {}
        oem.update(self.data)
        res['@odata.context'] = f'/redfish/v1/$metadata#Thermal.{self.redfish_version}.Thermal'
        res['@odata.id'] = f'/redfish/v1/Chassis/1/Thermal/Pumps/{self.name}'
        res['@odata.type'] = f'#Thermal.{self.redfish_version}.Thermal'
        oem['Status'] = {
            "Health": "Ok" if oem['Status'] else "Warning",
            "State": "Enabled" if oem['Status'] else "Disabled",
        }
        res["Oem"] = oem
        res["Id"] = f'{self.name}' 
        res["Name"] = f'Pump {self.name}'

        return res

