from asyncio import Task
from typing import Any, TypedDict
from .utils import get_is_consecutive, merge_modbus_data,generate_merged_config, get_sensor_class_by_name, get_write_value
from ..Sensor import Sensor, sensor_state
from app.models.Emiter import emiter
from app.models.utils import get_write_method_by_type
from app.utils import get_next_item_in_list, set_timeout
from .GroupManager import GroupManager

class AddressConfigItem(TypedDict):
    address: int
    type: str
    description: str

class Plugin():
    config: dict[str, Any] = {}
    merged_config: list[dict[str, Any]] = []
    is_sensor: bool = False
    name: str = ''
    can_write: bool = False
    SensorClass: type[Sensor] = Sensor
    index: int = 0

    def __init_subclass__(cls):
        # 检查子类是否定义了 'name' 静态属性
        if not hasattr(cls, "name"):
            raise TypeError(f"子类 {cls.__name__} 必须定义静态属性 'name'")
        # 可选：检查 'name' 是否为字符串类型
        # if not isinstance(cls.name, str):
        #     raise TypeError(f"子类 {cls.__name__} 的 'name' 属性必须是字符串类型")
        super().__init_subclass__()

    def __init__(self, properties: dict[str, Any], config: dict[str, Any]) -> None:
        self.name = properties.get('name', '')
        self.is_sensor = properties.get('is_sensor', False)
        self.can_write = properties.get('can_write', False)
        self.index = properties.get('index', 0)
        self.SensorClass = get_sensor_class_by_name(self.name)

        self.config = config
        self.merged_config = generate_merged_config(self.config)
        self.sensors: dict[str, Sensor] = {}
        self.data = []

        self._address_config_list: list[AddressConfigItem] = []
        self.group_manager_list: list[GroupManager] = []
        self.switch_sensor_task: Task[None] | None = None

        self.init_sensors()
        self.init_config()

    def get_sensor_by_name(self, name: str) -> Sensor | None:
        for group in self.group_manager_list:
            if group.name == name:
                return group.sensor
        return self.sensors.get(name)

    def get_redfish_data(self) -> list[Any]:
        return [sensor.get_redfish_data() for sensor in self.sensors.values()]

    def get_redfish_data_by_id(self, id: str) -> Any:
        return self.sensors[id].get_redfish_data()

    def get_cdu_data(self) -> list[Any]:
        result = []
        for sensor in self.get_sensors:
            result.append(sensor.get_cdu_data())
        return result
        # if len(self.group_manager_list) > 0:
        #     return [group.sensor.get_cdu_data() for group in self.group_manager_list]
        # return [sensor.get_cdu_data() for sensor in self.sensors.values()]
    
    def get_cdu_data_by_id(self, id: str) -> dict:
        if len(self.group_manager_list) > 0:
            for group in self.group_manager_list:
                if id == group.sensor.name:
                    return group.sensor.get_cdu_data()
        sensor = self.get_sensor_by_name(id)
        if sensor:
            return sensor.get_cdu_data()
        return {}
    
    @property
    def get_sensors(self) -> list[Sensor]:
        """获取所有传感器"""
        sensors = []
        for group in self.group_manager_list:
            sensors.append(group.sensor)
        for sensor in self.sensors.values():
            if any(sensor in group_manager.sensors for group_manager in self.group_manager_list):
                continue
            sensors.append(sensor)
        return sensors

    # 获取所有传感器状态
    def get_sensor_state(self) -> dict:
        sensor_state = {}
        sensors = self.get_sensors
        for sensor in sensors:
            if not self.can_write:
                state_value = {}
                if 'value' not in sensor.data:
                    continue
                state_value['value'] = sensor.data['value']
                state_value['State'] = sensor.state
                sensor_state[sensor.name] = state_value
            else:
                sensor_state[sensor.name] = sensor.state

        return sensor_state

    def init_sensors(self):
        """初始化传感器"""
        default_config = self.config['defaults']
        for id, config in self.config['devices'].items():
            self.sensors[id] = self.SensorClass(id, self.name, config, default_config)

    def validate(self, name) -> bool:
        return name in self.config["devices"].keys()

    def update_date_by_result(self, read_result: dict[int, Any]):
        """根据读取结果更新插件数据"""
        data = []
        devices = self.config["devices"]
        default_config = self.config['defaults']
        for device_id, device_config in devices.items():
            item = {}
            item['Id'] = device_id
            for key, config in device_config['attrs'].items():
                item[key] = read_result.get(config['address'], None)
                write_data = {}
                write_data['value'] = read_result.get(config['address'], None)
                write_data['address'] = config['address']
                write_data['write_method'] = default_config.get('param_defaults', {}).get(key, {}).get('write_method', None)
            data.append(item)
        self.update_data(data)

    def update_data(self, data: list[Any]):
        i = 0
        def _update_register_address(sensor: Sensor, item, index):
            nonlocal i
            is_init = len(self.data) == 0
            for key in sensor.keys:
                value = item.get(key)
                write_value = sensor._formate_hmi_data(key, item)
                map_address = self.index + i
                if is_init:
                    # emiter.emit('mb_server_set_values', 'holding_registers', map_address, write_value)
                    emiter.emit('modbus_client_write', get_write_method_by_type('holding_registers'), map_address, write_value, 1)
                    self._address_config_list.append({
                        "address": map_address,
                        "type": "holding_registers",
                        "description": f"{sensor.name} {key}"
                    })
                else:
                    if value is not None and value != self.data[index].get(key):
                        emiter.emit('modbus_client_write', get_write_method_by_type('holding_registers'), map_address, write_value, 1)
                        # emiter.emit('mb_server_set_values', 'holding_registers', map_address, write_value)
                    elif value is None:
                        if write_value is not None:
                            emiter.emit('modbus_client_write', get_write_method_by_type('holding_registers'), map_address, write_value, 1)
                            # emiter.emit('mb_server_set_values', 'holding_registers', map_address, write_value)
                i += 1
            state_address = self.index + i
            if is_init:
                self._address_config_list.append({
                    "address": state_address,
                    "type": "holding_registers",
                    "description": f"{sensor.name} State"
                })
            state = sensor.state
            emiter.emit('modbus_client_write', get_write_method_by_type('holding_registers'), state_address, state, 1)
            # emiter.emit('mb_server_set_values', 'holding_registers', state_address, state)
            i += 1
        
        for sensor in self.get_sensors:
            index = next((i for i, item in enumerate(data) if item['Id'] == sensor.name), None)
            if index is None:
                continue
            item = data[index]
            _update_register_address(sensor, item, index)
        for item in data:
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
                            elif isinstance(result, list):
                                data.extend(result)
                            else:
                                # 异步结果或其他类型，暂时跳过
                                data.append(None)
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

    def write_modbus(self, body: dict, id=None, is_save=True) -> tuple[bool, str]:
        config = []
        write_values = []

        if id == None:
            for cfg in self.merged_config:
                key = cfg['key']
                write_value = body.get(key, None)
                default_params = self.config['defaults']['param_defaults']
                address_config = default_params[key]
                # decimal_places = default_params[key].get('decimal_places', 0)
                if write_value != None:
                    config.append(cfg)
                    write_value = get_write_value(write_value, address_config)
                    write_values.append({key: write_value})
        elif self.validate_query(id)[0]:
            device_config = self.config["devices"][id]['attrs']
            for key, value in device_config.items():
                if key not in body:
                    continue
                default_params = self.config['defaults']['param_defaults']
                address_config = default_params[key]
                # decimal_places = default_params[key].get('decimal_places', 0)
                cfg = {}
                cfg['key'] = key
                cfg['address'] = value['address']
                cfg['write_method'] = default_params[key].get('write_method', None)
                cfg['count'] = 1
                cfg['slave'] = 1
                config.append(cfg)
                write_value = body[key]
                write_value = get_write_value(write_value, address_config)
                write_values.append({key: write_value})
        
        if is_save:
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
    ) -> tuple[bool, str]:
        try:
            # 确保config是列表格式
            config_list = config if isinstance(config, list) else [config]
            for i,cfg in enumerate(config_list):
                value = values[i][cfg["key"]]
                write_method = cfg["write_method"]
                if cfg["count"] > 1:
                    value = [value for _ in range(cfg["count"])]
                result = emiter.emit('modbus_client_write', write_method, cfg['address'], value, cfg['slave'] )
                if not result:
                    return False, "wirte error !"
            return True, 'write success'

        except Exception as e:
            print(f"批量写入Modbus发生错误: {str(e)}")
            return False, f"wirte error !"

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
                return False, f"DutyCycle must be between 0 and 100, DutyCycle is {duty_cycle}",
        if 'Power' not in values and 'DutyCycle' not in values:
            return False, "Invalid body"

        return True, None

    def init_config(self):
        group_list = self.config.get('group_list', [])
        if len(group_list) > 0:
            for group in group_list:
                devices = group.get('devices', [])
                name = group.get('name', '')
                sensors = [self.sensors[device_id] for device_id in devices]
                self.group_manager_list.append(GroupManager(sensors, name))

    def _switch_run(self, stop_sensor: Sensor, start_sensor: Sensor, delay_time: int=2):
        # start_sensor.open()
        # set_timeout(stop_sensor.close, delay_time)
        async def fn():
            result = emiter.emit('switch_run_sensor', self.name, stop_sensor, start_sensor)
            if not isinstance(result, list):
                await result
        set_timeout(fn, 0)
        # emiter.emit('switch_run_sensor', self.name, stop_sensor, start_sensor)
    
    def _get_next_valid_sensor_name(self, current_sensor_name: str, sensor_name_list: list[str] | None=None):
        """获取下一个可用的传感器ID"""
        if sensor_name_list is None:
            sensor_name_list = list(self.sensors.keys())
        next_sensor_name = get_next_item_in_list(sensor_name_list, current_sensor_name)
        if next_sensor_name is None:
            return None
        next_sensor = self.sensors[next_sensor_name]
        while next_sensor.state == sensor_state['error']:
            next_sensor_name = get_next_item_in_list(sensor_name_list, next_sensor_name)
            if next_sensor_name is None:
                return None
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

    def auto_switch(self, current_sensor_name: str | None=None, sensor_name_list: list[str] | None=None, time_interval: int=60):
        """切换传感器的状态"""
        self.cancel_auto_switch()
        if sensor_name_list is None:
            sensor_name_list = list(self.sensors.keys())
        if current_sensor_name is None:
            current_sensor_name = sensor_name_list[0]
        cur_run_sensor = self.sensors[current_sensor_name]

        def switch_sensor_run():
            from app import system_state, run_config
            
            if not system_state.state or run_config.config['MB_server_config']['HotBackupMode']['value']:
                return
             # 时间为0时不切换
            if time_interval == 0:
                return
            nonlocal cur_run_sensor
            next_sensor_name = self._get_next_valid_sensor_name(cur_run_sensor.name, sensor_name_list)
            if next_sensor_name is None:
                return
            next_sensor = self.sensors.get(next_sensor_name)
            if next_sensor is None:
                return
            # 手动模式不切换
            if run_config.config['MB_server_config']['control_mode']['value'] == 0:
                self._switch_run(cur_run_sensor, next_sensor)
            cur_run_sensor = next_sensor
            self.switch_sensor_task = set_timeout(switch_sensor_run, time_interval)
        
        self.switch_sensor_task = set_timeout(switch_sensor_run, time_interval)
        return self.switch_sensor_task
