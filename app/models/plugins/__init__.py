from abc import ABC, abstractmethod
from pymodbus.client import ModbusTcpClient
from typing import Any, Dict, Optional, Type, List
from .utils import get_is_consecutive, merge_modbus_data,generate_merged_config
from ..Sensor import Sensor, FanSensor, PumpSensor, FlowSensor, TemperatureSensor, PressureSensor
from app.models.Emiter import emiter
import re
from app.utils.evaluate_expression import evaluate_expression

# 延迟导入容器，用于解决循环引用问题
class LazyPluginImporter:
    """延迟导入插件类的容器，避免循环引用"""
    def __init__(self):
        self._plugins = {}
        self._imported = False
    
    def _do_import(self):
        if not self._imported:
            try:
                from .Fan import Fan
                from .Flow import Flow
                from .Pressure import Pressure
                from .Pump import Pump
                from .Temperature import Temperature
                
                self._plugins = {
                    'Fan': Fan,
                    'Flow': Flow,
                    'Pressure': Pressure,
                    'Pump': Pump,
                    'Temperature': Temperature
                }
                self._imported = True
            except ImportError as e:
                print(f"警告: 延迟导入插件类时出错: {e}")
    
    def __getattr__(self, name):
        self._do_import()
        if name in self._plugins:
            return self._plugins[name]
        raise AttributeError(f"模块 'app.models.plugins' 没有属性 '{name}'")

# 创建延迟导入实例
export = LazyPluginImporter()

# 定义公开导出列表
__all__ = ['Plugin', 'export', 'Fan', 'Flow', 'Pressure', 'Pump', 'Temperature']

# 动态导入处理函数
def _lazy_import_plugins():
    """在模块级别动态导入插件类"""
    global Fan, Flow, Pressure, Pump, Temperature
    
    try:
        from .Fan import Fan
        from .Flow import Flow
        from .Pressure import Pressure
        from .Pump import Pump
        from .Temperature import Temperature
    except ImportError as e:
        print(f"警告: 动态导入插件类时出错: {e}")

# 创建一个模块级别的getattr函数，在首次访问时执行导入
def __getattr__(name):
    if name in ['Fan', 'Flow', 'Pressure', 'Pump', 'Temperature']:
        _lazy_import_plugins()
        # 导入后，从全局命名空间获取
        return globals()[name]
    raise AttributeError(f"模块 'app.models.plugins' 没有属性 '{name}'")


