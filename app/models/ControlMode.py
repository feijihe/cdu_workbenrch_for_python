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
    1: "Flow & Valve",
    2: "DiffPressure & Valve",
    3: "Flow & Temperature",
    4: "DiffPressure & Temperature"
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
                 plugin_manager: PluginManager,
                 pid_controllers: dict[str, PID],
                 params_config: FileStore,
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
        
        self.system_running = run_config.config['MB_server_config']['system_run']['value']
        # 通过依赖注入传入plugin_manager，而不是直接导入
        self.plugin_manager = plugin_manager
        # 通过依赖注入传入PID控制器，避免直接导入
        self.pid_controllers = pid_controllers
        self.params_config = params_config
        self._pause_pid = False
        self.control_config = {
            'valve': {
                "task": None,
                "pid_flag": -1,
                "plugin_name": "Valves",
                "last_value": 0,
            }, 
            'pump': {
                "task": None,
                "plugin_name": "Pumps",
                "pid_flag": 1,
                "last_value": 0,
            }, 
        }
        self._check_light_state_task = None
        # self._stop_event = threading.Event()  # 新增事件对象
        self.logger = logging.getLogger("ControlMode")
        self.mode_handlers = {
            0: self.manual_mode,
            1: self.flow_valve,
            2: self.diff_pressure_valve,
            3: self.flow_temp,
            4: self.diff_pressure_temp
        }
        self.current_mode = None
        self.set_current_mode(option["mode"])

        self.last_pump_duty_cycle = 0
        self.last_valve_duty_cycle = 100

        @emiter.on('on_change_system_run_state')
        def on_change_system_run_state(run_state: bool):
            self.system_running = run_state
            if not run_state:
                # 系统停止时，取消所有任务
                self._cancel_task()
                self.reset_state()
            else:
                if self.current_mode is not None:
                    self.mode_handlers[self.current_mode](self.current_mode)
        
        @emiter.on('change_pause_pid')
        def change_pause_pid(value: bool):
            self._pause_pid = value
        
    def set_plugin_manager(self, plugin_manager: PluginManager):
        """设置插件管理器"""
        self.plugin_manager = plugin_manager
        
    def set_pid_controllers(self, pid_controllers: dict[str, Any]):
        """设置PID控制器"""
        self.pid_controllers = pid_controllers
        
    def get_current_mode(self):
        return self.current_mode
    
    def set_current_mode(self, mode):
        if mode not in self.mode_handlers.keys():
            raise ValueError(f"Invalid mode {mode}, must be {self.mode_handlers.keys()}")
        if self.current_mode == mode:
            return True
        if mode == 0:
            if self._check_light_state_task is not None:
                self._check_light_state_task.cancel()
        else:
            self.check_light_state()
        self.current_mode = mode
        print(f"Switch to mode {mode}")
        try:
            # 取消当前任务
            self._cancel_task()
            self.mode_handlers[mode](mode)
        except Exception as e:
            self.logger.error(f"Error in mode {mode}: {e}")
            return False

        return True
    
    def _cancel_task(self):
        for cfg in self.control_config.values():
            if cfg.get('task') is not None:
                cfg['task'].cancel()
                cfg['task'] = None
    
    def reset_state(self):
        for pid in self.pid_controllers.values():
            pid.reset()
        for cfg in self.control_config.values():
            cfg['last_value'] = 0
    
    def is_can_control(self, mode):
        return self.system_running and self.current_mode == mode
    
    def manual_mode(self, mode = 0):
        if not self.is_can_control(mode):
            return
        if self._auto_switch_auto_mode['value']:
            self._switch_auto_mode()

    def _switch_auto_mode(self, mode = 1):
        # delay = self._auto_switch_auto_mode.get('delay', 60)
        times_config = self._auto_switch_auto_mode.get('children', [])
        timeout_interval = calc_times(times_config[0].get('value', 0), times_config[1].get('value', 0), times_config[2].get('value', 0))
        if timeout_interval <= 0:
            return
        def __switch_auto_mode():
            if self._auto_switch_auto_mode.get('value'):
                emiter.emit('change_control_mode', mode)
        set_timeout(__switch_auto_mode, timeout_interval)

    def flow_valve(self, mode = 1):
        valve_duty = self.params_config.config['valve_params']['target_value']['value']
        emiter.emit('plugin_control_by_name', 'Valves', {
            "DutyCycle": int(valve_duty)
        })
        self._seek_flow(mode)

    def diff_pressure_valve(self, mode = 2):
        valve_duty = self.params_config.config['valve_params']['target_value']['value']
        emiter.emit('plugin_control_by_name', 'Valves', {
            "DutyCycle": int(valve_duty)
        })
        self._seek_diff_pressure(mode)
    
    def flow_temp(self, mode = 3):
        self._seek_flow(mode)
        self._seek_temp(mode)

    def diff_pressure_temp(self, mode = 4):
        self._seek_temp(mode)
        self._seek_diff_pressure(mode)
    
    def _seek_temp(self, mode):
        pid_key = get_dict_value_by_path(self.params_config.config, 'temp_params.pid_config.pid_key')
        def get_target_temp():
            return get_dict_value_by_path(self.params_config.config, 'temp_params.target_value.value')
        self._seek_by_sensor(mode, self.control_config['valve'], pid_key, self._get_current_temperature, get_target_temp)

    def _seek_flow(self, mode):
        pid_key = get_dict_value_by_path(self.params_config.config, 'flow_params.pid_config.pid_key')
        def get_target_flow():
            return get_dict_value_by_path(self.params_config.config, 'flow_params.target_value.value')
        self._seek_by_sensor(mode, self.control_config['pump'], pid_key, self._get_current_flow, get_target_flow)

    def _seek_diff_pressure(self, mode):
        pid_key = get_dict_value_by_path(self.params_config.config, 'diff_pressure_params.pid_config.pid_key')
        def get_target_DP():
            return get_dict_value_by_path(self.params_config.config, 'diff_pressure_params.target_value.value')
        self._seek_by_sensor(mode, self.control_config['pump'], pid_key, self._get_current_diff_pressure, get_target_DP)
    
    def _seek_by_sensor(self, mode, config: dict, pid_name: str, get_current_value: Callable, get_target_value: Optional[Callable] = None):
        task = config.get('task', None)
        if task is not None:
            task.cancel()
            config['task'] = None
        pid_obj = self.pid_controllers.get(pid_name)
        plugin_name = config.get('plugin_name', '')
        if pid_obj is None:
            print(f"pid_obj is None, plugin_name: {plugin_name}")
            return -1
        def _seek_task():
            if self.is_can_control(mode):
                if self._pause_pid:
                    _task = set_timeout(_seek_task, 1)
                    return
                sensor_id = get_run_pump_id() if plugin_name == 'Pumps' else None
                current_value = get_current_value()
                target_value = get_target_value() if get_target_value else None
                dt = self._seek(config, pid_obj, sensor_id, current_value, target_value)
                _task = set_timeout(_seek_task, dt)
                config['task'] = _task
        task = set_timeout(_seek_task, 0)

    def _seek(self, config, pid_obj: PID, sensor_id: str | None, current_value: float, target_value):
        plugin_name = config.get('plugin_name', '')
        duty_cycle = pid_obj.calculate(current_value, config['last_value'], config['pid_flag'], target_value)
        emiter.emit('plugin_control_by_name', plugin_name, {
            "DutyCycle": duty_cycle
        }, sensor_id, False, True)

        config['last_value'] = duty_cycle
        return pid_obj.dt

    def _get_current_flow(self):
        flow_plugin = self.plugin_manager.get_plugin_by_name("Flows")
        if flow_plugin is None:
            return 0
        sensor = flow_plugin.get_sensor_by_name('F2')
        if sensor is None:
            return 0
        current_flow = sensor.get_cdu_data()["value"]
        return current_flow
    
    def _get_current_diff_pressure(self):
        pressure_plugin = self.plugin_manager.get_plugin_by_name("Pressures")
        if pressure_plugin is None:
            return 0
        P3 = pressure_plugin.get_sensor_by_name('P3')
        if P3 is None:
            return 0
        P4 = pressure_plugin.get_sensor_by_name('P4')
        if P4 is None:
            return 0
        P3_value = P3.get_cdu_data()["value"]
        P4_value = P4.get_cdu_data()["value"]
        current_diff_pressure = P4_value - P3_value
        return current_diff_pressure

    def _get_current_temperature(self):
        temperature_plugin = self.plugin_manager.get_plugin_by_name('Temperatures')
        if temperature_plugin is None:
            return 0
        sensor = temperature_plugin.get_sensor_by_name('T4')
        if sensor is None:
            return 0
        current_temperature = sensor.get_cdu_data()["value"]
        return current_temperature

    def _get_target_temp(self):
        _target_temp = get_dict_value_by_path(self.params_config.config, 'target_temp.value')
        dew_point_temp = self._get_dew_point_temp()
        target_temp = max(dew_point_temp, _target_temp)
        return target_temp
    
    def check_light_state(self):
        if self._check_light_state_task is not None:
            self._check_light_state_task.cancel()
        flow_pid = self.pid_controllers.get('flow_pid')
        temp_pid = self.pid_controllers.get('temp_pid')
        pressure_pid = self.pid_controllers.get('pressure_pid')
        if flow_pid is None or temp_pid is None or pressure_pid is None:
            return

        mode_types = {
            1: ['flow'],
            2: ['diff_pressure'],
            3: ['flow', 'temp'],
            4: ['diff_pressure', 'temp']
        }

        def light_control(type, current_value, target_value):
            threshold = light_config.get(type, {}).get('threshold', 0)
            if abs(current_value - target_value) > threshold:
                return -1
            else:
                return 1

        def _check_light_state():
            if self.current_mode == 0 or self.current_mode is None:
                emiter.emit('change_light_state', None, 0)
                return
            if self.system_running:
                current_flow = self._get_current_flow()
                current_diff_pressure = self._get_current_diff_pressure()
                current_temp = self._get_current_temperature()
                
                state = 1
                for type in mode_types[self.current_mode]:
                    if type == 'flow':
                        current_value = current_flow
                        target_value = flow_pid.target_value
                    elif type == 'diff_pressure':
                        current_value = current_diff_pressure
                        target_value = pressure_pid.target_value
                    elif type == 'temp':
                        current_value = current_temp
                        target_value = temp_pid.target_value
                    else:
                        raise ValueError(f"Unknown sensor type: {type}")
                    light_state = light_control(type, current_value, target_value)
                    if light_state == -1:
                        state = -1
                emiter.emit('change_light_state', 'g', state)

            self._check_light_state_task = set_timeout(_check_light_state, 2)
        
        self._check_light_state_task = set_timeout(_check_light_state, 2)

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
