from app.models.Emiter import emiter
from app.utils import set_timeout
from typing import Dict

class Light():
    def __init__(self, address, state=0) -> None:
        self._address = address
        self._falsh_task = None
        self.state = state

    def _change_state(self, state, flag=False):
        if self.state == int(state):
            return
        if not flag:
            if self._falsh_task != None:
                self._falsh_task.cancel()
                self._falsh_task = None
        write_value = bool(state)
        emiter.emit('modbus_client_write', 'write_coils', self._address, [write_value])

    def open(self, flag = False):
        self._change_state(True, flag)
    
    def close(self, flag = False):
        self._change_state(False, flag)

    def flash(self, duration=0.5):
        if self.state == -1:
            return
        self.state = -1
        def _falsh():
            self.open(True)
            def _close():
                self.close(True)
                self._falsh_task = set_timeout(_falsh, duration)
            self._falsh_task = set_timeout(_close, _close)
        _falsh()

class LightManager():
    def __init__(self, lights: Dict[str, Light]) -> None:
        self.lights: Dict[str, Light] = lights

    def change_state(self, state, name):
        def _change_state(light: Light, state):
            if state == 0:
                light.close()
            elif state == 1:
                light.open()
            elif state == -1:
                light.flash()
        
        if name is None:
            for light in self.lights.values():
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

r_light = Light(776)
g_light = Light(777)
y_light = Light(778)

light_manager = LightManager({'r': r_light, 'g': g_light, 'y': y_light})

emiter.on('change_light_state')
def change_light_state(name, state):
    light_manager.change_state(name, state)