from email.policy import default
import asyncio
from app.models.PID import PID
from app.models.Emiter import emiter
from typing import Any, Callable, TypeVar, ParamSpec
from app.utils.types import TimeZoneConstant, ConfigType
from collections.abc import Awaitable
from .cronScheduler import cron_scheduler
import yaml

P = ParamSpec('P')
R = TypeVar('R')

async def async_scheduler(task_function: Callable[..., None], interval: float=2.0):
    """
    异步任务调度器，按指定间隔执行传入的函数
    
    参数:
    task_function: 要执行的异步或同步函数
    interval: 执行间隔（秒），默认为2秒（优化后）
    
    返回:
    asyncio.Task: 任务对象，可用于取消任务
    """
    async def schedule_task():
        while True:
            # 记录开始时间，用于性能监控
            start_time = asyncio.get_event_loop().time()
            
            # 使用ensure_future执行任务，避免阻塞事件循环
            try:
                if asyncio.iscoroutinefunction(task_function):
                    # 异步函数直接等待
                    await task_function()
                else:
                    # 同步函数在默认执行器中运行，避免阻塞事件循环
                    await asyncio.to_thread(task_function)
            except Exception as e:
                import traceback
                traceback.print_exc()
                print(f"异步任务执行错误: {e}")
            
            # 计算实际执行时间
            execution_time = asyncio.get_event_loop().time() - start_time
            # 动态调整睡眠时间，确保总间隔接近目标值
            sleep_time = max(0.1, interval - execution_time)  # 至少睡眠0.1秒
            
            await asyncio.sleep(sleep_time)
    
    # 创建并启动任务
    task = asyncio.create_task(schedule_task())
    return task

def set_timeout(func: Callable[P, R], timeout: float=1.0, *args: P.args, **kwargs: P.kwargs) -> asyncio.Task[None] | None:
    """
    设置函数超时时间
    
    参数:
    func: 要执行的函数（支持异步和同步函数）
    timeout: 超时时间（秒），默认为1秒
    *args: 传递给函数的位置参数
    **kwargs: 传递给函数的关键字参数
    
    返回:
    asyncio.Task: 任务对象，可用于取消任务
    """
    if timeout < 0:
        return None
    async def timeout_task():
        await asyncio.sleep(timeout)
        # 检测func是否为异步函数
        if asyncio.iscoroutinefunction(func):
            # 异步函数需要使用await调用
            await func(*args, **kwargs)
        else:
            # 同步函数直接调用
            func(*args, **kwargs)
    
    # 创建并启动任务
    task = asyncio.create_task(timeout_task())
    return task

def set_interval_fn(funt: Callable[P, R], interval: float=1.0, *args: P.args, **kwargs: P.kwargs) -> asyncio.Task[None] | None:
    """
    设置函数执行间隔
    
    参数:
    funt: 要执行的函数（支持异步和同步函数）
    interval: 执行间隔（秒），默认为1秒
    *args: 传递给函数的位置参数
    **kwargs: 传递给函数的关键字参数
    
    返回:
    asyncio.Task: 任务对象，可用于取消任务
    """
    if interval < 0:
        return None
    async def interval_task():
        while True:
            await asyncio.sleep(interval)
            # 检测funt是否为异步函数
            if asyncio.iscoroutinefunction(funt):
                # 异步函数直接等待
                await funt(*args, **kwargs)
            else:
                # 同步函数在默认执行器中运行，避免阻塞事件循环
                await asyncio.to_thread(funt, *args, **kwargs)
    
    # 创建并启动任务
    task = asyncio.create_task(interval_task())
    return task

def run_async_scheduler(func: Callable[P, Awaitable[R]], *args: P.args, **kwargs: P.kwargs):
    """
    运行异步任务调度器
    
    参数:
    func: 要执行的异步函数
    *args: 传递给异步函数的参数
    """
    loop = None  # 初始化loop为None，避免可能的未定义错误
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        # 在新的事件循环中运行异步任务
        loop.run_until_complete(func(*args, **kwargs))
        # 保持事件循环运行
        loop.run_forever()
    except Exception as e:
        print(f"异步调度器运行错误: {e}")
    finally:
        if loop is not None:  # 只有当loop被成功定义时才关闭
            loop.close()

