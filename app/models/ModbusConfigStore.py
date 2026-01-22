from app.models import FileStore
from app.models.Emiter import emiter
from app.utils import get_path_and_type_with_address, get_dict_value_by_path, calc_config_value, set_dict_value_by_path


class ModbusConfigStore():
    def __init__(self, store: FileStore, key: str | None = None):
        self.fs = store
        self.store_key = key
        self.address_map = get_path_and_type_with_address(self.config)
        self.custom_interceptors = None
        self._after_write_callback = None
    
    @property
    def config(self):
        if self.store_key is None:
            return self.fs.config
        if self.store_key not in self.fs.config:
            return {}
        return self.fs.config[self.store_key]

    def after_write(self):
        def decorator(func):
            self._after_write_callback = func
        return decorator

    def update_config(self, path, value):
        set_dict_value_by_path(self.config, path, value)
        self.fs.save_config()
        if self._after_write_callback:
            self._after_write_callback(self.config)

    def write_register_config(self, config=None):
        if config is None:
            config = self.config
        address = config.get('address')
        decimal_places = config.get('decimal_places', 0)
        value = config.get('value', 0)
        if decimal_places > 0:
            value = value * (10 ** decimal_places)
        from app.utils import to_u16

        write_value = to_u16(int(value))
        data_type = config.get('data_type', 'holding_registers')
        if address is not None:
            emiter.emit('mb_server_set_values', data_type, address, [write_value])
        if 'children' in config and isinstance(config['children'], list):
            for child in config['children']:
                self.write_register_config(child)
    
    def address_in_config(self, address):
        return address in self.address_map

    def write_interceptors(self, data_type, address, values) -> bool:
        if address not in self.address_map:
            return True
        path = self.address_map[address].get('path')
        if path is None:
            print(f'address is {address} not found in config')
            return False
        config = get_dict_value_by_path(self.config, path)
        value = self.calc_value(config, values[0])
        if data_type == 'coils':
            self.update_config(path, value)
            return True
        if "min" in config or "max" in config:
            min_value = config.get("min", value)
            max_value = config.get("max", value)
            if value < min_value or value > max_value:
                print(f'address is {address} value is {value} not in range {min_value} to {max_value}')
                return False
        if "special_rules" in config:
            special_rules = config["special_rules"]
            if isinstance(special_rules, list):
                value = self.calc_value(config, values[0])
                if value not in special_rules:
                    print(f'address is {address} value is {value} not in special rules {special_rules}')
                    return False
        self.update_config(path, value)
        return True

    def register_custom_interceptors(self, interceptors: list):
        self.custom_interceptors = interceptors

    def calc_value(self, config, value=None):
        if value is None:
            value = config.get('value', 0)
        decimal_places = config.get('decimal_places', 0)
        
        return calc_config_value(value, decimal_places)

    def reset_register_config(self):
        self.fs.reset_config()
        self.write_register_config()
