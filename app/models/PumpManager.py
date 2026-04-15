import asyncio
from app.models.Sensor import Sensor
from typing import Literal
from app.utils import get_next_item_in_list, set_interval_fn

BackupMode = Literal[0, 1]

"""
水泵管理类

一泵一用一备
自动轮询
故障自动切换

0: 冷备
1: 热备
"""

class PumpManager():
    def __init__(self, times: int):
        self.mode = 0
        self.pumps: list[Sensor] = []
        self.polling_times = 0
        self.polling_task: asyncio.Task[None] | None = None
        self.switching: bool = False
        self.last_run_pump = None
        self.change_polling_times(times)
        # self.current_run_pump: str | None = None
    
    def init_pumps(self, pumps: list[Sensor]):
        self.pumps = pumps
        self.init_polling_task()

    def change_mode(self, mode):
        mode = int(mode)
        if self.mode == mode:
            return
        self.mode = mode
        self.init_polling_task()
    
    def _clost_other_pump(self):
        current_pump = self.get_run_pump()
        if current_pump is None:
            return
        for pump in self.pumps:
            if pump is current_pump:
                continue
            print('close', pump.name)
            pump.close()

    def init_polling_task(self):
        if self.mode == 1:
            # 热备，关闭自动轮询
            self._close_polling_task()
        else:
            from app import system_state, run_config
            
            if not system_state.state and run_config.config['MB_server_config']['control_mode']['value'] == 0:
                self._close_polling_task()
                return
            # 冷备，开启自动轮询
            self._start_polling_task()
    
    def change_polling_times(self, times: int):
        if times < 120:
            print(f'自动轮询时间间隔不能小于120秒，当前值为{times}')
            times = 120
        self.polling_times = times
        if self.mode == 0:
            self._restart_polling_task()

    def get_run_pump(self):
        if self.mode == 1:
            return None
        from app import run_config

        run_pump_value: int = run_config.config['MB_server_config']['RunPump']['value']
        try:
            run_pump = self.pumps[run_pump_value - 1]
            if run_pump.is_error:
                # 运行泵故障，切换到下一个  
                run_pump = self._get_next_valid_pump(run_pump)
                if run_pump is None:
                    # 所有水泵故障，切换到第一个
                    return self.pumps[0]
                new_run_pump_value = self.pumps.index(run_pump) + 1
                if new_run_pump_value != run_pump_value:
                    run_config.config['MB_server_config']['RunPump']['value'] = new_run_pump_value
                    run_config.save_config()
            if not self.last_run_pump is run_pump:
                if self.last_run_pump is not None:
                    self.last_run_pump.open(0)
                self.last_run_pump = run_pump
            return run_pump
        except IndexError:
            return self.pumps[0]

    def get_run_pump_duty(self):
        run_pump = self.get_run_pump()
        if run_pump is None:
            return self.pumps[0].get_value('DutyCycle')
        return run_pump.get_value('DutyCycle')

    def set_duty(self, duty: int):
        if self.switching:
            return
        if self.mode == 0:
            current_pump = self.get_run_pump()
           
            if current_pump is None:
                return
            current_pump.open(duty)
        else:
            # 热备, 开启所有水泵
            for pump in self.pumps:
                pump.open(duty)
    
    async def _polling(self, step = 10):
        current_pump = self.get_run_pump()
        if current_pump is None:
            return
        next_pump = self._get_next_valid_pump(current_pump)
        if next_pump is None:
            return
        target_duty = current_pump.get_value('DutyCycle')
        start_duty = next_pump.get_value('DutyCycle')
        end_duty = target_duty
        if self.switching:
            return
        self.switching = True
        while start_duty != target_duty or end_duty != 0:
            end_duty = 0 if start_duty == target_duty else max(0, end_duty - step)
            start_duty = min(target_duty, start_duty + step * 2)
            next_pump.open(start_duty)
            current_pump.open(end_duty)
            await asyncio.sleep(1)
        from app import run_config
        run_config.config['MB_server_config']['RunPump']['value'] = self.pumps.index(next_pump) + 1
        run_config.save_config()
        self.switching = False

    def _restart_polling_task(self):
        if self.polling_task:
            self._close_polling_task()
        self._start_polling_task()

    def _start_polling_task(self):
        if self.mode == 1 or not self.pumps:
            return
        
        from app import system_state
        if not system_state.state:
            return
        
        if self.polling_task:
            self._close_polling_task()
        self._clost_other_pump()
        self.polling_task = set_interval_fn(self._polling, self.polling_times)

    def _close_polling_task(self):
        if self.polling_task:
            self.polling_task.cancel()
            self.polling_task = None

    def _get_next_valid_pump(self, current_pump: Sensor):
        """获取下一个可用的传感器ID"""
        next_pump = get_next_item_in_list(self.pumps, current_pump)
        if next_pump is None:
            return None
        
        while next_pump.is_error: # type: ignore
            next_pump = get_next_item_in_list(self.pumps, next_pump)
            if next_pump is current_pump:
                # 所有传感器都错误，无法切换  
                print(f'所有传感器故障，无法切换')
                return None
        return next_pump