def unit_convert(value: int, unit: str) -> int:
    if unit == "S":
        return value * 1000
    elif unit == "MS":
        return value
    else:
        return -1

def get_pid_object(config: Any, target_value: float):
    [Kp, Ki, Kd, Dt, *rest] = config
    [min_value, max_value] = [0, 100]
    if len(rest) == 2:
        min_value = rest[0].get("value", 0)
        max_value = rest[1].get("value", 100)
    option = {
        "Kp": Kp.get("value", 0),
        "Ki": Ki.get("value", 0),
        "Kd": Kd.get("value", 0),
        "Dt": Dt.get("value", 0),
        "min_value": min_value,
        "max_value": max_value,
        "target_value": target_value,
    }

    return PID(option)

def format_times(s: int) -> tuple[list[int], list[str]]:
    """
    格式化时间，将秒转换为更大的时间单位
    """
    if s < 60:
        return [s], ["秒"]
    elif s < 3600:
        m = s // 60
        s = s % 60
        return [m, s], ["分钟", "秒"]
    elif s < 86400:
        h = s // 3600
        m = s // 60 % 60
        s = s % 60
        return [h, m, s], ["小时", "分钟", "秒"]
    else:
        d = s // 86400
        h = s // 3600 % 24
        m = s // 60 % 60
        s = s % 60
        return [d, h, m, s], ["天", "小时", "分钟", "秒"]

def get_next_item_in_list(item_list: list[R], cur_item: R | None = None) -> R | None:
    """
    获取列表中当前项的下一项
    """
    if len(item_list) == 0:
        return None
    if len(item_list) == 1:
        return item_list[0]
    if cur_item is None:
        return item_list[0]
    if cur_item not in item_list:
        return item_list[0]
    current_index = item_list.index(cur_item)
    if current_index == len(item_list) - 1:
        return item_list[0]
    else:
        return item_list[current_index + 1]

def get_formatted_datetime(timestamp: float | None = None, tz_offset: TimeZoneConstant = 8):
    """
    获取格式为 '[YYYY-MM-DD HH:MM:SS +TZOFFSET]' 的时间字符串
    
    参数:
    timestamp: 指定的时间戳，如果为None则使用当前时间
    tz_offset: 时区偏移，默认8（北京时间）
    
    返回:
    str: 格式化的时间字符串，如 '[2025-10-28 13:42:33 +0800]'
    """
    from datetime import datetime
    
    # 如果没有提供时间戳，使用当前时间
    if timestamp is None:
        dt = datetime.now()
    else:
        dt = datetime.fromtimestamp(timestamp)
    
    # 调整时区偏移
    tz_str = f"{tz_offset:+03d}00"  # 格式化为 +0800 这样的形式
    
    # 格式化时间
    formatted_time = f"[{dt.strftime('%Y-%m-%d %H:%M:%S')} {tz_str}]"
    
    return formatted_time

# 辅助函数
def schedule_cron_job(func: Callable[P, R], cron_expression: str, *args: P.args, **kwargs: P.kwargs) -> str:
    """
    辅助函数：根据 cron 表达式执行任务函数
    
    Args:
        func: 要执行的函数
        cron_expression: cron 表达式
        *args, **kwargs: 传递给函数的参数
    
    Returns:
        job_id: 任务ID
    """
    
    return cron_scheduler.add_cron_job(func, cron_expression, job_id=None, *args, **kwargs)

