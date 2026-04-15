from app.models.Emiter import emiter
from app.utils import set_timeout
from asyncio import Task

class Light():
    _address: int = 0
    state: int = 0
    _falsh_task: Task[None] | None = None
    def __init__(self, address: int) -> None:
        self._address = address
        self._falsh_task = None
        result = emiter.emit('modbus_client_read', 'read_coils', self._address, 1)
        assert isinstance(result, list)
        self.state = 0 if len(result) == 0 else int(result[0])

    def change_state(self, state: bool, flag: bool=False):
        if self.state == int(state):
            return
        from app import degbug_mode

        if degbug_mode.open:
            return
        if not flag:
            self.state = int(state)
            if self._falsh_task != None:
                _ = self._falsh_task.cancel()
                self._falsh_task = None
        write_value = bool(state)
        emiter.emit('modbus_client_write', 'write_coils', self._address, [write_value])

    def open(self, flag: bool = False):
        self.change_state(True, flag)
    
    def close(self, flag: bool = False):
        self.change_state(False, flag)

    def flash(self, duration: float=0.33):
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