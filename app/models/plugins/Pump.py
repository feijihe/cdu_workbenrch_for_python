from copy import deepcopy
from app.utils import async_scheduler, format_times, get_next_item_in_list, schedule_cron_job, get_formatted_datetime
from .utils import generate_merged_config
from . import Plugin, sensor_state
from typing import Dict
import yaml
from app.models.Sensor import PumpSensor


class Pump(Plugin):
    name = "Pumps"
    is_sensor = False
    sensors: Dict[str, PumpSensor] = {}
    can_write = True

    def __init__(self):
        super().__init__()
        self.init_config()
        self.init_sensors()

    def init_sensors(self):
        """初始化传感器"""
        for id, config in self.config['devices'].items():
            self.sensors[id] = PumpSensor(id, config)

    def get_sensor_state(self) -> Dict:
        sensor_state = {}
        for sensor in self.sensors.values():
            sensor_state[sensor.name] = sensor.state

        return sensor_state

    def init_config(self):
        with open('app/configuration/sensors/pump.yaml', 'r', encoding='utf-8') as file:
            self.config = yaml.safe_load(file)
            self.merged_config = generate_merged_config(self.config)
        group_list = self.config.get('group_list', [])

        for group in group_list:
            devices = group.get('devices', [])
            auto_switch = group.get('auto_switch', False)
            if auto_switch:
                self.auto_switch(devices, group.get('operating_cycle', 0))
        
    def auto_switch(self, device_id_list: list, operating_cycle: int, current_device_id: str=None):
        """切换泵的状态"""

        from app.utils import set_timeout
        if current_device_id is None:
            current_device_id = device_id_list[0]
        def switch_pump():
            print(get_formatted_datetime())
            current_sensor = self.sensors[current_device_id]
            next_device_id = get_next_item_in_list(device_id_list, current_device_id)
            next_sensor = self.sensors[next_device_id]

            while next_sensor.state == sensor_state['error']:
                print(f'水泵 {next_device_id} 状态错误，切换到下一个继续尝试')
                next_device_id = get_next_item_in_list(device_id_list, next_device_id)
                next_sensor = self.sensors[next_device_id]
                if next_device_id == current_device_id:
                    print(f'当前运行水泵：{current_device_id}， 已切换到最后一个水泵，无多余可用水泵')
                    self.auto_switch(device_id_list, operating_cycle, current_device_id)
                    return 
            # 新开启新水泵，再关闭旧水泵
            next_sensor.open()
            current_sensor.close()
            (times, units) = format_times(operating_cycle)
            time_str = ' '.join([f'{time} {unit}' for time, unit in zip(times, units)])
            print(f'水泵 {current_device_id} 已运行 {time_str}, 切换到水泵 {next_device_id}')

            self.auto_switch(device_id_list, operating_cycle, next_device_id)
        # schedule_cron_job(switch_pump, cron)
        set_timeout(switch_pump, operating_cycle)
