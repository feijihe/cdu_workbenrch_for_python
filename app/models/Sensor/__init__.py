from abc import ABC, abstractmethod
from typing import Dict, Any

class Sensor(ABC):
    name: str
    config: Dict
    state: str
    data: Dict
    redfish_version: str = 'v1.7.0'

    def __init__(self, name: str, config: Dict):
        self.name = name
        self.config = config
        pass

    @abstractmethod
    def close(self):
        pass

    @abstractmethod
    def open(self):
        pass

    # @abstractmethod
    def update_data(self, data: Dict):
        """
        检查传感器状态
        Returns:
            str: 'working'  'not working' 'warning' 'abnormal'
        """
        self.data = data
        pass

    def get_formatted_data(self) -> Dict:
        return self._format_data()

    @abstractmethod
    def _format_data(self) -> (bool, dict):
        """格式化传感器数据"""
        pass

    @property
    def state(self) -> int:
        """
        Returns:
            int: 0 1 3 4
        """
        pass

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
    'FlowSensor',
    'TemperatureSensor',
    'PressureSensor',
    'Sensor',
    'sensor_state',
]


from .FanSensor import FanSensor
from .PumpSensor import PumpSensor
from .FlowSensor import FlowSensor
from .TemperatureSensor import TemperatureSensor
from .PressureSensor import PressureSensor
