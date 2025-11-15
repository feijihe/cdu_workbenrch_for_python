from app.utils import set_timeout, get_next_item_in_list
from ..Sensor import Sensor
from typing import List, Dict
from ..Sensor import sensor_state


class GroupManager:
    def __init__(self, sensors: List[Sensor]):
        self.sensors = sensors

    @property
    def value(self):
        """返回当前传感器"""
        for sensor in self.sensors:
            if sensor.state != sensor_state['error']:
                return sensor.data['value']
        return self.sensors[0].data['value']

    @property
    def sensor(self):
        """返回当前传感器状态"""
        for sensor in self.sensors:
            if sensor.state != sensor_state['error']:
                return sensor
        return self.sensors[0]