def get_global_config() -> dict[Any, Any]:
    default_config, global_config = {}, {}
    try:
        with open('configuration/global_config/default.yaml', 'r') as file:
            default_config = yaml.safe_load(file) or {}
        
        with open('configuration/global_config/config.yaml', 'r') as file:
            global_config = yaml.safe_load(file) or {}
        
        # 递归合并默认配置和实际配置
        def merge_configs(default: dict[str, Any], actual: Any):
            if not isinstance(actual, dict):
                return default
            
            result = default.copy()
            for key, value in actual.items():
                if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                    # 递归合并嵌套字典
                    result[key] = merge_configs(result[key], value)
                else:
                    # 直接覆盖或添加非嵌套值
                    result[key] = value
            return result
        
        # 应用默认值
        global_config = merge_configs(default_config, global_config)
        return global_config
    except Exception as e:
        print(f"读取全局配置文件失败: {e}")
        # 如果读取失败，返回默认配置
        return default_config

def to_u16(value: int) -> int:
    """
    将整数转换为无符号16位整数
    """
    return (value + 0x10000) & 0xFFFF

def to_i16(value: int) -> int:
    """
    将无符号16位整数转换为有符号16位整数
    """
    if value > 0x7FFF:
        return value - 0x10000
    return value

def _parse_path(path: str) -> list[str | int]:
    """
    解析路径字符串，支持点分隔键和[]格式的数组索引
    
    Args:
        path: 路径字符串，如 "a.b[0].c[1].d"
        
    Returns:
        解析后的键和索引列表，如 ["a", "b", 0, "c", 1, "d"]
    """
    keys: list[str | int] = []
    i = 0
    length = len(path)
    
    while i < length:
        # 跳过点号
        if path[i] == '.':
            i += 1
            continue
            
        # 处理[]格式的数组索引
        elif path[i] == '[':
            # 找到对应的]位置
            j = path.find(']', i)
            if j == -1:
                raise ValueError(f"路径格式错误：缺少闭合的]，路径: {path}")
                
            # 提取索引数字并转换为整数
            index_str = path[i+1:j]
            if not index_str.isdigit():
                raise ValueError(f"路径格式错误：数组索引必须是数字，路径: {path}")
                
            keys.append(int(index_str))
            i = j + 1
            continue
            
        # 处理普通键
        else:
            # 找到下一个点号或[的位置
            j = i
            while j < length and path[j] not in ['.', '[']:
                j += 1
                
            # 提取键
            key = path[i:j]
            if key:
                keys.append(key)
                
            i = j
    
    return keys

def get_dict_value_by_path(dict_data: dict[str, Any], path: str) -> Any:
    """
    根据路径获取字典中的值，支持[]格式的数组索引
    
    Args:
        dict_data: 要搜索的字典数据
        path: 路径字符串，支持点分隔键和[]格式的数组索引，如 "a.b[0].c"
        
    Returns:
        找到的值，如果路径不存在则返回None
    """
    keys = _parse_path(path)
    value = dict_data
    
    for key in keys:
        # 检查key是否在value中，区分字典和列表
        is_in = False
        if isinstance(value, dict):
            is_in = key in value
        elif isinstance(value, list):  # pyright: ignore[reportUnnecessaryIsInstance]
            # 对于列表，检查key是否是有效的整数索引
            if isinstance(key, int):
                is_in = 0 <= key < len(value)  # pyright: ignore[reportUnknownArgumentType]
        
        if is_in:
            value = value[key]  # pyright: ignore[reportArgumentType, reportCallIssue, reportUnknownVariableType]
        else:
            print(f'路径不存在: {path}')
            return None
    
    return value   # pyright: ignore[reportUnknownVariableType]

