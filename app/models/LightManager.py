from app.models.Emiter import emiter
from app.utils import set_timeout
from typing import Dict
import yaml

class Light():
    def __init__(self, address, state=0) -> None:
        self._address = address
        self._falsh_task = None
        result = emiter.emit('modbus_client_read', 'read_coils', self._address, 1)
        self.state = 0 if len(result) == 0 else int(result[0][0])

    def change_state(self, state, flag=False):
        if self.state == int(state):
            return
        if not flag:
            self.state = int(state)
            if self._falsh_task != None:
                self._falsh_task.cancel()
                self._falsh_task = None
        write_value = bool(state)
        emiter.emit('modbus_client_write', 'write_coils', self._address, [write_value])

    def open(self, flag = False):
        self.change_state(True, flag)
    
    def close(self, flag = False):
        self.change_state(False, flag)

    def flash(self, duration=0.33):
        if self.state == -1:
            return
        self.state = -1
        def _falsh():
            if self.state != -1:
                return
            self.open(True)
            def _close():
                if self.state != -1:
                    return
                self.close(True)
                self._falsh_task = set_timeout(_falsh, duration)
            self._falsh_task = set_timeout(_close, duration)
        _falsh()

class LightManager():
    def __init__(self, lights: Dict[str, Light] = {}) -> None:
        self.lights: Dict[str, Light] = lights

    def init_lights(self):
        with open('app/configuration/light.yaml', 'r', encoding='utf-8') as file:
            lights_config = yaml.safe_load(file)
        
        for light_config in lights_config:
            name = light_config['name']
            light = Light(light_config['address'])
            self.lights[name] = light

    def change_state(self, state, name):
        def _change_state(light: Light, state):
            if state == 0:
                light.close()
            elif state == 1:
                light.open()
            elif state == -1:
                light.flash()
        
        if name is None:
            for name, light in self.lights.items():
                _change_state(light, state)
        else:
            light = self.lights.get(name)
            if light:
                _change_state(light, state)
    
    def close(self,name=None):
        self.change_state(0, name)
    
    def open(self, name=None):
        self.change_state(1, name)
    
    def flash(self, name=None):
        self.change_state(-1, name)
    
    def only_open(self, name):
        for _name, light in self.lights.items():
            light.open() if name == _name else light.close()

    def only_close(self, name):
        for _name, light in self.lights.items():
            light.close() if name == _name else light.open()

class Buzzer(Light):
    def __init__(self, address=771, state=0) -> None:
        super().__init__(address, state)
