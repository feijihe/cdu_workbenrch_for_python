# from asyncio import Task
import logging
from typing import TypedDict, Literal, Optional, Any, Callable
from app.utils import set_timeout, calc_times, get_dict_value_by_path
from app.models.Emiter import emiter
from app.models.plugins.PluginManager import PluginManager
from app.models import PID

"""
{
    0: "Manual Mode",
    1: "Supply liquid temperature & Flow", # 供液温度-流量 模式
    2: "Return Liquid Temperature & Flow", # 回液温度-流量 模式
    3: "Supply liquid temperature & DiffPressure", # 供液温度-压差 模式
    4: "Return Liquid Temperature & Temperature", # 回液温度-温度 模式
}
"""

"""
流量 > ±10 时，绿灯闪烁
流量 ≤ ±10 时，绿灯常亮

温度 > ±1 时，绿灯闪烁
温度 ≤ ±1 时，绿灯常亮

压差 > ±1 时，绿灯闪烁
压差 ≤ ±1 时，绿灯常亮
"""

light_config = {
    "flow": {
        "threshold": 10,
    },
    "temp": {
        "threshold": 1,
    },
    "diff_pressure": {
        "threshold": 1,
    }
}

class Option(TypedDict):
    mode: Literal[0, 1, 2, 3, 4]  # 控制模式

