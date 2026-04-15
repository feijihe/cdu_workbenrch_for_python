import re
from app.utils.evaluate_expression import evaluate_expression
from ..Sensor import Sensor, FanSensor, PumpSensor, ValveSensor, ReadOnlySensor

# 合并配置, 将多个连续地址的配置合并为一个配置项
# 例如:
# 输入:
# {
#     "Supply_Pressure_P1": {
#         "key": "value",
#         "address": 3392,
#         "count": 1,
#         "slave": 1,
#         "method": "read_holding_registers",
#     },
#     "Supply_Pressure_P2": {
#         "key": "value",
#         "address": 3393,
#         "count": 1,
#         "slave": 1,
#         "method": "read_holding_registers",
#     },
# }
# 输出:
# [
#     {
#         "key": "value",
#         "address": 3392,
#         "count": 2,
#         "slave": 1,
#         "method": "read_holding_registers",
#     },
# ]


def generate_merged_config(config):
    defaults = config.get('defaults')
    devices = config.get('devices')
    # 按key、slave和method分组所有配置项
    key_slave_method_groups = {}
    for _, device_configs in devices.items():
        for key in device_configs:
            item = device_configs[key]
            # key = config_item["key"]
            slave = item.get("slave", defaults.get("slave"))
            read_method = item.get("read_method", defaults["param_defaults"][key].get("read_method", None))
            write_method = item.get("write_method", defaults["param_defaults"][key].get("write_method", None))
            group_key = (key, slave, read_method, write_method)
            if group_key not in key_slave_method_groups:
                key_slave_method_groups[group_key] = []
            key_slave_method_groups[group_key].append(item["address"])

    merged_config = []
    # 处理每个组
    for (key, slave, read_method, write_method), addresses in key_slave_method_groups.items():
        # 排序地址
        sorted_addresses = sorted(addresses)

        # 找出所有连续的地址段
        continuous_segments = []
        i = 0
        while i < len(sorted_addresses):
            start = sorted_addresses[i]
            j = i + 1
            while (
                j < len(sorted_addresses)
                and sorted_addresses[j] == sorted_addresses[j - 1] + 1
            ):
                j += 1
            continuous_segments.append({"start": start, "count": j - i})
            i = j

        # 处理连续段
        single_addresses = []
        for segment in continuous_segments:
            if segment["count"] > 1:
                # 如果有单独地址积累，先添加它们
                if single_addresses:
                    merged_config.append(
                        {
                            "key": key,
                            "address": single_addresses[0] if len(single_addresses) == 1 else single_addresses,
                            "count": len(single_addresses),
                            "slave": slave,
                            "read_method": read_method,
                            "write_method": write_method,
                        }
                    )
                    single_addresses = []
                # 添加长段
                merged_config.append(
                    {
                        "key": key,
                        "address": segment["start"],
                        "count": segment["count"],
                        "slave": slave,
                        "read_method": read_method,
                        "write_method": write_method,
                    }
                )
            else:
                # 积累单独地址
                single_addresses.append(segment["start"])

        # 添加剩余的单独地址
        if single_addresses:
            merged_config.append(
                {
                    "key": key,
                    "address": single_addresses[0] if len(single_addresses) == 1 else single_addresses,
                    "count": len(single_addresses),
                    "slave": slave,
                    "read_method": read_method,
                    "write_method": write_method,
                }
            )

    return merged_config


def get_is_consecutive(addresses):
    if not isinstance(addresses, list):
        return False
    sorted_addresses = sorted(addresses)
    for i in range(1, len(sorted_addresses)):
        if sorted_addresses[i] != sorted_addresses[i - 1] + 1:
            return False
    return True

# # 辅助函数：处理Modbus响应并提取数据
# def process_modbus_response(response, address=None, total_count=None, is_single=False):
#     # 检查错误
#     if response.isError():
#         error_msg = f"地址 {address} 读取错误: {response}" if address else f"读取错误: {response}"
#         print(error_msg)
#         return None
    
#     # 根据读取方法提取数据
#     if read_method == "read_coils" or read_method == "read_discrete_inputs":
#         if is_single:
#             return response.bits[0]
#         return response.bits[:total_count] if total_count else response.bits
#     else:
#         if is_single:
#             return response.registers[0]
#         return response.registers[:total_count] if total_count else response.registers

