from . import Sensor
from typing import Dict
from app import modbus_client_manager


class PumpSensor(Sensor):
    def __init__(self, name: str, config: Dict):
        super().__init__(name, config)
        self.name = name
        self.config = config
        pass

    def close(self):
        duty_address = self.config['DutyCycle']['address']
        status_address = self.config['Status']['address']
        try:
            modbus_client_manager.get_connected_client().write_registers(duty_address, values=[0])
            modbus_client_manager.get_connected_client().write_coil(status_address, bool(0))
        except Exception as e:
            print(f"Error closing pump {self.name}: {e}")
        pass
    
    def open(self):
        duty_address = self.config['DutyCycle']['address']
        status_address = self.config['Status']['address']
        try:
            modbus_client_manager.get_connected_client().write_registers(duty_address, values=[100])
            modbus_client_manager.get_connected_client().write_coil(status_address, bool(1))
        except Exception as e:
            print(f"Error opening pump {self.name}: {e}")
        pass

    def update_data(self, data: Dict):
        self.data = data

        pass

    def _check_state(self, data: Dict):

        pass
