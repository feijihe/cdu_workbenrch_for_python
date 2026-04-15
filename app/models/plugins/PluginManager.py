from app.models.plugins import Plugin
from app.models.Emiter import emiter
from typing import Any
from app.models.utils import merge_contiguous_addresses, get_write_method_by_type
from app.utils import to_u16, schedule_cron_job
from app.utils.evaluate_expression import evaluate_expression
from app.utils.save_data_2_csv import save_data_2_csv, cleanup_old_files
from app.models.plugins.utils import get_variable_value
import yaml
import re


class PluginManager:
    computed_sensors: list[dict[str, Any]] = []
    sensors_config: dict[str, Any] = {}
    def __init__(self):
        self.plugin_dict: dict[str, Plugin] = {}
        self._config = {
            "read": {
                "read_holding_registers": [],
                "read_coils": [],
            },
            "write": {
                "write_registers": [],
                "write_coil": [],
            }
        }
        self._merge_config = {
            'read': [],
            'write': []
        }
        self._computed_address_config_list = []
        self._address_config = {}
        self._has_error = False
        self._has_warning = False

    def init_plugins(self):
        with open('configuration/sensors.yaml', 'r', encoding='utf-8') as file:
            self.sensors_config = yaml.safe_load(file)

        for plugin_config in self.sensors_config.get('plugins', []):
            plugin_name = list(plugin_config.keys())[0]
            try:
                options = plugin_config[plugin_name]
                properties = options['properties']
                config = options['config']
                plugin = Plugin(properties, config)
                self.register_plugin(plugin)
            except ValueError as e:
                print(f'Plugin {plugin_name} register failed: ', e)
                continue
        self._update_merge_config()
        self.init_sensor_state()
        self.register_finish()
        self.init_computed_sensors()

    def init_sensor_state(self):
        from app import run_config

        mode = run_config.config['MB_server_config']['control_mode']['value']
        if mode == 0: # 手动模式不需要初始化传感器状态
            return
        for key, value in run_config.config['MB_client_config'].items():
            plugin_name, sensor_name, _ = key.split('.')
            plugin = self.get_plugin_by_name(plugin_name)
            if plugin == None:
                print(f"警告: 插件 {plugin_name} 不存在")
                continue
            sensor = plugin.sensors[sensor_name]
            if sensor == None:
                print(f"警告: 传感器 {sensor_name} 不存在")
                continue
            # body = {sensor_attr: value}
            # if plugin.validate_body(body):
            #     plugin.write_modbus({sensor_attr: value}, sensor.name)
            sensor.open(float(value))

    # 注册插件
    def register_plugin(self, plugin: Plugin):
        self.plugin_dict[plugin.name.lower()] = plugin
        config = plugin.config
        self._update_config(config, plugin.index)

    # 获取插件
    def get_plugin_by_name(self, name: str) -> Plugin | None:
        name = name.lower()
        return self.plugin_dict.get(name, None)
    
    def get_plugin_by_index(self, index: int) -> Plugin | None:
        for plugin in self.plugin_dict.values():
            if plugin.index == index:
                return plugin
        return None

    # 更新插件数据
    def update_plugin_data(self):
        read_result, write_result = self._get_read_result()
        if read_result is None:
            print('Modbus client not connected, update data failed')
            return
        for plugin in self.plugin_dict.values():
            plugin.update_date_by_result(read_result)
        self.computed_sensors = self.get_computed_sensors(True)

        for computed_sensor in self.computed_sensors:
            if computed_sensor is None:
                continue
            address = computed_sensor['address']
            value = computed_sensor['value']
            value = to_u16(int(value))
            emiter.emit('modbus_client_write', get_write_method_by_type('holding_registers'), address, value, 1)
            # emiter.emit('mb_server_set_values', 'holding_registers', address, value)
        if not write_result is None:
            for address, res in write_result.items():
                config = self._address_config[address]
                plugin_index = config.get('index')
                plugin = self.get_plugin_by_index(plugin_index)
                if plugin is None:
                    print(f"警告: 插件index {plugin_index} 不存在")
                    continue
                key = config.get('key', 'value')
                sensor_name = config.get('name')
                current_value = 0
                is_write = False
                if res == config.get('last_value'):
                    continue
                config['last_value'] = res
                if sensor_name is not None:
                    sensor = plugin.get_sensor_by_name(sensor_name)
                    if sensor is not None:
                        current_value = sensor.formula_value[key]
                        is_write = current_value != res
                else:
                    for sensor in plugin.get_sensors:
                        current_value = sensor.formula_value[key]
                        if current_value != res:
                            is_write = True
                            break
                if is_write :
                    is_success, msg = plugin.write_modbus({key: res}, sensor_name)
                    if not is_success:
                        print(f"警告: 传感器 {sensor_name} 写入失败, 错误信息: {msg}")
                        continue
                # plugin.update_date_by_result({address: res[key]})

        self.check_sensor_state()

    def check_sensor_state(self):
        validate_results = [
            self._single_validate(),
            self._computed_sensors_validate(),
            self._linkages_validate()
        ]
        has_error = any(r[0] for r in validate_results)
        has_warning = any(r[1] for r in validate_results)
        
        if has_error != self._has_error:
            self._has_error = has_error
            emiter.emit('on_plugin_error_change', has_error)
        if has_warning != self._has_warning:
            self._has_warning = has_warning
            emiter.emit('on_plugin_warning_change', has_warning)
        self._group_sensors_validate()

    def _single_validate(self):
        from app.models.Sensor import sensor_state

        has_error = False
        has_warning = False
        flag =  False
        for plugin in self.plugin_dict.values():
            for sensor in plugin.sensors.values():
                if sensor.is_error:
                    has_error = True
                if sensor.state == sensor_state['warning']:
                    has_warning = True
                if has_error and has_warning:
                    flag = True
                    break
            if flag:
                break
        return has_error, has_warning

    def _linkages_validate(self):
        from app import alarm_config
        from app.models.utils import compare
        from .utils import is_continuous_comparison, handle_trigger

        has_error = False
        has_warning = False
        linkages = alarm_config.config.get('linkages')
        if linkages is not None:
            def _check_warn(plugin: Plugin, sensor_cfg):
                def _fn(sensor):
                    key = sensor_cfg.get('key', 'value')
                    value = sensor.get_value(key)
                    return compare(value, sensor_cfg.get(key), sensor_cfg['comparator'])
                
                if sensor_cfg.get('sensor') is None:
                    for sensor in plugin.sensors.values():
                        if _fn(sensor):
                            return True
                    return False
                sensor = plugin.sensors[sensor_cfg['sensor']]
                if sensor is None:
                    return False

                return _fn(sensor)

            for config in linkages:
                sensors = config.get('sensors', [])
                alarm_address = config.get('alarm_address', config.get('address'))
                flag = False
                if not is_continuous_comparison(config):
                    for sensor_cfg in sensors:
                        plugin = self.get_plugin_by_name(sensor_cfg['plugin'])
                        if plugin is None:
                            continue
                        result = _check_warn(plugin, sensor_cfg)
                        if not result:
                            flag = False
                            break
                        else:
                            flag = True
                if flag:
                    # emiter.emit('mb_server_set_values', 'coils', addralarm_addressess, [1])
                    emiter.emit('modbus_client_write', get_write_method_by_type('coils'), alarm_address, [1], 1)
                    if config.get('level', 'warning') == 'error':
                        has_error = True
                    else:
                        has_warning = True
                else:
                    emiter.emit('mb_server_set_values', 'coils', alarm_address, [0])
        return has_error, has_warning

    def _computed_sensors_validate(self):
        from app import alarm_config
        from .utils import check_sensor_alarm

        has_error = False
        has_warning = False
        for computed_sensor in self.computed_sensors:
            if computed_sensor is None:
                continue
            configs = alarm_config.config['single'].get(computed_sensor['name'])
            if configs is None or not isinstance(configs, dict):
                continue
            for _, items in configs.items():
                if isinstance(items, dict):
                    items = list(items.values())
                for item in items:
                    value = computed_sensor['original_value']
                    if check_sensor_alarm(item, value):
                        if item.get('level', 'warning') == 'error':
                            has_error = True
                        else:
                            has_warning = True
                        if has_error and has_warning:
                            return has_error, has_warning
        return has_error, has_warning

    def _group_sensors_validate(self):
        for plugin in self.plugin_dict.values():
            for group_manager in plugin.group_manager_list:
                for sensor in group_manager.sensors:
                    address = self.error_backup_sensor_config.get(sensor.name, {}).get('address')
                    if address is None:
                        continue
                    if sensor.is_error:
                        emiter.emit('modbus_client_write', 'write_coils', address, [1], 1)
                        # emiter.emit('mb_server_set_values', 'coils', address, [1])
                    else:
                        emiter.emit('modbus_client_write', 'write_coils', address, [0], 1)
                        # emiter.emit('mb_server_set_values', 'coils', address, [0])

    def get_computed_sensor_by_name(self, name):
        for computed_sensor in self.computed_sensors:
            if computed_sensor['name'] == name:
                return computed_sensor
        return None

    # 获取所有插件数据
    def get_all_plugin_data(self) -> dict[str, dict]:
        data = {}
        for name, plugin in self.plugin_dict.items():
            data[name] = plugin.get_cdu_data()
        return data
    
    # 获取所有传感器数据
    def get_all_sensor_data(self) -> list[dict]:
        data = []
        for plugin in self.plugin_dict.values():
            if plugin.is_sensor:
                _data = plugin.get_cdu_data()
                data.extend(_data)

        computed_data = self.get_computed_sensors()
        data.extend(computed_data[:4])

        return data

    def get_sensor(self, plugin_name: str, sensor_name: str):
        plugin = self.get_plugin_by_name(plugin_name)
        if plugin is None:
            return None
        sensor = plugin.sensors.get(sensor_name)
        return sensor
    
    def get_sensor_by_name(self, name: str):
        for plugin in self.plugin_dict.values():
            for sensor in plugin.sensors.values():
                if sensor.name == name:
                    return sensor
        return None

    def get_sensor_value(self, plugin_name: str, sensor_name: str, key: str = 'value'):
        sensor = self.get_sensor(plugin_name, sensor_name)
        if sensor is None:
            return None
        if key == 'state':
            return sensor.state
        return sensor.get_value(key)

    # 检查插件是否支持写入
    def check_plugin_can_write(self, plugin_name: str) -> bool:
        plugin = self.get_plugin_by_name(plugin_name)
        if plugin is None:
            return False
        return plugin.can_write

    # 获取所有组件数据
    def get_all_component_state(self):
        data = {}
        for plugin in self.plugin_dict.values():
            sensor_state = plugin.get_sensor_state()
            data.update(sensor_state)
        return data

    # 插件注册完成后调用
    def register_finish(self):
        from app import global_config

        with open('configuration/error_backup_sensor.yaml', 'r', encoding='utf-8') as file:
            self.error_backup_sensor_config = yaml.safe_load(file)
        
        data_storage = global_config['data_storage']
        if data_storage['enable']:
            schedule_cron_job(self._save_data_2_file, data_storage['cron'], path=data_storage['path'])
            # 每天凌晨1点清理旧文件
            schedule_cron_job(cleanup_old_files, '0 0 1 * * *', path=data_storage['path'], n=data_storage['save_days'])

    @property
    def data(self):
        data = {}
        has_data = False
        for plugin in self.plugin_dict.values():
            for sensor in plugin.sensors.values():
                _data = sensor.data
                for key in sensor.keys:
                    if key in _data:
                        has_data = True
                        data[f'{sensor.name}_{key}'] = sensor.get_value(key)
        return data if has_data else None

    def _update_config(self, config, index):
        from .utils import is_disable_sensor

        defaults = config.get('defaults')
        devices = config.get('devices')
        i = 0
        for sensor_name, device_config in devices.items():
            if is_disable_sensor(sensor_name):
                continue
            for key, cfg in device_config.items():
                address = cfg.get('address')
                params_config = defaults["param_defaults"].get(key)
                read_method = params_config.get('read_method')
                write_method = params_config.get('write_method', None)
                if read_method:
                    self._config['read'].setdefault(read_method, []).append(address)
                if write_method:
                    write_address = cfg.get('write_address') or address
                    self._config['write'].setdefault(write_method, []).append(write_address)
                    write_config = {
                        "key": key,
                        "index": index,
                        "name": sensor_name,
                        "last_value": 0
                    }
                    batch_address = params_config.get('batch_address')
                    if batch_address is not None:
                        if batch_address not in self._address_config:
                            _config = {}
                            _config.update(write_config)
                            _config['name'] = None
                            self._address_config[batch_address] = _config
                    modbus_server_address = cfg.get('write_address') or index + i
                    self._address_config[modbus_server_address] = write_config
                i += 1
            i += 1

    def _update_merge_config(self):
        for operation, cfg in self._config.items():
            for method, addresses in cfg.items():
                self._merge_config[operation].extend(merge_contiguous_addresses(addresses, method))

    def _get_read_result(self):
        from app import modbus_client_manager

        read_result = {} 
        write_result = {}
        if not modbus_client_manager.connected:
            is_connected_success = modbus_client_manager.connect()
            print('Modbus client not connected, try to connect')
            if not is_connected_success:
                print('Modbus client not connected, update data failed')
                return None, None
        
        modbus_client = modbus_client_manager.current_client
        if modbus_client is None:
            print('Modbus client not connected, update data failed')
            return None, None

        for config in self._merge_config['read']:
            res = modbus_client.read(config['method'], config['start'], config['count'], 1)
            if res is None:
                continue
            start = config['start']
            for i, val in enumerate(res):
                read_result[start + i] = val
        for address in self._address_config.keys():
            res = modbus_client.read('read_holding_registers', address, 1, 1)
            if res is None:
                continue
            write_result[address] = res[0]
        return read_result, write_result

    def system_run(self):
        valve_sensor = self.get_sensor('Valves', 'Valve1')
        if valve_sensor is None:
            return
        valve_sensor.open(100)

    def system_stop(self):
        for plugin in self.plugin_dict.values():
            if plugin.name == 'Valves':
                continue
            for sensor in plugin.sensors.values():
                sensor.close()

    def get_computed_sensors(self, calculate_decimal_places: bool = False) -> list[dict]:
        """获取计算传感器值"""
        result = []
        computed_devices = self.sensors_config.get('computed_devices', {})
        ex_pattern = r'[a-zA-Z_\$][a-zA-Z0-9_.\']*' # 匹配变量名 包含下划线和点号

        for id, cfg in computed_devices.items():
            value_confg = cfg.get('value', {})
            expression: str = value_confg.get('expression', '')
            decimal_places: int = cfg.get('decimal_places', 0)
            if expression == '':
                continue
            def replace_value(expression) -> str | None:
                _expression = expression
                ex_tokens = re.findall(ex_pattern, expression)
                variables = [token for token in ex_tokens if token.startswith('$')]
                sensor_ids_and_keys = [token.split('.') for token in ex_tokens if token not in variables]
                for index,[plugin_name, sensor_id, key] in enumerate(sensor_ids_and_keys):
                    sensor = self.get_sensor(plugin_name, sensor_id)
                    if sensor is None or sensor.is_error:
                        return None
                    value = sensor.get_value(key)
                    if value is None:
                        return None
                    _expression = _expression.replace(ex_tokens[index], str(value))
                for var in variables:
                    var_value = get_variable_value(var[1:])
                    if var_value is None:
                        continue
                    _expression = _expression.replace(var, str(var_value))
                
                return _expression
            _expression = replace_value(expression)
            expression_backup = value_confg.get('expression_backup')
            if _expression is None and expression_backup is not None:
                _expression = replace_value(expression_backup)
            if _expression is not None:
                try:
                    value = evaluate_expression(_expression)
                except Exception as e:
                    print(f"Error evaluating expression: {e}")
                    value = 0
                if isinstance(value, complex):
                    value = 0
                formula_value = value
                if calculate_decimal_places:
                    formula_value = value * (10 ** decimal_places)
                formula_value = max(formula_value, value_confg.get('min', float('-inf')))
                formula_value = min(formula_value, value_confg.get('max', float('inf')))
                result.append({
                    'Id': id, 
                    'name': cfg.get('name', ''),
                    'label': cfg.get('label', ''),
                    'address': cfg.get('address', 0),
                    'type': cfg.get('type', 'other'),
                    'unit': cfg.get('unit', ''),
                    'original_value': value,
                    'value': formula_value,
                    'is_sensor': 0
                })
            else:
                # print(f'computed sensor {id} expression error: {expression}')
                result.append(None)
        return result

    def init_computed_sensors(self):
        """初始化计算传感器"""
        computed_devices = self.sensors_config.get('computed_devices', {})
        for _, cfg in computed_devices.items():
            address = cfg.get('address')
            label = cfg.get('label', '')
            name = cfg.get('name', '')
            decimal_places = cfg.get('decimal_places', 0)
            if address is not None:
                self._computed_address_config_list.append({
                    'address': address,
                    'data_type': 'holding_registers',
                    'description': f'{label} {name}',
                    'decimal_places': decimal_places
                })

    def _save_data_2_file(self, path: str):
        data = self.data
        if data is None:
            return
        save_data_2_csv(data, path)