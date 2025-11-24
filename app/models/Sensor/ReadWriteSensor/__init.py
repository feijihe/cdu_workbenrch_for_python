from .. import Sensor
from typing import Dict
from app.models.Emiter import emiter


class ReadWriteSensor(Sensor):
    def __init__(self, name: str, config: Dict, default_config: Dict):
        super().__init__(name, config, default_config)
    
    def close(self):
        duty_address = self.config['DutyCycle']['address']

        emiter.emit('modbus_client_write', 'write_registers', duty_address, [0])
    
    def open(self):
        duty_address = self.config['DutyCycle']['address']
    
        emiter.emit('modbus_client_write', 'write_registers', duty_address, [100])
    
