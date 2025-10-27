from abc import ABC, abstractmethod
from pymodbus.client import ModbusTcpClient
from typing import Any, Dict, Optional, Type, List
from .utils import get_is_consecutive, merge_modbus_data
from ..Sensor import Sensor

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
    redfish_version: str = 'v1.7.0'
    name: str = ''
    sensors: Dict[str, Sensor] = {}

    def __init_subclass__(cls):
        # 检查子类是否定义了 'name' 静态属性
        if not hasattr(cls, "name"):
            raise TypeError(f"子类 {cls.__name__} 必须定义静态属性 'name'")
        # 可选：检查 'name' 是否为字符串类型
        if not isinstance(cls.name, str):
            raise TypeError(f"子类 {cls.__name__} 的 'name' 属性必须是字符串类型")
        super().__init_subclass__()

    def __init__(self) -> None:
        # from app.controllers.thermal import redfish_version
        # 初始化时不直接导入，避免循环依赖
        self.modbus_client = None
        self._get_client()

    def get_data(self) -> Dict:
        return [sensor.get_formatted_data() for sensor in self.sensors.values()]

    def get_data_by_id(self, id: str) -> Dict:
        return self.sensors[id].get_formatted_data()

    @abstractmethod
    def validate_query(self, name) -> (bool, dict):
        """校验查询参数是否合法"""
        pass

    # 获取所有传感器状态
    @abstractmethod
    def get_sensor_state(self) -> Dict:
        pass

    # # 计算传感器状态
    # @abstractmethod
    # def calculate_state(self, data: Dict) -> int:
    #     pass

    # @abstractmethod
    # def update_data(self, data):
    #     pass

    @abstractmethod
    def init_sensors(self):
        """初始化传感器"""
        pass
        # for id, config in self.config['devices'].items():
        #     self.sensors[id] = Sensor(id, config)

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
        # self.data = data

    def update_data(self, data):
        for item in data:
            sensor = self.sensors[item['Id']]
            sensor.update_data(item)
        # self.data = self.read_modbus_by_config(self.merged_config)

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
                        print(f'Update plugin {self.name} address {address} count {count}')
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

    def write_modbus(self, body) -> (bool, Dict):
        config = []
        write_values = []
        result_index_list = []
        print(body)
        if isinstance(body, dict):
            body = [body]
        
        for item in body:
            id = item.get("@odata.id", "").split("/")[-1]
            oem = item.get("Oem", {})
            if id == self.name:
                result_index_list = []
                for cfg in self.merged_config:
                    key = cfg['key']
                    write_value = oem.get(key, None)
                    if write_value != None:
                        config.append(cfg)
                        write_values.append({key: write_value})
                break
            elif self.validate_query(id)[0]:
                result_index_list.append(int(id) - 1)
                device_config = self.config["devices"][id]
                for key, value in device_config.items():
                    if key not in oem:
                        continue
                    cfg = {}
                    cfg['key'] = key
                    cfg['address'] = value['address']
                    cfg['write_method'] = self.config['defaults']['param_defaults'][key].get('write_method', None)
                    cfg['count'] = 1
                    cfg['slave'] = 1
                    config.append(cfg)
                    write_values.append({key: oem[key]})

        if len(config) == 0:
            # return False, get_redfish_error_result("Invalid body", 1)
            return False, "Invalid body"
        
        write_success = self.write_modbus_by_config(config, write_values)

        if write_success:
            self.update_data()
            new_data = self.get_data()
            result = new_data if len(result_index_list) == 0 else [new_data[index] for index in result_index_list]

            # return True, get_redfish_result({self.name: result}, self.name, self.name)
            return True, result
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
                print('value', value)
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

    def _get_client(self):
        """获取modbus客户端"""
        if self.modbus_client is None or not self.modbus_client.connected:
            # 运行时动态导入，避免循环依赖
            from app import modbus_client_manager

            self.modbus_client = modbus_client_manager.current_client
        return self.modbus_client

sensor_state = {
    'no_work': 0,
    'work': 1,
    # 'cold_water': 1.
    # 'hot_water': 2,
    'warning': 3,
    'error': 4
}
