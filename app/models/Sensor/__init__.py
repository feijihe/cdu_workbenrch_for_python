from abc import ABC, abstractmethod
import re
from typing import Dict
from app.utils.evaluate_expression import evaluate_expression
from app.utils import to_u16
from app.models.Emiter import emiter

class Sensor(ABC):
    name: str
    config: Dict
    default_config: Dict
    state: str
    data: Dict
    redfish_version: str = 'v1_7_0'
    index: int = 0
    type: str = 'sensor'
    formula_value = {}
    keys = []

    def __init__(self, name: str, config: Dict, default_config: Dict):
        self.name = name
        self.config = config
        self.default_config = default_config
        self.keys = list(self.default_config.get('param_defaults', {}).keys())
        self.formula_value = {
            key: None for key in self.keys
        }

    @abstractmethod
    def close(self):
        pass

    @abstractmethod
    def open(self):
        pass

    # @abstractmethod
    def update_data(self, data: Dict):
        self.data = data

    @abstractmethod
    def get_redfish_data(self) -> dict:
        """格式化传感器数据"""
        pass

    @abstractmethod
    def get_cdu_data(self) -> dict:
        """格式化传感器数据"""
        pass

    @property
    def state(self) -> int:
        """
        Returns:
            int: 0 1 3 4
        """
        return self.calcul_state()
    
    # @abstractmethod
    def calcul_state(self) -> int:
        """计算传感器状态"""
        from app import alarm_config
        
        config = alarm_config.config.get(self.name, None)
        if config is None:
            return sensor_state['work']
        for key, cfg in config.items():
            if key not in self.data:
                return sensor_state['no_work']
            value = self.formula_value.get(key) or self._format_data(key)
            for item in cfg:
                if 'min' in item:
                    if value < item['min']:
                        emiter.emit('change_light_state', 'y', 1)
                        emiter.emit('mb_server_set_values', 'coils', item['address'], [1])
                        return sensor_state['warning']
                    else:
                        emiter.emit('change_light_state', 'y', 0)
                        emiter.emit('mb_server_set_values', 'coils', item['address'], [0])
                if 'max' in item:
                    if value > item['max']:
                        emiter.emit('change_light_state', 'y', 1)
                        emiter.emit('mb_server_set_values', 'coils', item['address'], [1])
                        return sensor_state['warning']
                    else:
                        emiter.emit('change_light_state', 'y', 0)
                        emiter.emit('mb_server_set_values', 'coils', item['address'], [0])
        return sensor_state['work']

    def _format_data(self, key: str, data = None):
        """格式化数据"""
        if data is not None:
            value = data.get(key, 0)
        else:
            value = self.data.get(key, 0) or 0
        # if value != self.formula_value[key]:
        #     self.formula_value[key] = value
        params_config = self.default_config.get('param_defaults', None)
        if params_config is None:
            return value
        param_config = params_config.get(key, None)
        if param_config is None:
            return value
        formula: str = self.config.get('formula', None) or param_config.get('formula', None)
        decimal_places: int = param_config.get('decimal_places', 0)
        # 处理decimal_places参数
        try:
            if decimal_places < 0:
                decimal_places = 0
        except:
            decimal_places = 0
        finally:
            param_config['decimal_places'] = decimal_places
        if formula is None:
            return value

        def replace_variable(match):
            var_name = match.group(1)
            if data is not None:
                value = data.get(var_name, 0) or 0
            else:
                value = self.data.get(var_name, 0) or 0
            return str(value)
        
        expression = re.sub(r'\$([A-Za-z0-9_]+)', replace_variable, formula)
        try:
            _value = evaluate_expression(expression)
            value = round(_value, decimal_places)
            self.formula_value[key] = value
            return value
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f'evaluate_expression error: {e}')
            self.formula_value[key] = None
            return value
        
    def _formate_hmi_data(self, key: str, data = None):
        """格式化HMI数据"""
        value = self._format_data(key, data)
        params_config = self.default_config.get('param_defaults', None)
        if params_config is None:
            return int(value)
        param_config = params_config.get(key, None)
        if param_config is None:
            return value
        
        decimal_places: int = param_config.get('decimal_places', 0)
        res = value * (10 ** decimal_places)
        if res < 0 or res > 65535:
            res = to_u16(int(res))

        return int(round(res))

sensor_state = {
    'no_work': 0,
    'work': 1,
    'warning': 2,
    'error': 3
}

__all__ = [
    'FanSensor',
    'PumpSensor',
    'ValveSensor',
    'FlowSensor',
    'TemperatureSensor',
    'PressureSensor',
    'Sensor',
    'sensor_state',
    'PhSensor',
    'PhtSensor',
]


from .FanSensor import FanSensor
from .PumpSensor import PumpSensor
from .ValveSensor import ValveSensor
from .FlowSensor import FlowSensor
from .TemperatureSensor import TemperatureSensor
from .PressureSensor import PressureSensor
from .PhSensor import PhSensor
from .PhtSensor import PhtSensor
