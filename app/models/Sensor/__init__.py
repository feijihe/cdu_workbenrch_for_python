from abc import ABC, abstractmethod
import re
from app.utils.evaluate_expression import evaluate_expression
from app.utils import to_u16
from app.models.Emiter import emiter
from typing import Any

class Sensor(ABC):
    name: str
    config: dict[str, Any]
    parent_path: str
    default_config: dict[str, Any]
    state: int
    data: dict[str, Any]
    redfish_version: str = 'v1_7_0'
    index: int = 0
    type: str = 'sensor'
    formula_value: dict[str, float] = {}
    keys = []

    def __init__(self, name: str, parent_path: str, config: dict[str, Any], default_config: dict[str, Any]):
        self.name = name
        self.config = config
        self.parent_path = parent_path
        self.type = default_config.get('type', '')
        self.default_config = default_config
        self.keys = [key for key in self.default_config.get('param_defaults', {}).keys() if not self.default_config.get('param_defaults', {}).get(key, {}).get('ignore', False)]
        self.formula_value = {
            key: 0 for key in self.keys
        }
        self.state = sensor_state['no_work']

    @abstractmethod
    def close(self):
        pass

    @abstractmethod
    def open(self, value: float):
        pass

    # @abstractmethod
    def update_data(self, data: dict[str, Any]):
        self.data = data
        self.state = self.calcul_state()
        for key in self.keys:
            self.formula_value[key] = self._format_data(key)

    @abstractmethod
    def get_redfish_data(self) -> dict[str, Any]:
        """格式化传感器数据"""
        pass

    @abstractmethod
    def get_cdu_data(self) -> dict[str, Any]:
        """格式化传感器数据"""
        pass

    @property
    def is_error(self) -> bool:
        return self.state == sensor_state['error']

    # def state(self) -> int:
    #     """
    #     Returns:
    #         int: 0 1 3 4
    #     """
    #     return self.calcul_state()

    # @abstractmethod
    def calcul_state(self) -> int:
        """计算传感器状态"""
        from app import alarm_config, system_state
        from app.models.utils import compare, is_pump_open
        from app.models.plugins.utils import handle_trigger
        
        configs = alarm_config.config['single'].get(self.name, None)
        if configs is None:
            return sensor_state['work']
        if isinstance(configs, dict):
            configs = list(configs.values())
        for item in configs:
            key = item.get('key', 'value')
            if key not in self.data:
                print('key "{key}" is not in data. {self.keys}')
                return sensor_state['no_work']
            value = self.formula_value.get(key) or self._format_data(key)
            is_shutdown_comparison = item.get('is_shutdown_comparison', True) # 停机后是否检查
            is_pump_close_comparison = item.get('is_pump_close_comparison', True) # 关闭泵后是否检查
            is_continuous_comparison = (not is_shutdown_comparison and not system_state.state) or (not is_pump_close_comparison and not is_pump_open())
            if not is_continuous_comparison and not compare(value, item.get(key), item['comparator']):
                trigger = item.get('trigger', None)
                if trigger is not None:
                    handle_trigger(trigger)
                emiter.emit('mb_server_set_values', 'coils', item['address'], [1])
                level = item.get('level', 'warning')
                return sensor_state[level]
            else:
                emiter.emit('mb_server_set_values', 'coils', item['address'], [0])
        return sensor_state['work']

    def _format_data(self, key: str, data: dict[str, Any] | None = None) -> float:
        """格式化数据"""
        from app import sensor_config
        from app.models.plugins.utils import get_formula

        conection_config = sensor_config.config.get('correction', {}).get(self.name, {}).get(key, {})
        conection_k = conection_config.get('k', {}).get('value', 1)
        conection_b = conection_config.get('b', {}).get('value', 0)
        if data is not None:
            value = data.get(key, 0) or 0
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
        _formula = self.config.get('formula', None) or param_config.get('formula', None)
        formula = get_formula(_formula, value)
        if isinstance(formula, int) or isinstance(formula, float):
            return formula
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
            try:
                result = conection_k * value + conection_b
                return result
            
            except Exception as e:
                print(f'format_data error: {e}')
                return value

        def replace_variable(match: re.Match[str]):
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
            result = conection_k * value + conection_b
            self.formula_value[key] = result
            return result
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f'evaluate_expression error: {e}')
            self.formula_value[key] = 0
            return value
        
    def _formate_hmi_data(self, key: str, data: dict[str, Any] | None = None) -> int:
        """格式化HMI数据"""
        value = self.formula_value.get(key, 0)
        params_config = self.default_config.get('param_defaults', None)
        if params_config is None:
            return int(value)
        param_config = params_config.get(key, None)
        if param_config is None:
            return int(value)
        
        decimal_places: int = param_config.get('decimal_places', 0)
        res = value * (10 ** decimal_places)
        if res < 0 or res > 65535:
            res = to_u16(int(res))

        return int(round(res))

    def get_decimal_places(self, key: str) -> int:
        """获取参数的decimal_places"""
        params_config = self.default_config.get('param_defaults', None)
        if params_config is None:
            return 0
        param_config = params_config.get(key, None)
        if param_config is None:
            return 0
        return param_config.get('decimal_places', 0)

    def get_value(self, key: str) -> float:
        """获取参数的值"""
        return self.formula_value.get(key, 0)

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
    'Sensor',
    'sensor_state',
    'ReadOnlySensor'
]

from .FanSensor import FanSensor
from .PumpSensor import PumpSensor
from .ValveSensor import ValveSensor
from .ReadOnlySensor import ReadOnlySensor
