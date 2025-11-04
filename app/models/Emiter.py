from typing import Dict, List, Callable
from unittest import result



class Emiter:
    def __init__(self, name: str):
        self.name = name
        self._events: Dict[str, List[Callable]] = {}
    
    def emit(self, event: str, *args, **kwargs):
        """发送事件"""
        callbacks = self._events.get(event, [])
        result = []
        for callback in callbacks:
            res = callback(*args, **kwargs)
            if res is not None:
                result.append(res)
        return result
    
    def on(self, event: str):
        """注册事件回调"""
        def decorator(func: Callable):
            self._events.setdefault(event, []).append(func)
            return func
        return decorator
    
    def off(self, event: str, callback: Callable):
        """注销事件回调"""
        callbacks = self._events.get(event, [])
        if callback in callbacks:
            callbacks.remove(callback)

emiter = Emiter("app")
