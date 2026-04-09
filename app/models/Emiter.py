from typing import Callable


class Emiter:
    def __init__(self, name: str):
        self.name = name
        self._events: dict[str, Callable] = {}
    
    def emit(self, event: str, *args, **kwargs):
        """发送事件"""
        callback = self._events.get(event)
        
        return callback(*args, **kwargs) if callback is not None else None
    
    def on(self, event: str):
        """注册事件回调"""
        def decorator(func: Callable):
            if event in self._events and self._events[event] is not None:
                print(f'[warning] event {event} already registered')
                return func
            self._events.setdefault(event, func)
            return func
        return decorator
    
    def off(self, event: str, callback: Callable):
        """注销事件回调"""
        if event in self._events and self._events[event] is not None:
            del self._events[event]
        else:
            print(f'[warning] event {event} not found')

emiter = Emiter("app")