class Plugin(ABC):
    modbus_client = None
    config: Dict[str, Any] = {}
    merged_config: Dict[str, Any] = {}
    is_sensor: bool = False
    name: str = ''
    can_write: bool = False
    SensorClass = Sensor

    def __init_subclass__(cls):
        # 检查子类是否定义了 'name' 静态属性
        if not hasattr(cls, "name"):
            raise TypeError(f"子类 {cls.__name__} 必须定义静态属性 'name'")
        # 可选：检查 'name' 是否为字符串类型
        if not isinstance(cls.name, str):
            raise TypeError(f"子类 {cls.__name__} 的 'name' 属性必须是字符串类型")
        super().__init_subclass__()

    def __init__(self, properties: Dict[str, Any], config: Dict[str, Any]) -> None:
        self.name = properties.get('name', '')
        self.is_sensor = properties.get('is_sensor', False)
        self.can_write = properties.get('can_write', False)
        self.SensorClass = get_sensor_class_by_name(self.name)

        self.config = config
        self.merged_config = generate_merged_config(self.config)
        self.sensors: Dict[str, Sensor] = {}
        self.computed_sensors: Dict[str, str] = {}
        self.data = []

        self.init_sensors()

    def get_redfish_data(self) -> Dict:
        return [sensor.get_redfish_data() for sensor in self.sensors.values()]

    def get_redfish_data_by_id(self, id: str) -> Dict:
        return self.sensors[id].get_redfish_data()

    def get_cdu_data(self) -> Dict:
        return [sensor.get_cdu_data() for sensor in self.sensors.values()]
    
    def get_cdu_data_by_id(self, id: str) -> Dict:
        return self.sensors[id].get_cdu_data()

    # 获取所有传感器状态
    def get_sensor_state(self) -> Dict:
        sensor_state = {}
        for sensor in self.sensors.values():
            state_value = {}
            state_value['value'] = sensor.data['value']
            state_value['state'] = sensor.state
            sensor_state[sensor.name] = state_value

        return sensor_state

    def init_sensors(self):
        """初始化传感器"""
        default_config = self.config['defaults']
        for id, config in self.config['devices'].items():
            self.sensors[id] = self.SensorClass(id, config, default_config)

    def validate(self, name) -> bool:
        return name in self.config["devices"].keys()

    def update_date_by_result(self, read_result: Dict[int, Any]):
        """根据读取结果更新插件数据"""
        data = []
        devices = self.config["devices"]
        for device_id, device_config in devices.items():
            item = {}
            for key, config in device_config.items():
                item['Id'] = device_id
                item[key] = read_result.get(config['address'], None)
            data.append(item)
        self.update_data(data)

    def update_data(self, data):
        i = 0
        for index,item in enumerate(data):
            sensor = self.sensors[item['Id']]
            for key, value in item.items():
                if key == 'Id':
                    continue
                if len(self.data) == 0 or self.data[index].get(key, None) != value:
                    emiter.emit('mb_server_set_values', 'holding_registers', sensor.index + i, value)
                i += 1
            sensor.update_data(item)
        self.data = data
    
    def get_computed_sensor_value(self) -> List[Dict]:
        """获取计算传感器值"""
        if not self.sensors or not self.computed_sensors :
            return []
        result = []
        ex_pattern = r'[a-zA-Z_][a-zA-Z0-9_.]*' # 匹配变量名 包含下划线和点号
        for id, expression in self.computed_sensors.items():
            _expression = expression
            ex_tokens: List[str] = re.findall(ex_pattern, expression)
            is_valid = True

            sensor_ids_and_keys = [token.split('.') for token in ex_tokens]
            for index,[sensor_id, key] in enumerate(sensor_ids_and_keys):
                sensor = self.sensors.get(sensor_id, None)
                value = sensor.data.get(key, None)
                if sensor == None or value == None:
                    is_valid = False
                    continue
                _expression = _expression.replace(ex_tokens[index], str(value))
            
            if is_valid:
                result.append({
                    'Id': id, 
                    'name': id, 
                    'label': id, 
                    'type': sensor.type, 
                    'unit': sensor.param_defaults.get('value', {}).get('unit', ''), 
                    'value': evaluate_expression(_expression),
                    'is_sensor': 0
                })
        return result

    def read_modbus_by_config(self, config):
        """通过配置读取 Modbus 数据，使用 ModbusClientModel 进行读取

        参数:
            config: 包含 modbus 配置的字典或字典列表

        返回:
            dict: 读取到的值字典，读取失败时抛出异常
        """
        from app import modbus_client_manager
        try:
            result_list = []
            config_list = config if isinstance(config, list) else [config]
            modbus_client = modbus_client_manager.current_client
            if not modbus_client or not modbus_client.connected:
                return result_list
            for cfg in config_list:
                if "address" not in cfg or "slave" not in cfg or "read_method" not in cfg:
                    raise ValueError("Modbus配置缺少必要字段")
                if isinstance(cfg["address"], list):
                    is_consecutive = get_is_consecutive(cfg["address"])  # 检查地址是否连续

                    if is_consecutive:
                        address = cfg["address"][0]
                        count = len(cfg["address"])
                        data = modbus_client.read(cfg['read_method'], address, count, cfg['slave'])
                        # 处理返回None的情况
                        if data is None:
                            data = [None] * count
                        result_list.append(data)
                    else:
                        data = []
                        for addr in cfg["address"]:
                            result = modbus_client.read(cfg['read_method'], addr, 1, cfg['slave'])
                            # 处理返回None的情况
                            if result is None:
                                data.append(None)
                            else:
                                data.extend(result)
                        result_list.append(data)
                else:
                    data = modbus_client.read(cfg['read_method'], cfg['address'], cfg['count'], cfg['slave'])
                    # 处理返回None的情况
                    if data is None:
                        data = [None] * cfg['count']
                    result_list.append(data)
            return merge_modbus_data(config_list, result_list)
        except Exception as e:
            raise ValueError(f"Modbus读取失败: {str(e)}") from e

    def write_modbus(self, body, id=None) -> tuple[bool, str]:
        config = []
        write_values = []
        result_index_list = []

        if id == None:
            result_index_list = []
            for cfg in self.merged_config:
                key = cfg['key']
                write_value = body.get(key, None)
                if write_value != None:
                    config.append(cfg)
                    write_values.append({key: write_value})
        elif self.validate_query(id)[0]:
            result_index_list.append(int(id) - 1)
            device_config = self.config["devices"][id]
            for key, value in device_config.items():
                if key not in body:
                    continue
                cfg = {}
                cfg['key'] = key
                cfg['address'] = value['address']
                cfg['write_method'] = self.config['defaults']['param_defaults'][key].get('write_method', None)
                cfg['count'] = 1
                cfg['slave'] = 1
                config.append(cfg)
                write_values.append({key: body[key]})

        write_success = self.write_modbus_by_config(config, write_values)

        if write_success:
            return True, 'write success'
        return False, "wirte error !"

    def write_modbus_by_config(
        self, config: dict[str, Any] | list[dict[str, Any]], values, verify_write: bool = False
    ) -> list[bool]:
        from app import modbus_client_manager
        try:
            # 确保config是列表格式
            config_list = config if isinstance(config, list) else [config]
            modbus_client = modbus_client_manager.current_client
            if not modbus_client or not modbus_client.connected:
                return []
            for i,cfg in enumerate(config_list):
                value = values[i][cfg["key"]]
                write_method = cfg["write_method"]
                if cfg["count"] > 1:
                    value = [value for i in range(cfg["count"])]
                    if write_method == 'write_coil':
                        write_method = 'write_coils'
                
                result = modbus_client.write(write_method, cfg['address'], values=value, device_id=cfg['slave'], verify_write=verify_write)
                if not result:
                    return False
            return True

        except Exception as e:
            print(f"批量写入Modbus发生错误: {str(e)}")
            return []

    def validate_query(self, name):
        """校验查询参数是否合法"""
        is_valid_pass = self.validate(name)
        if not is_valid_pass:
            return False, "Invalid name",

        return  True, None

    def validate_body(self, values):
        """校验请求体是否合法"""
        if values.get("Power") or values.get("Status"):
            power_value = values.get("Power", values.get("Status"))
            if power_value not in ['On', 'Off']:
                return False, "Invalid Power/Status value"
            values['Status'] = True if power_value == 'On' else False

        if values.get("DutyCycle"):
            duty_cycle = values["DutyCycle"]
            if not isinstance(duty_cycle, int):
                return False,  "DutyCycle must be an integer",
            if duty_cycle < 0 or duty_cycle > 100:
                return False,  "DutyCycle must be between 0 and 100",
        if 'Power' not in values and 'DutyCycle' not in values:
            return False, "Invalid body"

        return True, None

sensor_state = {
    'no_work': 0,
    'work': 1,
    # 'cold_water': 1.
    # 'hot_water': 2,
    'warning': 3,
    'error': 4
}

def get_plugin_class_by_name(name:str) -> Plugin:
    # from . import Fan, Pump, Flow, Pressure, Temperature
    from .Fan import Fan
    from .Pump import Pump
    from .Flow import Flow
    from .Pressure import Pressure
    from .Temperature import Temperature

    plugin_class_dict = {
        'fan': Fan,
        'pump': Pump,
        'flow': Flow,
        'pressure': Pressure,
        'temperature': Temperature,
    }

    plugin_class = plugin_class_dict.get(name, None)
    if plugin_class is None:
        raise ValueError(f"Plugin {name} not found")
    return plugin_class

def get_sensor_class_by_name(name:str) -> Sensor:
    sensor_class_dict = {
        'Pressures': PressureSensor,
        'Temperatures': TemperatureSensor,
        'Flows': FlowSensor,
        'Pumps': PumpSensor,
        'Fans': FanSensor,
    }

    sensor_class = sensor_class_dict.get(name, None)
    if sensor_class is None:
        # raise ValueError(f"Sensor {name} not found")
        return Sensor
    return sensor_class
