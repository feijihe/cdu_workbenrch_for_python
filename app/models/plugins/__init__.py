from typing import Any, Dict, List
from .utils import get_is_consecutive, merge_modbus_data,generate_merged_config, get_sensor_class_by_name
from ..Sensor import Sensor, sensor_state
from app.models.Emiter import emiter
from app.utils import get_next_item_in_list, format_times, set_timeout, calc_times
from app.utils.evaluate_expression import evaluate_expression
from .GroupManager import GroupManager
import re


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


class Plugin():
    config: Dict[str, Any] = {}
    merged_config: Dict[str, Any] = {}
    is_sensor: bool = False
    name: str = ''
    can_write: bool = False
    SensorClass = Sensor
    index: int = 0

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
        self.index = properties.get('index', 0)
        self.SensorClass = get_sensor_class_by_name(self.name)

        self.config = config
        self.merged_config = generate_merged_config(self.config)
        self.sensors: Dict[str, Sensor] = {}
        self.data = []

        self._address_map: Dict = {}
        self.group_manager_list: List[GroupManager] = []
        self.switch_sensor_task = None

        self.init_sensors()
        self.init_config()

    def get_sensor_by_name(self, name):
        for group in self.group_manager_list:
            if group.name == name:
                return group.sensor
        return self.sensors.get(name)

    def get_redfish_data(self) -> Dict:
        return [sensor.get_redfish_data() for sensor in self.sensors.values()]

    def get_redfish_data_by_id(self, id: str) -> Dict:
        return self.sensors[id].get_redfish_data()

    def get_cdu_data(self) -> Dict:
        result = []
        for group in self.group_manager_list:
            result.append(group.sensor.get_cdu_data())
        for sensor in self.sensors.values():
            if any(sensor in group_manager.sensors for group_manager in self.group_manager_list):
                continue
            result.append(sensor.get_cdu_data())
        return result
        # if len(self.group_manager_list) > 0:
        #     return [group.sensor.get_cdu_data() for group in self.group_manager_list]
        # return [sensor.get_cdu_data() for sensor in self.sensors.values()]
    
    def get_cdu_data_by_id(self, id: str) -> Dict:
        if len(self.group_manager_list) > 0:
            for group in self.group_manager_list:
                if id == group.sensor.name:
                    return group.sensor.get_cdu_data()
        sensor = self.get_sensor_by_name(id)
        if sensor:
            return sensor.get_cdu_data()
        return {}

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
            self.sensors[id] = self.SensorClass(id, self.name, config, default_config)

    def validate(self, name) -> bool:
        return name in self.config["devices"].keys()

    def update_date_by_result(self, read_result: Dict[int, Any]):
        """根据读取结果更新插件数据"""
        data = []
        address_map_data = []
        devices = self.config["devices"]
        default_config = self.config['defaults']
        for device_id, device_config in devices.items():
            item = {}
            address_map_data_item = {}
            item['Id'] = device_id
            for key, config in device_config['attrs'].items():
                item[key] = read_result.get(config['address'], None)
                write_data = {}
                write_data['value'] = read_result.get(config['address'], None)
                write_data['address'] = config['address']
                write_data['write_method'] = default_config.get('param_defaults', {}).get(key, {}).get('write_method', None)
                address_map_data_item[key] = write_data
            data.append(item)
            address_map_data.append(address_map_data_item)
        self.update_data(data, address_map_data)

    def update_data(self, data: List[Any], address_map_data):
        i = 0
        def _update_register_address(sensor: Sensor, item, index):
            nonlocal i
            for key in sensor.keys:
                value = item.get(key)
                map_address = self.index + i
                if len(self.data) == 0:
                    write_value = sensor._formate_hmi_data(key, item)
                    emiter.emit('mb_server_set_values', 'holding_registers', map_address, write_value)
                    config = address_map_data[index].get(key)
                    self._address_map[map_address] = config and (config['address'], config['write_method'], sensor)
                else:
                    if value is not None and value != self.data[index].get(key):
                        write_value = sensor._formate_hmi_data(key, item)
                        emiter.emit('mb_server_set_values', 'holding_registers', map_address, write_value)
                    elif value is None:
                        write_value = sensor._formate_hmi_data(key, item)
                        if write_value is not None:
                            emiter.emit('mb_server_set_values', 'holding_registers', map_address, write_value)
                i += 1
            state_address = self.index + i
            state = sensor.state
            emiter.emit('mb_server_set_values', 'holding_registers', state_address, state)
            i += 1
        
        if len(self.group_manager_list) > 0:
            for group_manager in self.group_manager_list:
                sensor = group_manager.sensor
                index = next((i for i, item in enumerate(data) if item['Id'] == sensor.name), None)
                item = data[index]
                _update_register_address(sensor, item, index)
        
        for index,item in enumerate(data):
            sensor = self.sensors[item['Id']]
            if any(sensor in group_manager.sensors for group_manager in self.group_manager_list):
                continue
            _update_register_address(sensor, item, index)
        for index,item in enumerate(data):
            sensor = self.sensors[item['Id']]
            sensor.update_data(item)
        self.data = data
    
    def read_modbus_by_config(self, config):
        """通过配置读取 Modbus 数据，使用 ModbusClientModel 进行读取

        参数:
            config: 包含 modbus 配置的字典或字典列表

        返回:
            dict: 读取到的值字典，读取失败时抛出异常
        """
        try:
            result_list = []
            config_list = config if isinstance(config, list) else [config]
            for cfg in config_list:
                if "address" not in cfg or "slave" not in cfg or "read_method" not in cfg:
                    raise ValueError("Modbus配置缺少必要字段")
                if isinstance(cfg["address"], list):
                    is_consecutive = get_is_consecutive(cfg["address"])  # 检查地址是否连续

                    if is_consecutive:
                        address = cfg["address"][0]
                        count = len(cfg["address"])
                        data = emiter.emit('modbus_client_read', cfg['read_method'], address, count, cfg['slave'])

                        # 处理返回None的情况
                        if data is None:
                            data = [None] * count
                        result_list.append(data)
                    else:
                        data = []
                        for addr in cfg["address"]:
                            result = emiter.emit('modbus_client_read', cfg['read_method'], addr, 1, cfg['slave']) 
                            # 处理返回None的情况
                            if result is None:
                                data.append(None)
                            else:
                                data.extend(result)
                        result_list.append(data)
                else:
                    data = emiter.emit('modbus_client_read', cfg['read_method'], cfg['address'], cfg['count'], cfg['slave'])
                    # 处理返回None的情况
                    if data is None:
                        data = [None] * cfg['count']
                    result_list.append(data)
            return merge_modbus_data(config_list, result_list)
        except Exception as e:
            raise ValueError(f"Modbus读取失败: {str(e)}") from e

    def write_modbus(self, body: Dict, id=None) -> tuple[bool, str]:
        config = []
        write_values = []

        if id == None:
            for cfg in self.merged_config:
                key = cfg['key']
                write_value = body.get(key, None)
                default_params = self.config['defaults']['param_defaults']
                # decimal_places = default_params[key].get('decimal_places', 0)
                write_formula = default_params[key].get('write_formula', None)

                if write_value != None:
                    config.append(cfg)
                    if write_formula != None:
                        try:
                            expression = re.sub(r'\$([A-Za-z0-9_]+)', str(write_value), write_formula)
                            write_value = int(evaluate_expression(expression))
                        except Exception as e:
                            raise ValueError(f"写入公式计算失败: {str(e)}") from e
                    write_values.append({key: write_value})
        elif self.validate_query(id)[0]:
            device_config = self.config["devices"][id]['attrs']
            for key, value in device_config.items():
                if key not in body:
                    continue
                default_params = self.config['defaults']['param_defaults']
                # decimal_places = default_params[key].get('decimal_places', 0)
                write_formula = default_params[key].get('write_formula', None)
                cfg = {}
                cfg['key'] = key
                cfg['address'] = value['address']
                cfg['write_method'] = default_params[key].get('write_method', None)
                cfg['count'] = 1
                cfg['slave'] = 1
                config.append(cfg)
                write_value = body[key]
                if write_formula != None:
                    try:
                        expression = re.sub(r'\$([A-Za-z0-9_]+)', str(write_value), write_formula)
                        write_value = int(evaluate_expression(expression))
                    except Exception as e:
                        raise ValueError(f"写入公式计算失败: {str(e)}") from e
                write_values.append({key: write_value})
        
        write_config = {}
        if id == None:
            for sensor in self.sensors.values():
                for key, value in body.items():
                    if self.name == 'Valves':
                        continue
                    write_config[f'{self.name}.{sensor.name}.{key}'] = value
        else:
            for key, value in body.items():
                if self.name == 'Valves':
                    continue
                write_config[f'{self.name}.{id}.{key}'] = value
        emiter.emit('change_run_config_mbc', write_config)
        return self.write_modbus_by_config(config, write_values)

    def write_modbus_by_config(
        self, config: dict[str, Any] | list[dict[str, Any]], values, verify_write: bool = False
    ) -> list[bool]:
        try:
            # 确保config是列表格式
            config_list = config if isinstance(config, list) else [config]
            for i,cfg in enumerate(config_list):
                value = values[i][cfg["key"]]
                write_method = cfg["write_method"]
                if cfg["count"] > 1:
                    value = [value for i in range(cfg["count"])]
                    if write_method == 'write_coil':
                        write_method = 'write_coils'
                
                result = emiter.emit('modbus_client_write', write_method, cfg['address'], value, cfg['slave'] )
                if not result:
                    return False, "wirte error !"
            return True, 'write success'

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
            # if not isinstance(duty_cycle, int):
            #     return False, "DutyCycle must be an integer",
            if duty_cycle < 0 or duty_cycle > 100:
                return False, "DutyCycle must be between 0 and 100",
        if 'Power' not in values and 'DutyCycle' not in values:
            return False, "Invalid body"

        return True, None

    def init_config(self):
        switch_list = self.config.get('switch_list', [])

        for group in switch_list:
            devices = group.get('devices', [])
            auto_switch = group.get('auto_switch', False)
            if auto_switch:
                self.auto_switch(devices, group.get('operating_cycle', 0))
        
        group_list = self.config.get('group_list', [])
        if len(group_list) > 0:
            for group in group_list:
                devices = group.get('devices', [])
                name = group.get('name', '')
                sensors = [self.sensors[device_id] for device_id in devices]
                self.group_manager_list.append(GroupManager(sensors, name))

    def _switch_run(self, stop_sensor: Sensor, start_sensor: Sensor=None, delay_time: int=2):
        """
        切换传感器的状态，先把占空比调小，再用低占空比开启新水泵，
        等新水泵运行到指定时间，再关闭旧水泵，
        最后把占空比调回原来的比例。
        """
        # start_sensor.open()
        # set_timeout(stop_sensor.close, delay_time)
        emiter.emit('switch_run_sensor', self.name, start_sensor.name)
    
    def _get_next_valid_sensor_name(self, current_sensor_name: str, sensor_name_list: list=None):
        """获取下一个可用的传感器ID"""
        if sensor_name_list is None:
            sensor_name_list = list(self.sensors.keys())
        next_sensor_name = get_next_item_in_list(sensor_name_list, current_sensor_name)
        next_sensor = self.sensors[next_sensor_name]
        while next_sensor.state == sensor_state['error']:
            next_sensor_name = get_next_item_in_list(sensor_name_list, next_sensor_name)
            next_sensor = self.sensors[next_sensor_name]
            if next_sensor_name == current_sensor_name:
                # 所有传感器都错误，无法切换
                print(f'所有传感器 {self.name} 状态错误，无法切换')
                return None
        return next_sensor_name
    
    def cancel_auto_switch(self):
        """取消自动切换传感器状态"""
        if self.switch_sensor_task is not None:
            self.switch_sensor_task.cancel()
            self.switch_sensor_task = None

    def auto_switch(self, current_sensor_name: str=None, sensor_name_list: list=None, time_interval: int=60):
        """切换传感器的状态"""
        self.cancel_auto_switch()
        if sensor_name_list is None:
            sensor_name_list = list(self.sensors.keys())
        if current_sensor_name is None:
            current_sensor_name = sensor_name_list[0]
        cur_run_sensor = self.sensors[current_sensor_name]

        def switch_sensor_run():
            nonlocal cur_run_sensor
            next_sensor_name = self._get_next_valid_sensor_name(cur_run_sensor.name, sensor_name_list)
            next_sensor = self.sensors[next_sensor_name]
            if next_sensor_name is None:
                return
            self._switch_run(cur_run_sensor, next_sensor)
            cur_run_sensor = next_sensor
            emiter.emit('sensor_state_change', cur_run_sensor.name, cur_run_sensor.state)
            self.switch_sensor_task = set_timeout(switch_sensor_run, time_interval)
        
        self.switch_sensor_task = set_timeout(switch_sensor_run, time_interval)
        return self.switch_sensor_task
