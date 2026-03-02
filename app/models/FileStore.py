import json
import yaml
import os
import copy
from typing import Any, Callable
from app.utils.types import ConfigType


EVENT_NAME = 'change'

class FileStore:
    config: ConfigType = {}
    config_path: str
    default_path: str
    _last_config: ConfigType
    config_change_callback: dict[str, Callable[[ConfigType, ConfigType], None]]
    def __init__(self, config_path: str, default_path: str = ''):
        self.config_path = config_path
        self.default_path = default_path
        self.config_change_callback = {}

        if not os.path.exists(self.config_path):
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            self.config = self.get_default_config()
            _ = self.save_config()
        else:
            self.config = self.load_config()
        self._last_config = copy.deepcopy(self.config)
    
    def load_config(self) -> ConfigType:
        config = self._read_file(self.config_path)
        if config == {}:
            config = self.get_default_config()
        return config
    
    def save_config(self) -> bool:
        try:
            self._write_file(self.config_path, self.config)
            # self.config = self.load_config()
            if self.config_change_callback.get(EVENT_NAME):
                self.config_change_callback[EVENT_NAME](self.config, self._last_config)
            self._last_config = copy.deepcopy(self.config)
            return True
        except Exception as e:
            print(f'保存配置文件 {self.config_path} 失败: ', e)
            return False

    def change(self) -> Callable[[Any], None]:
        def decorator(func: Callable[[ConfigType, ConfigType], None]):
            self.config_change_callback[EVENT_NAME] = func
        return decorator

    def get_default_config(self) -> ConfigType:
        if self.default_path == '':
            return {}
        if os.path.exists(self.default_path):
            config = self._read_file(self.default_path)
            return config
        return {}
        
    def reset_config(self) -> None:
        default_config = self.get_default_config()
        if not default_config:
            return
        self.config = default_config
        _ = self.save_config()

    def _read_file(self, path: str) -> ConfigType:
        config: ConfigType = {}
        with open(path, "r", encoding='utf-8') as f:
            if path.endswith('.json'):
                config = json.load(f) or {}
            elif path.endswith('.yaml'):
                config = yaml.safe_load(f) or {}
        return config

    def _write_file(self, path: str, config: ConfigType) -> None:
        with open(path, "w", encoding='utf-8') as f:
            if path.endswith('.json'):
                json.dump(config, f, indent=2, ensure_ascii=False)
            elif path.endswith('.yaml'):
                yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