def set_dict_value_by_path(dict_data: ConfigType, path: str, value: Any):
    """
    根据路径设置字典中的值，支持[]格式的数组索引，如果路径不存在则报错
    
    Args:
        dict_data: 要修改的字典数据
        path: 路径字符串，支持点分隔键和[]格式的数组索引，如 "a.b[0].c"
        value: 要设置的值
        
    Raises:
        KeyError: 路径中的键不存在
        TypeError: 路径节点类型不正确
        IndexError: 列表索引超出范围
    """
    keys = _parse_path(path)
    current = dict_data
    
    # 遍历路径中的每个键（除了最后一个）
    for i, key in enumerate(keys[:-1]):
        # 检查当前对象类型
        if isinstance(current, dict):
            if key not in current:
                raise KeyError(f"路径不存在: {'.'.join(str(k) if isinstance(k, int) else k for k in keys[:i+1])}")
            current = current[key] # type: ignore
        elif isinstance(current, list):
            if not isinstance(key, int):
                raise TypeError(f"列表索引必须是整数，路径: {'.'.join(str(k) if isinstance(k, int) else k for k in keys[:i+1])}")
            if key < 0 or key >= len(current):
                raise IndexError(f"列表索引超出范围: {'.'.join(str(k) if isinstance(k, int) else k for k in keys[:i+1])}, 有效范围: 0-{len(current)-1}")
            current = current[key]
        else:
            raise TypeError(f"路径中间节点必须是字典或列表，路径: {'.'.join(str(k) if isinstance(k, int) else k for k in keys[:i+1])}, 当前类型: {type(current).__name__}")
    
    # 处理最后一个键
    last_key = keys[-1]
    
    if isinstance(current, dict):
        if last_key not in current:
            raise KeyError(f"路径不存在: {'.'.join(str(k) if isinstance(k, int) else k for k in keys)}")
        current[last_key] = value # type: ignore
    elif isinstance(current, list):
        if not isinstance(last_key, int):
            raise TypeError(f"列表索引必须是整数，路径: {'.'.join(str(k) if isinstance(k, int) else k for k in keys)}")
        if last_key < 0 or last_key >= len(current):
            raise IndexError(f"列表索引超出范围: {'.'.join(str(k) if isinstance(k, int) else k for k in keys)}, 有效范围: 0-{len(current)-1}")
        current[last_key] = value
    else:
        raise TypeError(f"路径最后节点必须是字典或列表，路径: {'.'.join(str(k) if isinstance(k, int) else k for k in keys)}, 当前类型: {type(current).__name__}")

def get_key_map_path(dict_data: dict[str, Any], key: str, default_path: str = '') -> dict[str, list[str]]:
    """
    获取字典中所有指定键的路径
    
    Args:
        dict_data: 要搜索的字典数据
        key: 要查找的键名
        default_path: 默认路径前缀
        
    Returns:
        字典，键为找到的值，值为对应的路径
    """
    res = {}
    
    def search_path(current_data: dict[str, Any] | list[Any], current_path: str=''):
        # 如果是字典
        if isinstance(current_data, dict):
            # 检查当前字典是否包含目标键
            if key in current_data:
                current_key = current_data[key]
                if current_key in res:
                    res[current_key].append(current_path)
                else:
                    res[current_key] = [current_path]
            
            # 递归搜索字典的所有值
            for k, v in current_data.items():
                # 构建新路径
                new_path = k if current_path == '' else f'{current_path}.{k}'
                search_path(v, new_path)
        
        # 如果是列表
        elif isinstance(current_data, list):  # pyright: ignore[reportUnnecessaryIsInstance]
            # 遍历列表中的每个元素
            for i, item in enumerate(current_data):
                # 构建新路径，使用[i]格式表示数组索引
                new_path = f'{current_path}[{i}]' if current_path != '' else str(i)
                search_path(item, new_path)
    
    search_path(dict_data, default_path)
    return res

def get_path_and_type_with_address(dict_data: dict[str, Any]) -> dict[int, dict[str, str]]:
    res = {}
    address_path = get_key_map_path(dict_data, 'address')
    for address, path_list in address_path.items():
        for path in path_list:
            config: dict[str, Any] | None = get_dict_value_by_path(dict_data, path)
            if config is None:
                continue
            if address not in res:
                res[address] = {}
            data_type: str = config.get('data_type', 'holding_registers')
            res[address][data_type] = path
    return res