class ControlMode:
    from app.models import FileStore
    def __init__(self, 
                 app,
                 plugin_manager: PluginManager,
                 pid_controllers: dict[str, PID],
                 control_mode_config: FileStore,
                 run_config: FileStore,
                 option: Option = {"mode": 0}):
        if option["mode"] not in [0, 1, 2, 3, 4]:
            raise ValueError(f"Invalid mode {option['mode']}, must be 0-4")
        self._auto_switch_auto_mode = run_config.config['MB_server_config']['AutoSwitchToAutoMode']
        
        @run_config.change()
        def run_config_change(config, old_config):
            _old_config = old_config['MB_server_config']['AutoSwitchToAutoMode']
            _new_config = config['MB_server_config']['AutoSwitchToAutoMode']
            (old_value, old_children) = _old_config.get('value'), _old_config.get('children')
            (new_value, new_children) = _new_config.get('value'), _new_config.get('children')

            if new_value != old_value and new_value:
                self._switch_auto_mode()
            if any([new_children[i].get('value') != old_children[i].get('value') for i in range(3)]):
                self._switch_auto_mode()
        
        self.app = app
        self.system_running = run_config.config['MB_server_config']['system_run']['value']
        # 通过依赖注入传入plugin_manager，而不是直接导入
        self.plugin_manager = plugin_manager
        # 通过依赖注入传入PID控制器，避免直接导入
        self.pid_controllers = pid_controllers or {}
        self.control_mode_config = control_mode_config
        self.control_config = {
            'valve': {
                "task": None,
                "config_key": "valve_params",
                "pid_name": "valve_pid",
                "pid_flag": -1,
                "plugin_name": "Valves",
                "last_value": 0,
            }, 
            'pump': {
                "task": None,
                "config_key": "pump_params",
                "pid_name": "pump_pid",
                "plugin_name": "Pumps",
                "pid_flag": 1,
                "last_value": 0,
            }, 
            'fan': {
                "task": None,
                "config_key": "fan_params",
                "pid_name": "fan_pid",
                "plugin_name": "Fans",
                "pid_flag": -1,
                "last_value": 0,
            }
        }
        self._check_light_state_task = None
        self.switching = False
        # self._stop_event = threading.Event()  # 新增事件对象
        self.logger = logging.getLogger("ControlMode")
        self.mode_handlers = {
            0: self.manual_mode,
            1: self.SLT_flow,
            2: self.RLT_flow,
            3: self.SLT_diff_pressure,
            4: self.RLT_diff_pressure
        }
        self.current_mode = 0
        self.set_current_mode(option["mode"])

        self.last_pump_duty_cycle = 0
        self.last_fan_duty_cycle = 0
        self.last_valve_duty_cycle = 0
        self._tasks = []

        @emiter.on('on_change_system_run_state')
        def on_change_system_run_state(run_state: bool):
            self.system_running = run_state
            if not run_state:
                # 系统停止时，取消所有任务
                self._cancel_task()
            else:
                self._tasks = self.mode_handlers[self.current_mode]()
        
        @emiter.on('cm_change_switching_state')
        def on_change_switching_state(switching: bool):
            self.switching = switching
        
    def set_plugin_manager(self, plugin_manager: PluginManager):
        """设置插件管理器"""
        self.plugin_manager = plugin_manager
        
    def set_pid_controllers(self, pid_controllers: dict[str, Any]):
        """设置PID控制器"""
        self.pid_controllers = pid_controllers
        
    def get_current_mode(self):
        return self.current_mode
    
    def set_current_mode(self, mode):
        if mode not in [0, 1, 2, 3, 4]:
            raise ValueError(f"Invalid mode {mode}, must be 0-4")
        if self.current_mode == mode:
            return True
        # if mode == 0:
        #     if self._check_light_state_task is not None:
        #         self._check_light_state_task.cancel()
        # else:
        #     self.check_light_state()
        self.current_mode = mode
        print(f"Switch to mode {mode}")
        try:
            # 取消当前任务
            self._cancel_task()
            self.mode_handlers[mode]()
        except Exception as e:
            self.logger.error(f"Error in mode {mode}: {e}")
            return False

        return True
    
    def _cancel_task(self):
        for cfg in self.control_config.values():
            if cfg.get('task') is not None:
                cfg['task'].cancel()
                cfg['task'] = None

    def manual_mode(self):
        emiter.emit('plugin_control_by_name', 'Fans', {
            "DutyCycle": 0
        })
        emiter.emit('plugin_control_by_name', 'Pumps', {
            "DutyCycle": 0
        })
        emiter.emit('plugin_control_by_name', 'Valves', {
            "DutyCycle": 0
        })
        if self._auto_switch_auto_mode['value']:
            self._switch_auto_mode()
        pass

    def _switch_auto_mode(self, mode = 1):
        # delay = self._auto_switch_auto_mode.get('delay', 60)
        times_config = self._auto_switch_auto_mode.get('children', [])
        timeout_interval = calc_times(times_config[0].get('value', 0), times_config[1].get('value', 0), times_config[2].get('value', 0))
        def __switch_auto_mode():
            if self._auto_switch_auto_mode.get('value'):
                emiter.emit('change_control_mode', mode)
        set_timeout(__switch_auto_mode, timeout_interval)
    
    def SLT_flow(self):
        self._seek_flow()
        self._seek_supply_liquid_temperature()
        pass

    def RLT_flow(self):
        self._seek_flow()
        self._seek_return_liquid_temperature()
        pass

    def SLT_diff_pressure(self):
        self._seek_diff_pressure()
        self._seek_supply_liquid_temperature()
        pass

    def RLT_diff_pressure(self):
        self._seek_diff_pressure()
        self._seek_return_liquid_temperature()
        pass

    def _seek_supply_liquid_temperature(self):
        def get_target_supply_temp():
            return get_dict_value_by_path(self.control_mode_config.config, 'supply_temp_params.target_value', )
        self._seek_temp(self._get_current_SLT, get_target_supply_temp)
    
    def _seek_return_liquid_temperature(self):
        def get_target_return_temp():
            return get_dict_value_by_path(self.control_mode_config.config, 'return_temp_params.target_value')
        self._seek_temp(self._get_current_RLT, get_target_return_temp)

    def _seek_temp(self, get_current_temp: Callable, get_target_value: Callable):
        self._seek_by_sensor(self.control_config['fan'], 'fan_id', get_current_temp, get_target_value)

    def _seek_flow(self):
        self._seek_flow_or_diff_pressure(self._get_current_flow, 'flow_params.target_value.value')

    def _seek_diff_pressure(self):
        self._seek_flow_or_diff_pressure(self._get_current_diff_pressure, 'diff_pressure_params.target_value.value')

    def _seek_flow_or_diff_pressure(self, get_current_value: Callable, target_value_key: str):
        pump_config = self.control_config['pump']
        valve_config = self.control_config['valve']

        pump_min_duty = get_dict_value_by_path(self.control_mode_config.config, 'pump_params.min.value')
        emiter.emit('plugin_control_by_name', 'Pumps', {
            "DutyCycle": pump_min_duty
        }, get_run_pump_id())
        pump_config['last_value'] = pump_min_duty
        
        def _flow():
            flow_task = None
            if self.system_running and not self.switching:
                target_value = get_dict_value_by_path(self.control_mode_config.config, target_value_key)
                current_value = get_current_value()
                if target_value >= current_value:
                    """
                    调水泵
                    """
                    dt = self._seek(pump_config, 'pump_pid', current_value, target_value)
                    flow_task = set_timeout(_flow, dt)
                    pump_config['task'] = flow_task
                else: 
                    """
                    调比例阀
                    """
                    dt = self._seek(valve_config, 'valve_pid', current_value, target_value)
                    flow_task = set_timeout(_flow, dt)
                    valve_config['task'] = flow_task

            return flow_task
        set_timeout(_flow, 2)
    
    def _seek_by_sensor(self, config: dict, pid_name: str, get_current_value: Callable, get_target_value: Optional[Callable] = None):
        task = config.get('task', None)
        if task is not None:
            task.cancel()

        def _seek_task():
            if self.system_running and not self.switching:
                current_value = get_current_value()
                target_value = get_target_value() if get_target_value else None
                dt = self._seek(config, pid_name, current_value, target_value)
                _task = set_timeout(_seek_task, dt)
                config['task'] = _task
        set_timeout(_seek_task, 0)

    def _seek(self, config, pid_name: str, current_value: float, target_value):
        pid_obj = self.pid_controllers.get(pid_name)
        plugin_name = config.get('plugin_name', '')
        if pid_obj is None:
            print(f"pid_obj is None, plugin_name: {plugin_name}")
            return -1
        duty_cycle = pid_obj.calculate(current_value, config['last_value'], config['pid_flag'], target_value)
        emiter.emit('plugin_control_by_name', plugin_name, {
            "DutyCycle": duty_cycle
        }, get_run_pump_id() if plugin_name == 'Pumps' else None)

        config['last_value'] = duty_cycle
        return pid_obj.dt

    # 获取当前供液温度
    def _get_current_SLT(self):
        return self._get_current_temperature('T3')
    
    # 获取当前回液温度
    def _get_current_RLT(self):
        return self._get_current_temperature('T1')
    
    def _get_current_temperature(self, sensor_name: str):
        temp_plugin = self.plugin_manager.get_plugin_by_name('Temperatures')
        if temp_plugin is None:
            return 0
        sensor = temp_plugin.get_sensor_by_name(sensor_name)
        if sensor is None:
            return 0
        current_temp = sensor.get_cdu_data()["value"]
        return current_temp

    def _get_current_flow(self):
        flow_plugin = self.plugin_manager.get_plugin_by_name("Flows")
        if flow_plugin is None:
            return 0
        sensor = flow_plugin.get_sensor_by_name('F1')
        if sensor is None:
            return 0
        current_flow = sensor.get_cdu_data()["value"]
        return current_flow
    
    def _get_current_diff_pressure(self):
        pressure_plugin = self.plugin_manager.get_plugin_by_name("Pressures")
        if pressure_plugin is None:
            return 0
        P1 = pressure_plugin.get_sensor_by_name('P1')
        if P1 is None:
            return 0
        P5 = pressure_plugin.get_sensor_by_name('P5')
        if P5 is None:
            return 0
        P3 = pressure_plugin.get_sensor_by_name('P3')
        if P3 is None:
            return 0
        P_sensor = P3 if P5.is_error else P5
            
        P_value = P_sensor.get_cdu_data()["value"]
        P1_value = P1.get_cdu_data()["value"]
        current_diff_pressure = P_value - P1_value
        return current_diff_pressure

    def _get_dew_point_temp(self):
        from app import alarm_config

        dew_point_temp = alarm_config.config['single']['T4-DewPoint'][0]['value']
        pht_plugin = self.plugin_manager.get_plugin_by_name('PHTs')
        if pht_plugin is None:
            return 0
        sensor = pht_plugin.get_sensor_by_name('PHT1')
        if sensor is None:
            return 0
        dew_point = sensor.get_cdu_data()["DewPoint"]
        
        return dew_point_temp + dew_point

def get_run_pump_id():
    from app import run_config

    mbs_cfg = run_config.config['MB_server_config']
    is_hot_mode = mbs_cfg["HotBackupMode"]['value']
    if is_hot_mode:
        return None
    
    run_pump_id = mbs_cfg["RunPump"]['value']

    return f'Pump{run_pump_id}'
