import asyncio

def debounce(wait_time):
    """
    创建一个防抖装饰器，确保被装饰的函数只在最后一次调用后的指定时间才执行
    
    参数:
    wait_time: 等待时间（秒），在函数最后一次调用后等待该时间才执行
    
    返回:
    function: 防抖装饰器
    
    用法示例:
    >>> @debounce(0.5)
    >>> def my_function():
    >>>     print("Function executed")
    >>> 
    >>> # 连续调用3次，但只会执行一次（最后一次调用后0.5秒）
    >>> my_function()
    >>> my_function()
    >>> my_function()
    """
    def decorator(func):
        # 存储当前的任务对象
        task = None
        
        async def async_wrapper(*args, **kwargs):
            nonlocal task
            # 取消之前的任务（如果存在）
            if task is not None:
                task.cancel()
                task = None
            
            async def delayed_execution():
                try:
                    if asyncio.iscoroutinefunction(func):
                        # 执行异步函数
                        await func(*args, **kwargs)
                    else:
                        # 执行同步函数
                        func(*args, **kwargs)
                except Exception as e:
                    print(f"防抖函数执行错误: {e}")
            
            # 创建新的延迟执行任务
            task = asyncio.create_task(asyncio.sleep(wait_time))
            try:
                # 等待延迟时间
                await task
                # 延迟后执行函数
                await delayed_execution()
            except asyncio.CancelledError:
                # 任务被取消时不执行函数
                pass
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            # 为同步函数创建一个包装器，返回协程函数
            def wrapper(*args, **kwargs):
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    # 如果事件循环已在运行，创建任务但不等待
                    loop.create_task(async_wrapper(*args, **kwargs))
                else:
                    # 如果事件循环未运行，直接运行
                    loop.run_until_complete(async_wrapper(*args, **kwargs))
            return wrapper
    return decorator

from app.models.types import MergeConfig, RegishtersType, WriteMethod, ReadMethod
# 合并连续地址
def merge_contiguous_addresses(addresses: list[int], method: str) -> list[MergeConfig]:
    """
    合并连续的地址范围，返回一个列表，每个元素是一个字典，包含起始地址和地址数量
    
    参数:
    addresses: 一个整数列表，包含要合并的地址
    
    返回:
    list[dict]: 一个列表，每个元素是一个字典，包含起始地址和地址数量
    
    示例:
    >>> merge_contiguous_addresses([1, 2, 3, 5, 6, 8])
    [{'start': 1, 'count': 3}, {'start': 5, 'count': 2}, {'start': 8, 'count': 1}]
    """
    if not addresses:
        return []
    
    sorted_addresses = sorted(set(addresses))
    merged = []
    start = sorted_addresses[0]
    count = 1
    
    for i in range(1, len(sorted_addresses)):
        if sorted_addresses[i] == sorted_addresses[i-1] + 1:
            count += 1
        else:
            merged.append({'start': start, 'count': count, 'method': method})
            start = sorted_addresses[i]
            count = 1
    
    merged.append({'start': start, 'count': count, 'method': method})
    return merged

def compare(value, compare_value, comparator: str):
    if comparator == '>':
        return value > compare_value
    elif comparator == '<':
        return value < compare_value
    elif comparator == '>=':
        return value >= compare_value
    elif comparator == '<=':
        return value <= compare_value
    elif comparator == '==':
        return value == compare_value
    elif comparator == '!=':
        return value != compare_value
    elif comparator == 'range':
        return compare_value[0] <= value <= compare_value[1]
    elif comparator == 'out_range':
        return value < compare_value[0] or value > compare_value[1]
    else:
        return False

def get_write_method_by_type(data_type: RegishtersType) -> WriteMethod:
    if data_type == 'holding_registers':
        return 'write_registers'
    elif data_type == 'coils':
        return 'write_coils'
    elif data_type == 'input_registers':
        return 'write_input_registers'
    elif data_type == 'discrete_inputs':
        return 'write_discrete_inputs'
    else:
        return 'write_registers'

def get_read_method_by_type(data_type: RegishtersType) -> ReadMethod:
    if data_type == 'holding_registers':
        return 'read_holding_registers'
    elif data_type == 'coils':
        return 'read_coils'
    elif data_type == 'input_registers':
        return 'read_input_registers'
    elif data_type == 'discrete_inputs':
        return 'read_discrete_inputs'
    else:
        return 'read_holding_registers'

def is_pump_open():
    from app import plugin_manager

    pump1_duty = plugin_manager.get_sensor_value('Pumps', 'Pump1', 'Speed') or 0
    pump2_duty = plugin_manager.get_sensor_value('Pumps', 'Pump2', 'Speed') or 0
    
    return pump1_duty > 1000 or pump2_duty > 1000
