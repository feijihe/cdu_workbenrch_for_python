from abc import ABC, abstractmethod
from typing import Dict, Any
from app.utils.evaluate_expression import evaluate_expression

class Sensor(ABC):
    name: str
    config: Dict
    default_config: Dict
    state: str
    data: Dict
    redfish_version: str = 'v1_7_0'
    index: int = 0
    type: str = 'sensor'

    def __init__(self, name: str, config: Dict, default_config: Dict):
        self.name = name
        self.config = config
        self.default_config = default_config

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
        pass

    def _format_data(self, key: str):
        """格式化数据"""
        value = self.data.get(key, 0)
        params_config = self.default_config.get('param_defaults', None)
        if params_config is None:
            return value
        param_config = params_config.get(key, None)
        if param_config is None:
            return value
        formula: str = param_config.get('formula', None)
        if formula is None:
            return value
        
        expression = formula.replace(f'${key}', str(value))
        try:
            return evaluate_expression(expression)
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f'evaluate_expression error: {e}')
            return value

sensor_state = {
    'no_work': 0,
    'work': 1,
    # 'cold_water': 1.
    # 'hot_water': 2,
    'warning': 3,
    'error': 4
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
]


from .FanSensor import FanSensor
from .PumpSensor import PumpSensor
from .ValveSensor import ValveSensor
from .FlowSensor import FlowSensor
from .TemperatureSensor import TemperatureSensor
from .PressureSensor import PressureSensor
