import inspect
from typing import Callable


class Emiter:
    def __init__(self, name: str):
        self.name = name
        self._events: dict[str, list[Callable]] = {}
    
    def emit(self, event: str, *args, **kwargs):
        """发送事件
        
        Args:
            event: 事件名称
            *args: 传递给回调函数的位置参数
            **kwargs: 传递给回调函数的关键字参数
        
        Returns:
            如果所有回调都是同步的，返回结果列表
            如果有异步回调，返回一个需要await的协程对象
        """
        callbacks = self._events.get(event, [])
        result = []
        has_async = False
        
        # 检查是否有异步回调
        for callback in callbacks:
            if inspect.iscoroutinefunction(callback):
                has_async = True
                break
        
        if not has_async:
            # 所有回调都是同步的，直接执行
            for callback in callbacks:
                res = callback(*args, **kwargs)
                if res is not None:
                    result.append(res)
            return result
        else:
            # 有异步回调，返回协程对象
            async def async_emit():
                async_result = []
                for callback in callbacks:
                    if inspect.iscoroutinefunction(callback):
                        res = await callback(*args, **kwargs)
                    else:
                        res = callback(*args, **kwargs)
                    if res is not None:
                        async_result.append(res)
                return async_result
            return async_emit()
    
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