def find(lst, fn):
    for i in range(len(lst)):
        if fn(lst[i], i, lst):
            return lst[i]
    return None


def merge_modbus_data(config_list, result_list):
    """
    将 Modbus 配置列表和结果列表合并为统一格式的数据
    
    参数:
    config_list: 配置信息列表，包含每个键的元信息
    result_list: 结果数据列表，与配置列表一一对应
    
    返回:
    合并后的数据列表，每个元素是一个包含所有键的字典
    """
    # 步骤1: 收集每个键对应的值列表
    key_to_lists = {}
    for config, values in zip(config_list, result_list):
        key = config['key']
        if key not in key_to_lists:
            key_to_lists[key] = []
        key_to_lists[key].append(values)
    
    # 步骤2: 将每个键的值列表连接成一个列表
    key_to_combined = {}
    for key, lists in key_to_lists.items():
        combined = []
        for lst in lists:
            combined.extend(lst)
        key_to_combined[key] = combined
    
    # 步骤3: 确定最大长度（所有键中最长的值列表长度）
    max_length = max(len(values) for values in key_to_combined.values())
    
    # 步骤4: 确保所有键的值列表长度一致（不足的用None填充）
    for key in key_to_combined:
        current_length = len(key_to_combined[key])
        if current_length < max_length:
            key_to_combined[key].extend([None] * (max_length - current_length))
    
    # 步骤5: 创建结果列表
    result = []
    for i in range(max_length):
        obj = {}
        for key in key_to_combined:
            obj[key] = key_to_combined[key][i]
        result.append(obj)
    
    return result

def get_sensor_class_by_name(name:str) -> type[Sensor]:
    sensor_class_dict = {
        'Pumps': PumpSensor,
        'Fans': FanSensor,
        'Valves': ValveSensor,
    }

    sensor_class = sensor_class_dict.get(name, None)
    if sensor_class is None:
        # raise ValueError(f"Sensor {name} not found")
        return ReadOnlySensor
    return sensor_class

def get_write_value(value, config):
    write_value = value
    _write_formula = config.get('write_formula')
    write_formula = get_formula(_write_formula, value)
    if write_formula is not None:
        try:
            if isinstance(write_formula, int) or isinstance(write_formula, float):
                return write_formula
            expression = re.sub(r'\$([A-Za-z0-9_]+)', str(write_value), write_formula)
            write_value = int(evaluate_expression(expression))
        except Exception as e:
            raise ValueError(f"写入公式计算失败: {str(e)}") from e
    return int(write_value)

def get_variable_value(var_name):
    from app import sensor_config

    var_config= sensor_config.config.get('variables', {}).get(var_name)
    if var_config is None:
        print(f'Variable {var_name} not found')
        return None
    try:
        val = var_config.get('value', 0)
        value_list = var_config.get('values', [])
        value_dict = {"value": item.get('value', 0) for item in value_list if item.get('id') == val}
        return value_dict.get('value')
    except Exception as e:
        print(f"获取变量值失败: {str(e)}")
        return None

def get_formula(formula: str | dict | None, value) -> str | None:
    if isinstance(formula, str) or formula is None:
        return formula
    elif isinstance(formula, list):
        try:
            for config in formula:
                range = config['range']
                if value >= range["from"] and value < range["to"]:
                    return config["formula"]
        except:
            return None
    return None

def handle_trigger(trigger: dict | str | None):
    if trigger == None:
        return
    from app import plugin_manager
    from app.models.Emiter import emiter

    if isinstance(trigger, str):
        if trigger == 'shutdown':
            emiter.emit('auto_shutdown')
        return

    plugin_name = trigger['plugin']
    sensor_name = trigger['sensor']
    # key = trigger.get('key', 'value')
    plugin = plugin_manager.get_plugin_by_name(plugin_name)
    if plugin is None:
        return
    sensor = plugin.get_sensor_by_name(sensor_name)
    if sensor is None:
        return
    sensor.open(trigger['value'])

