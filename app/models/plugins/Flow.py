from copy import deepcopy
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml
from app.models.Sensor import FlowSensor


class Flow(Plugin):
    name = "Flows"
    is_sensor = True
    sensors: Dict[str, FlowSensor] = {}
    computed_sensors: Dict[str, str] = {}
    SensorClass = FlowSensor

    def __init__(self, config):
        super().__init__(config)
        self.names = ["Flow_Rate"]

        self.init_sensors()

    def get_data_by_id(self, id) -> Dict:
        data = self.data[int(id) - 1]
        
        return self._format_data(data, id)

    def get_sensor_state(self) -> Dict:
        sensor_state = {}
        for sensor in self.sensors.values():
            state_value = {}
            state_value['value'] = sensor.data['value']
            state_value['state'] = sensor.state
            sensor_state[sensor.name] = state_value