def calc_times(hour: int, minute: int, second: int) -> int:
    """
    计算总秒数
    """
    return hour * 3600 + minute * 60 + second

from app.models.TimeZoneClock import TimerZone
def get_time_zone_offset(index: TimeZoneConstant) -> TimerZone:
    """
    获取时区偏移量（秒）
    """
    # from app.models.TimeZoneClock import TimerZone

    time_zone_list: list[TimerZone] = [
        TimerZone.UTC_MINUS_12, 
        TimerZone.UTC_MINUS_11, 
        TimerZone.UTC_MINUS_10, 
        TimerZone.UTC_MINUS_9, 
        TimerZone.UTC_MINUS_8, 
        TimerZone.UTC_MINUS_7, 
        TimerZone.UTC_MINUS_6, 
        TimerZone.UTC_MINUS_5, 
        TimerZone.UTC_MINUS_4, 
        TimerZone.UTC_MINUS_3, 
        TimerZone.UTC_MINUS_2, 
        TimerZone.UTC_MINUS_1, 
        TimerZone.UTC, 
        TimerZone.UTC_PLUS_1, 
        TimerZone.UTC_PLUS_2, 
        TimerZone.UTC_PLUS_3, 
        TimerZone.UTC_PLUS_4, 
        TimerZone.UTC_PLUS_5, 
        TimerZone.UTC_PLUS_6, 
        TimerZone.UTC_PLUS_7, 
        TimerZone.UTC_PLUS_8, 
        TimerZone.UTC_PLUS_9, 
        TimerZone.UTC_PLUS_10, 
        TimerZone.UTC_PLUS_11, 
        TimerZone.UTC_PLUS_12
    ]
    try:
        time_zone = time_zone_list[index]
        return time_zone
    except ValueError:
        print(f"无效的时区索引: {index}")
        return TimerZone.UTC

def set_registers_values(config: dict[str, Any] | list[Any], child_key: str='children'):
    if isinstance(config, list):
        for cfg in config:
            set_registers_values(cfg, child_key)
        return
    address = config.get('address')
    decimal_places = config.get('decimal_places', 0)
    value = config.get('value', 0)
    if decimal_places > 0:
        value = value * (10 ** decimal_places)
    write_value = to_u16(int(value))
    data_type = config.get('data_type', 'holding_registers')
    if address is not None:
        # mb_server_app.set_values(data_type, address, [write_value])
        emiter.emit('mb_server_set_values', data_type, address, [write_value])
    if child_key in config and isinstance(config[child_key], list):
        for child in config[child_key]:
            set_registers_values(child)

def write_registers_by_config(config: dict):
    for cfg in config.values():
        set_registers_values(cfg)

def calc_config_value(value: int, decimal_places: int = 0) -> int | float:
    """
    计算寄存器值
    """
    value = to_i16(value)
    if decimal_places > 0:
        value = round(value / (10 ** decimal_places), decimal_places)
    return value

def set_config_value_by_path(config: dict[str, Any], path: str, new_value: Any) -> bool:
    """
    根据路径设置寄存器值
    """
    _config = get_dict_value_by_path(config, path)
    if _config is None:
        print(f'{path} not exit.', config)
        return False
    key: str = _config.get('key', 'value')
    decimal_places: int = _config.get('decimal_places', 0)
    if decimal_places > 0:
        new_value = calc_config_value(new_value, decimal_places)
    old_value = _config.get(key)
    if old_value is None:
        print(f'{path} not exit.', config)
        return False
    if old_value == new_value:
        print(f'{path} value not change.')
        return False
    set_dict_value_by_path(config, f"{path}.{key}", new_value) # type: ignore
    return True

def get_cpu_temperature() -> float:
    """
    获取CPU温度（摄氏度）
    """
    try:
        with open('/sys/class/thermal/thermal_zone0/temp', 'r') as file:
            temp = int(file.read().strip()) / 1000.0
        return temp
    except Exception as e:
        print(f"获取CPU温度失败: {e}")
        return 0.0
