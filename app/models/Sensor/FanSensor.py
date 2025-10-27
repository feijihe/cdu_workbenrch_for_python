from . import Sensor


class FanSensor(Sensor):
    state = 'working'
    def __init__(self, name: str, config: Dict):
        super().__init__(name, config)
        self.name = name
        self.config = config
        pass

    
    def update_data(self, data):
        self.data = data
        self.state = data['state']


