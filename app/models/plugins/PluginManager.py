
from app.models.plugins import Plugin, get_plugin_class_by_name
from typing import Dict, Any
import time
from app.models.utils import merge_contiguous_addresses
import yaml

class PluginManager:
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

    def init_plugins(self):
        with open('app/configuration/sensors.yaml', 'r', encoding='utf-8') as file:
            self.sensors_config = yaml.safe_load(file)

        for plugin_config in self.sensors_config['plugins']:
            plugin_name = list(plugin_config.keys())[0]
            try:
                options = plugin_config[plugin_name]
                properties = options['properties']
                config = options['config']
                PluginClass = get_plugin_class_by_name(plugin_name)
                plugin = PluginClass(properties, config)
                self.register_plugin(plugin)
                print(f'Plugin {plugin_name} registered')
            except ValueError as e:
                print(e)
                continue
        self._update_merge_config()
    # 注册插件
    def register_plugin(self, plugin: Plugin):
        self.plugin_dict[plugin.name.lower()] = plugin
        config = plugin.config
        self._update_config(config)

    # 获取插件
    def get_plugin_by_name(self, name: str) -> Plugin | None:
        name = name.lower()
        return self.plugin_dict.get(name, None)

    # 更新插件数据
    def update_plugin_data(self):
        read_result = self._get_read_result()
        if read_result is None:
            print('Modbus client not connected, update data failed')
            return
        for plugin in self.plugin_dict.values():
            plugin.update_date_by_result(read_result)

    # 获取所有插件数据
    def get_all_plugin_data(self) -> Dict[str, Dict]:
        data = {}
        for name, plugin in self.plugin_dict.items():
            data[name] = plugin.get_cdu_data()
        return data
    
    # 获取所有传感器数据
    def get_all_sensor_data(self) -> Dict[str, Dict]:
        data = []
        for plugin in self.plugin_dict.values():
            if plugin.is_sensor:
                _data = plugin.get_cdu_data()
                computed_data = plugin.get_computed_sensor_value()
                data.extend(_data)
                data.extend(computed_data)
        return data

    # 检查插件是否支持写入
    def check_plugin_can_write(self, plugin_name: str) -> bool:
        plugin = self.get_plugin_by_name(plugin_name)
        if plugin is None:
            return False
        return plugin.can_write

    # 获取所有组件数据
    def get_all_component_data(self):
        data = {}
        for plugin in self.plugin_dict.values():
            sensor_state = plugin.get_sensor_state()
            data.update(sensor_state)
        return data

    # 插件注册完成后调用
    def register_finish(self):
        self._update_merge_config()

    def _update_config(self, config):
        defaults = config.get('defaults')
        devices = config.get('devices')
        for device_config in devices.values():
            for key, cfg in device_config.items():
                read_method = defaults["param_defaults"].get(key).get('read_method')
                write_method = defaults["param_defaults"].get(key).get('write_method', None)
                if read_method:
                    if read_method in self._config['read']:
                        self._config['read'][read_method].append(cfg.get('address'))
                    else:
                        self._config['read'][read_method] = [cfg.get('address')]
                if write_method:
                    if write_method in self._config['write']:
                        self._config['write'][write_method].append(cfg.get('address'))
                    else:
                        self._config['write'][write_method] = [cfg.get('address')]

    def _update_merge_config(self):
        for operation, cfg in self._config.items():
            for method, addresses in cfg.items():
                self._merge_config[operation].extend(merge_contiguous_addresses(addresses, method))

    def _get_read_result(self):
        from app import modbus_client_manager

        read_result = {}
        if not modbus_client_manager.connected:
            is_connected_success = modbus_client_manager.connect()
            print('Modbus client not connected, try to connect')
            if not is_connected_success:
                print('Modbus client not connected, update data failed')
                return None
        
        modbus_client = modbus_client_manager.current_client

        for config in self._merge_config['read']:
            res = modbus_client.read(config['method'], config['start'], config['count'], 1)
            if res is None:
                print(f'read {config["method"]} {config["start"]} {config["count"]} failed')
                continue
            start = config['start']
            for i, val in enumerate(res):
                read_result[start + i] = val
        return read_result