def is_pump_open():
    from app import plugin_manager

    pump1_duty = plugin_manager.get_sensor_value('Pumps', 'Pump1', 'Speed') or 0
    pump2_duty = plugin_manager.get_sensor_value('Pumps', 'Pump2', 'Speed') or 0
    return pump1_duty > 1000 or pump2_duty > 1000

def is_continuous_comparison(config: dict):
    from app import system_state

    is_shutdown_comparison = config.get('is_shutdown_comparison', True) # 停机后是否检查
    is_pump_close_comparison = config.get('is_pump_close_comparison', True) # 关闭泵后是否检查

    return (not is_shutdown_comparison and not system_state.state) or (not is_pump_close_comparison and not is_pump_open())

def check_sensor_alarm(config: dict, value: float):
    from app.models.Emiter import emiter
    from app.models.utils import compare, get_write_method_by_type

    alarm_address = config.get('alarm_address', config.get('address'))
    if not is_continuous_comparison(config) and not compare(value, config.get('value'), config['comparator']):
        emiter.emit('modbus_client_write', get_write_method_by_type('coils'), alarm_address, [1], 1)
        # emiter.emit('mb_server_set_values', 'coils', alarm_address, [1])
        return True
    emiter.emit('modbus_client_write', get_write_method_by_type('coils'), alarm_address, [0], 1)
    # emiter.emit('mb_server_set_values', 'coils', alarm_address, [0])
    return False

def close_other_pumps(name, id = None):
    """
    关闭其他传感器
    """
    from app import plugin_manager

    plugin = plugin_manager.get_plugin_by_name(name)
    if not plugin:
        return
    
    try:
        for sensor in plugin.sensors.values():
            if sensor.name != id:
                sensor.close()
        # print(f'[plugin_control_close_other_sensors] sensor id {id} is not exist')
    except Exception as e:
        error_msg = f"插件{name}关闭异常: {str(e)}"
        print(error_msg)
        return error_msg

def plugin_control_by_name(name: str, values: dict, id: str | None = None, is_save: bool = True) -> tuple[bool, str]:
    """处理插件控制事件
    
    Args:
        name: 插件名称
        values: 控制参数值
        id: 可选的插件ID
        
    Returns:
        成功时返回True，失败时返回错误信息
    """
    from app import plugin_manager

    plugin = plugin_manager.get_plugin_by_name(name)
    if not plugin:
        return False, f'插件 {name} 不存在'
    
    try:
        if id is not None:
            valid, result = plugin.validate_query(id)
            if not valid:
                print(f"插件{name}查询参数校验失败: {result}")
                return False, result
        
        valid, result = plugin.validate_body(values)
        if not valid:
            print(f"插件{name}参数校验失败: {result}")
            return False, result
        
        success, res = plugin.write_modbus(values, id, is_save)
        if not success:
            print(f"插件{name}写入失败: {res}")
            return False, res
        
        return True, ''
    except Exception as e:
        error_msg = f"插件{name}控制异常: {str(e)}"
        print(error_msg)
        return False, error_msg

def plugin_control_by_address(address: int, values: list[int]) -> bool:
    """通过索引控制插件
    
    Args:
        index: 插件索引
        address: 寄存器地址
        values: 写入的值
        
    Returns:
        bool: 操作是否成功
    """
    from app import system_state, plugin_manager
    
    if not system_state.state:
        print('系统未运行，无法控制插件')
        return False
        
    try:
        if address not in plugin_manager._address_config:
            print(f'写入失败, 地址 {address} 不存在')
            return False

        config = plugin_manager._address_config[address]
        plugin_index = config.get('index') 
        plugin = plugin_manager.get_plugin_by_index(plugin_index)
        if not plugin:
            print(f'未找到索引为{plugin_index}的插件')
            return False
        sensor_name = config.get('name')
        
        if sensor_name is None:
            sensor_list = plugin.get_sensors
        else:
            sensor_list = [sensor for sensor in plugin.get_sensors if sensor.name == sensor_name]
        for sensor in sensor_list:
            sensor.open(values[0])
        return True
    except Exception as e:
        print(f'插件控制异常: {str(e)}')
        return False

def is_disable_sensor(sensor_name: str) -> bool:
    from app import sensor_config

    return sensor_config.config.get('sensors', {}).get('disable', {}).get(sensor_name, {}).get('value', False)
