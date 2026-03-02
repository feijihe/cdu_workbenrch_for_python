from typing import TypedDict, Callable
from app.models import FileStore
from app.models.Emiter import emiter
from app.utils import get_path_and_type_with_address, get_dict_value_by_path, calc_config_value, set_config_value_by_path
from app.models.types import RegishtersType, WriteMethod, ReadMethod, AddressItem, MergeConfig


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

class StoreConfig(TypedDict):
    store: FileStore
    config: dict
    address_map: dict[int, dict]
    path_key: str | None

class ModbusConfigStore():
    def __init__(self):
        self._first_write = True
        self.datas: dict[str, StoreConfig] = {}
        self.address_config: dict[RegishtersType, dict[int, AddressItem]] = {
            'holding_registers': {},
            'coils': {},
            # 'input_registers': {},
            # 'discrete_inputs': {},
        }
        self._after_write_callback: Callable | None = None
        self._merged_config: dict[RegishtersType, list[MergeConfig]] = {
            'holding_registers': [],
            'coils': [],
            # 'input_registers': [],
            # 'discrete_inputs': [],
        }
    
    def add_store(self, key: str, store: FileStore, path_key: str | None = None):
        config = self._get_store_config(store, path_key)
        self.datas[key] = {
            'store': store,
            'config': config,
            'address_map': get_path_and_type_with_address(config),
            'path_key': path_key
        }

    def _get_store_config(self, store: FileStore, key: str | None = None):
        if key is None:
            return store.config
        if key not in store.config:
            return {}
        return store.config[key]
    def after_write(self):
        def decorator(func):
            self._after_write_callback = func
        return decorator

    def _update_config(self, key: str, path: str, value):
        data = self.datas[key]
        config = data['config']
        if not set_config_value_by_path(config, path, value):
            return False
        res = data['store'].save_config()
        
        return res

    def _get_path_by_address(self, data_type: RegishtersType, address: int) -> tuple[str, str, StoreConfig] | None:
        if address not in self.address_config[data_type]:
            return None
        key = self.address_config[data_type].get(address, {}).get('key', None)
        if key is None:
            return None
        data = self.datas[key]
        path = data['address_map'][address][data_type]

        return path, key, data

    def write_config(self, data_type: RegishtersType, address: int, value: int) -> bool:
        result = self._get_path_by_address(data_type, address)
        if result is None:
            return False
        path, key, data = result
        res = self._update_config(key, path, value)
        if res:
            emiter.emit('on_modbus_config_change', data_type, address, path, value)
            if self._after_write_callback:
                self._after_write_callback(data['config'])
        
        return res
        
    def write_register(self, config, key: str):
        if isinstance(config, list):
            for cfg in config:
                self.write_register(cfg, key)
            return
        if isinstance(config, dict) and 'address' not in config:
            for child in config.values():
                if isinstance(child, dict):
                    self.write_register(child, key)
        address = config.get('address')

        data_type = config.get('data_type', 'holding_registers')
        if address is not None:
            if self._first_write:
                if self.address_in_config(data_type, address):
                    print(f'address is {address} already in store, data_type is {data_type}')
                else:
                    self.address_config[data_type][address] = {
                        'address': address,
                        'data_type': data_type,
                        'key': key,
                        'description': config.get('description', '')
                    }
            decimal_places = config.get('decimal_places', 0)
            config_key = config.get('key', 'value')
            value = config.get(config_key, 0)
            if decimal_places > 0:
                value = value * (10 ** decimal_places)
            from app.utils import to_u16
            write_value = to_u16(int(value))
            # emiter.emit('mb_server_set_values', data_type, address, [write_value])
            emiter.emit('modbus_client_write', get_write_method_by_type(data_type), address, write_value, 1)
            if 'max' in config and isinstance(config['max'], dict):
                self.write_register(config['max'], key)
            if 'min' in config and isinstance(config['min'], dict):
                self.write_register(config['min'], key)
        if 'children' in config and isinstance(config['children'], list):
            for child in config['children']:
                self.write_register(child, key)

    def write_register_all(self):
        from app import modbus_client_manager


        if not modbus_client_manager.connected:
            return False
        
        for key, data in self.datas.items():
            for item in data['config'].values():
                self.write_register(item, key)
        if self._first_write:
            from app.models.utils import merge_contiguous_addresses

            for data_type, address_item in self.address_config.items():
                self._merged_config[data_type] = merge_contiguous_addresses(list(address_item.keys()), get_read_method_by_type(data_type))
        self._first_write = False
    
    def address_in_config(self, data_type: RegishtersType, address: int):
        return address in self.address_config[data_type]

    def write_interceptors(self, data_type: RegishtersType, address: int, values: list[int]) -> bool:
        result = self._get_path_by_address(data_type, address)
        if result is None:
            return False
        path, _, data = result
        if path is None:
            print(f'address is {address} not found in config')
            return False
        config = get_dict_value_by_path(data['config'], path)
        value = values[0]
        calc_value = self.calc_value(config, value)
        if data_type == 'coils':
            return True
        if 'min' in path:
            max_config_path = path.replace('min', 'max')
            max_config = get_dict_value_by_path(data['config'], max_config_path)
            if max_config is not None:
                max_value = max_config.get('value', calc_value)
                if calc_value >= max_value:
                    print(f'address=[{address}], value is {calc_value} can not more than {max_value}')
                    return False
        if 'max' in path:
            min_config_path = path.replace('max', 'min')
            min_config = get_dict_value_by_path(data['config'], min_config_path)
            if min_config is not None:
                min_value = min_config.get('value', calc_value)
                if calc_value <= min_value:
                    print(f'address=[{address}], value is {calc_value} can not less than {min_value}')
                    return False
        if not self._range_valid(config, calc_value):
            return False
        if not self._threshold_valid(config, calc_value):
            return False
        if not self._special_rules_valid(config, calc_value):
            return False
        return True

    def _range_valid(self, config, value):
        if "range" in config:
            range_config = config["range"]
            if value < range_config.get("from", float('-inf')):
                print(f'address is {config["address"]} value is {value} can not less than {range_config.get("from")}.')
                return False
            if value > range_config.get("to", float('inf')):
                print(f'address is {config["address"]} value is {value} can not more than {range_config.get("to")}')
                return False
        return True
    
    def _threshold_valid(self, config, value):
        if "min" in config or "max" in config:
            min_value = config.get("min", value)
            if isinstance(min_value, dict):
                min_value = min_value.get('value', value)
            max_value = config.get("max", value)
            if isinstance(max_value, dict):
                max_value = max_value.get('value', value)
            if value < min_value or value > max_value:
                print(f'address is {config["address"]}, value is {value} not in range {min_value} to {max_value}')
                return False
        return True

    def _special_rules_valid(self, config, value):
        if "special_rules" in config:
            special_rules = config["special_rules"]
            if isinstance(special_rules, list):
                if value not in special_rules:
                    print(f'address is {config["address"]} value is {value} not in special rules {special_rules}')
                    return False
        return True

    def register_custom_interceptors(self, interceptors: list):
        self.custom_interceptors = interceptors

    def calc_value(self, config, value=None):
        if value is None:
            value = config.get('value', 0)
        decimal_places = config.get('decimal_places', 0)
        
        return calc_config_value(value, decimal_places)

    def reset_register_config(self):
        for key in self.datas.keys():
            self.reset_register_config_by_key(key)
    
    def reset_register_config_by_key(self, key: str):
        data = self.datas[key]
        data['store'].reset_config()
        data['config'] = self._get_store_config(data['store'], data['path_key'])
        self.write_register(data['config'], key)

    def read_register(self):
        from app import modbus_client_manager

        modbus_client = modbus_client_manager.current_client
        if not modbus_client_manager.connected or modbus_client is None:
            return False
        # print('----', self._merged_config)
        for data_type, config_list in self._merged_config.items():
            for config in config_list:
                res = modbus_client.read(config['method'], config['start'], config['count'], 1)
                if res is None:
                    continue
                start = config['start']
                for i, val in enumerate(res):
                    address = start + i
                    result = self._get_path_by_address(data_type, address)
                    if result is None:
                        continue
                    path, _, data = result
                    if path is None:
                        print(f'address is {address} not found in config')
                        continue
                    original_config = get_dict_value_by_path(data['config'], path)
                    if original_config is None:
                        print(f'path is {path} not found in config, address is {address}')
                        continue
                    value_key = original_config.get('key', 'value')
                    decimal_places = original_config.get('decimal_places', 0)
                    original_value = original_config.get(value_key, 0)
                    new_value:int = int(val)
                    if decimal_places > 0:
                        new_value = new_value / (10 ** decimal_places)
                    if new_value != original_value:
                        # self._update_config(key, path, new_value)
                        self.write_config(data_type, address, new_value)

mb_config_store = ModbusConfigStore()
