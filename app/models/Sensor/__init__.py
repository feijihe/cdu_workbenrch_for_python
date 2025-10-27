from abc import ABC, abstractmethod
from typing import Dict, Any

class Sensor(ABC):
    name: str
    config: Dict
    state: str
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

    @abstractmethod
    def update_data(self, data: Dict):
        """
        检查传感器状态
        Returns:
            str: 'working'  'not working' 'warning' 'abnormal'
        """
        pass
