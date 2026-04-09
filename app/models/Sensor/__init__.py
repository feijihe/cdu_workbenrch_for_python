from abc import ABC, abstractmethod
import re
from app.utils.evaluate_expression import evaluate_expression
from app.models.Emiter import emiter
from app.utils import to_u16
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
    write_key: str = 'DutyCycle'

    def __init__(self, name: str, parent_path: str, config: dict[str, Any], default_config: dict[str, Any]):
        self.name = name
        self.config = config
        self.parent_path = parent_path
        self.type = default_config.get('type', '')
        self.default_config = default_config
        self._param_defaults = self.default_config.get('param_defaults', {})
        self.keys = [key for key in self._param_defaults.keys() if not self._param_defaults.get(key, {}).get('ignore', False)]
        self.formula_value = {
            key: 0 for key in self.keys
        }
        self.state = sensor_state['no_work']

    def close(self) -> bool:
        return self.open(0)

    def open(self, value: float) -> bool:
        result = emiter.emit('plugin_control_by_name', self.parent_path, {
            "DutyCycle": value
        }, self.name, False)
        if result is None:
            return False
        success, _ = result
        return success
    
    def set_value(self, values: dict[str, int | bool]) -> tuple[bool, str]:
        write_result = {}
        msg = f'[{self.name} set value] '
        res = False
        for key, value in values.items():
            if key not in self.keys:
                msg += f'key "{key}" is not exist. {self.keys}.'
                continue
            config = self._param_defaults.get(key, {})
            write_method = config.get('write_method')
            if not write_method:
                msg += f'key "{key}" is not support write.'
                continue
            if value < config.get('min', float('-inf')) and value > config.get('max', float('inf')):
                msg += f'value {value} is out of range. must be between {config.get("min", float("-inf"))} and {config.get("max", float("inf"))}'
                continue
            write_result[key] = bool(value) if write_method == 'write_coils' else value
        if self.write_key in write_result:
            res = self.open(write_result[self.write_key])
            if not res:
                return False, f'open {self.write_key} failed. value is {write_result[self.write_key]}.'
            del write_result[self.write_key]
        return emiter.emit('plugin_control_by_name', self.parent_path, write_result, self.name, False) is not None, msg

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
        return self.state >= sensor_state['error']

    # def state(self) -> int:
    #     """
    #     Returns:
    #         int: 0 1 3 4
    #     """
    #     return self.calcul_state()

    # @abstractmethod
    def calcul_state(self) -> int:
        """计算传感器状态"""
        from app import alarm_config
        from app.models.plugins.utils import handle_trigger, check_sensor_alarm
        
        configs = alarm_config.config['single'].get(self.name, None)
        if configs is None or not isinstance(configs, dict):
            return sensor_state['work']
        for key, items in configs.items():
            if key not in self.keys:
                print('key "{key}" is not in data. {self.keys}')
                return sensor_state['work']
            if isinstance(items, dict):
                items = list(items.values())
            for item in items:
                value = self.formula_value.get(key) or self._format_data(key)
                if check_sensor_alarm(item, value):
                    trigger = item.get('trigger', None)
                    if trigger is not None:
                        handle_trigger(trigger)
                    level = item.get('level', 'warning')
                    return sensor_state[level]
        return sensor_state['work']

    def _format_data(self, key: str, data: dict[str, Any] | None = None) -> float:
        """格式化数据"""
        from app import sensor_config
        from app.models.plugins.utils import get_formula

        conection_config = sensor_config.config.get('correction', {}).get(self.name, {}).get(key, {})
        unit_config = sensor_config.config.get('unit_config', {}).get(self.parent_path, {}).get(key, {})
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
        result = value
        if formula is not None:
            def replace_variable(match: re.Match[str]):
                var_name = match.group(1)
                if data is not None:
                    value = data.get(var_name, 0) or 0
                else:
                    value = self.data.get(var_name, 0) or 0
                return str(value)
            
            expression = re.sub(r'\$([A-Za-z0-9_]+)', replace_variable, formula)
            try:
                result = evaluate_expression(expression)
            except Exception as e:
                print(f'format_data error: {e}')
                return result
        try:
            result = conection_k * result + conection_b
            # 处理单位转换
            if unit_config:
                units = unit_config.get('units', None)
                unit_index = unit_config.get('value', 0)
                if isinstance(units, list):
                    try:
                        convert: str = units[unit_index].get('convert')
                        convert.replace('$value', f'{result}')
                        result = evaluate_expression(convert)
                    except Exception as e:
                        print(f'unit convert error: {e}')

            result = round(result, decimal_places)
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
    'ReadOnlySensor',
    'FillPumpSensor'
]

from .FanSensor import FanSensor
from .PumpSensor import PumpSensor
from .ValveSensor import ValveSensor
from .ReadOnlySensor import ReadOnlySensor
from .FillPump import FillPumpSensor
