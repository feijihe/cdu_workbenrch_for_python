from ..Sensor import Sensor


class GroupManager:
    def __init__(self, sensors: list[Sensor], name):
        self.sensors = sensors
        self.name = name

    @property
    def value(self):
        """返回当前传感器"""
        return self.sensor.data['value']

    @property
    def sensor(self) -> Sensor:
        """返回当前传感器状态"""
        for sensor in self.sensors:
            if not sensor.is_error:
                return sensor
        return self.sensors[0]
