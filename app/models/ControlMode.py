# from asyncio import Task
import logging
from typing import Literal, Callable
from app.utils import set_timeout, set_interval_fn, calc_times, get_dict_value_by_path
from app.models.Emiter import emiter
from app.models.plugins.PluginManager import PluginManager
from app.models import PID, PumpManager

"""
{
    0: "Manual Mode",
    1: "Supply liquid temperature & Flow", # 供液温度-流量 模式
    2: "Return Liquid Temperature & Flow", # 回液温度-流量 模式
    3: "Supply liquid temperature & DiffPressure", # 供液温度-压差 模式
    4: "Return Liquid Temperature & Temperature", # 回液温度-压差 模式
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

valve_min_duty = 8

Mode = Literal[0, 1, 2, 3, 4]  # 控制模式

class ControlMode:
    from app.models import FileStore
    def __init__(self,
                 plugin_manager: PluginManager,
                 pid_controllers: dict[str, PID],
                 pump_manager: PumpManager,
                 params_config: FileStore,
                 run_config: FileStore,
                 option = {"mode": 0}):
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
        self.pump_manager = pump_manager
        self.pid_controllers = pid_controllers
        self.params_config = params_config
        self.control_config = {
            'valve': {
                "task": None,
                "pid_flag": -1,
                "plugin_name": "Valves",
                "config_key": "valve_params",
                "last_value": 0,
                "sensor_error_trigger": self._error_mode_for_valve
            }, 
            'pump': {
                "task": None,
                "plugin_name": "Pumps",
                "pid_flag": 1,
                "config_key": "pump_params",
                "last_value": 0,
                "sensor_error_trigger": self._error_mode_for_pump
            }, 
        }
        self._check_light_state_task = None
        # self._stop_event = threading.Event()  # 新增事件对象
        self.logger = logging.getLogger("ControlMode")
        self.mode_handlers: dict[Mode, Callable[[], None]] = {
            0: self.manual_mode,
            1: self.SLT_flow,
            2: self.RLT_flow,
            3: self.SLT_diff_pressure,
            4: self.RLT_diff_pressure,
        }
        self.current_mode: Mode | None = None
        self.set_current_mode(option["mode"])

        @emiter.on('on_change_system_run_state')
        def on_change_system_run_state(run_state: bool):
            self.system_running = run_state
            if not run_state:
                self.reset_state()
                # 系统停止时，取消所有任务
                self._cancel_task()
                self.reset_state()
            else:
                if self.current_mode is not None:
                    self.mode_handlers[self.current_mode]()
            self.pump_manager.init_polling_task()
    def set_plugin_manager(self, plugin_manager: PluginManager):
        """设置插件管理器"""
        self.plugin_manager = plugin_manager
        
    def set_pid_controllers(self, pid_controllers: dict[str, PID]):
        """设置PID控制器"""
        self.pid_controllers = pid_controllers
        
    def get_current_mode(self):
        return self.current_mode
    
    def set_current_mode(self, mode: Mode):
        if mode not in self.mode_handlers.keys():
            raise ValueError(f"Invalid mode {mode}, must be {self.mode_handlers.keys()}")
        if self.current_mode == mode:
            return True
        if mode == 0:
            self.reset_state()
            if self._check_light_state_task is not None:
                self._check_light_state_task.cancel()
        else:
            self.check_light_state()
        # 自动模式切换不初始化轮询任务
        if not self.current_mode != 0 and mode != 0:
            self.pump_manager.init_polling_task()
        self.current_mode = mode
        print(f"Switch to mode {mode}")
        try:
            # 取消当前任务
            self._cancel_task()
            self.mode_handlers[mode]()
        except Exception as e:
            self.logger.error(f"Error in mode {mode}: {e}")
            print(f"Error in mode {mode}: {e}")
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
    
    def _error_mode_for_pump(self):
        """
        错误模式 水泵切换到最大转速
        """
        pump_max_duty = get_dict_value_by_path(self.params_config.config, 'pump_params.max.value')
        emiter.emit('plugin_control_by_name', 'Pumps', {
            "DutyCycle": pump_max_duty
        })

    def _error_mode_for_valve(self):
        """
        错误模式 二通阀全开
        """
        emiter.emit('plugin_control_by_name', 'Valves', {
            "DutyCycle": 100
        })

    def _switch_auto_mode(self, mode = 1):
        times_config = self._auto_switch_auto_mode.get('children', [])
        timeout_interval = calc_times(times_config[0].get('value', 0), times_config[1].get('value', 0), times_config[2].get('value', 0))
        def __switch_auto_mode():
            if self._auto_switch_auto_mode.get('value'):
                emiter.emit('change_control_mode', mode)
        set_timeout(__switch_auto_mode, timeout_interval)
    
    def _open_valve(self, opening: float | None = None):
        if opening == None:
            opening: float = self.params_config.config['valve_params']['target_value']['value']
        valve_sensor = self.plugin_manager.get_sensor('Valves', 'Valve1')
        if valve_sensor is not None:
            valve_sensor.open(opening)

    def flow_valve(self, mode: Mode = 1):
        self._open_valve()
        self._seek_flow(mode)

    def diff_pressure_valve(self, mode: Mode = 2):
        self._open_valve()
        self._seek_diff_pressure(mode)
    
    def manual_mode(self, mode = 0):
        emiter.emit('plugin_control_by_name', 'Valves', {
            "DutyCycle": 100
        })
        for pump in self.pump_manager.pumps:
            pump.close()
        
        if self._auto_switch_auto_mode['value']:
            self._switch_auto_mode()
    
    def SLT_flow(self, mode: Mode = 1):
        self._seek_flow(mode)
        self._seek_supply_liquid_temperature(mode)

    def RLT_flow(self, mode: Mode = 2):
        self._seek_flow(mode)
        self._seek_return_liquid_temperature(mode)

    def SLT_diff_pressure(self, mode: Mode = 3):
        self._seek_diff_pressure(mode)
        self._seek_supply_liquid_temperature(mode)

    def RLT_diff_pressure(self, mode: Mode = 4):
        self._seek_diff_pressure(mode)
        self._seek_return_liquid_temperature(mode)

    def _seek_supply_liquid_temperature(self, mode: Mode):
        sensitivity_value = self._get_sensitivity_value('supply_temp_params')
        get_target_supply_temp = self._create_get_safe_target_temp('supply_temp_params')
        
        self._seek_temp(self._get_current_SLT, get_target_supply_temp, mode, sensitivity_value)
    
    def _seek_return_liquid_temperature(self, mode: Mode):
        sensitivity_value = self._get_sensitivity_value('return_temp_params')
        get_target_return_temp = self._create_get_safe_target_temp('return_temp_params')
        
        self._seek_temp(self._get_current_RLT, get_target_return_temp, mode, sensitivity_value)

    def _seek_temp(self, get_current_temp: Callable[[], tuple[bool, float]], get_target_value: Callable[[], float], mode: Mode, sensitivity_value: float = 0):
        pid_key = get_dict_value_by_path(self.params_config.config, 'valve_params.pid_config.pid_key')
        self._seek_by_sensor(mode, self.control_config['valve'], pid_key, get_current_temp, get_target_value, sensitivity_value)

    def _seek_flow(self, mode: Mode):
        sensitivity_value = self._get_sensitivity_value('flow_params')
        pid_key = get_dict_value_by_path(self.params_config.config, 'flow_params.pid_config.pid_key')
        def get_target_flow():
            return get_dict_value_by_path(self.params_config.config, 'flow_params.target_value.value')
        self._seek_by_sensor(mode, self.control_config['pump'], pid_key, self._get_current_flow, get_target_flow, sensitivity_value)

    def _seek_diff_pressure(self, mode: Mode):
        sensitivity_value = self._get_sensitivity_value('diff_pressure_params')
        pid_key = get_dict_value_by_path(self.params_config.config, 'diff_pressure_params.pid_config.pid_key')
        def get_target_DP():
            return get_dict_value_by_path(self.params_config.config, 'diff_pressure_params.target_value.value')
        self._seek_by_sensor(mode, self.control_config['pump'], pid_key, self._get_current_diff_pressure, get_target_DP, sensitivity_value)
    
    def _seek_by_sensor(self, mode, config: dict, pid_name: str, get_current_value: Callable[[], tuple[bool, float]], get_target_value: Callable, sensitivity_value: float = 0):
        task = config.get('task', None)
        if task is not None:
            task.cancel()

        pid_obj = self.pid_controllers.get(pid_name)
        plugin_name = config.get('plugin_name', '')
        if pid_obj is None:
            print(f"pid_obj is None, plugin_name: {plugin_name}")
            return -1
        if plugin_name == 'Pumps':
            current_pump_duty = self.pump_manager.get_run_pump_duty()
            config['last_value'] = current_pump_duty
        else:
            _, current_valve_duty = self._get_sensor_value(plugin_name, 'Valve1', 'DutyCycle')
            config['last_value'] = current_valve_duty
        def _seek_task():
            if self.is_can_control(mode):
                # 当水泵切换中时，不控制水泵
                if plugin_name == 'Pumps' and self.pump_manager.switching:
                    set_timeout(_seek_task, 1)
                    return
                has_error, current_value = get_current_value()
                if has_error:
                    config['sensor_error_trigger']()
                    set_timeout(_seek_task, 1)
                    return
                target_value = get_target_value() if get_target_value else None
                dt = self._seek(config, pid_obj, current_value, target_value, sensitivity_value)
                _task = set_timeout(_seek_task, dt)
                config['task'] = _task
        set_timeout(_seek_task, 0)

    def _seek(self, config, pid_obj: PID, current_value: float, target_value, sensitivity_value: float = 0):
        if sensitivity_value > 0 and abs(target_value - current_value) < sensitivity_value:
            return pid_obj.dt
        plugin_name = config.get('plugin_name', '')
        config_key = config.get('config_key', '')
        flag = current_value > target_value
        duty_cycle = pid_obj.calculate(current_value, config['last_value'], config['pid_flag'], target_value)
        _duty_cycle = self._calculate_duty_cycle(duty_cycle, config_key, flag)
        if plugin_name == 'Pumps':
            self.pump_manager.set_duty(_duty_cycle)
        else:
            plugin = self.plugin_manager.get_plugin_by_name(plugin_name)
            if plugin is None:
                print(f'plugin name "{plugin_name}" is not exit.')
            else:
                plugin.set_sensor_value({
                    "DutyCycle": _duty_cycle
                })
        if plugin_name == 'Valves':
            _, current_duty = self._get_sensor_value('Valves', 'Valve1', 'Opening')
            config['last_value'] = current_duty if abs(current_duty - _duty_cycle) > valve_min_duty and _duty_cycle != 0 else _duty_cycle
        else:
            config['last_value'] = _duty_cycle
        return pid_obj.dt

    def _get_current_SLT(self):
        """获取当前二次侧供液温度"""
        return self._get_current_temperature('T4')
    
    def _get_current_RLT(self):
        """获取当前二次侧回液温度"""
        return self._get_current_temperature('T3')

    def _get_current_temperature(self, sensor_name: str):
        return self._get_sensor_value('Temperatures', sensor_name)
    
    def _get_current_flow(self):
        return self._get_sensor_value('Flows', 'F2')
    
    def _get_current_diff_pressure(self) -> tuple[bool, float]:
        p1_error, pressure1 = self._get_sensor_value('Pressures', 'P4')
        p2_error, pressure2 = self._get_sensor_value('Pressures', 'P3')
        if p1_error or p2_error:
            return True, 0
        return False, pressure1 - pressure2

    def _get_dew_point_temp(self):
        pht_plugin = self.plugin_manager.get_plugin_by_name('PHTs')
        if pht_plugin is None:
            return None
        sensor = pht_plugin.get_sensor_by_name('PHT1')
        if sensor is None or sensor.is_error:
            return None
        
        return sensor.formula_value.get('DewPoint', 0)

    def _calculate_duty_cycle(self, duty_cycle, config_key, flag=True):
        params = self.params_config.config.get(config_key)
        if params is None:
            return duty_cycle
        min_value = params.get("min", {}).get('value', 0)
        max_value = params.get("max", {}).get('value', 100)
        if config_key == 'valve_params' and duty_cycle > 0 and duty_cycle < valve_min_duty:
            duty_cycle = valve_min_duty if flag else 0
        return min(max(duty_cycle, min_value), max_value)
    
    def _get_sensor_value(self, plugin_name, sensor_name, key = 'value') -> tuple[bool, float]:
        sensor = self.plugin_manager.get_sensor(plugin_name, sensor_name)
        if sensor is None:
            print(f'get sensor value error, plugin_name: {plugin_name}, sensor_name: {sensor_name}')
            return True, 0
        if sensor.state >= 4:
            print(f'sensor error state, plugin_name: {plugin_name}, sensor_name: {sensor_name}, state: {sensor.state}')
            return True, 0

        return False, sensor.formula_value.get(key, 0)

    def check_light_state(self):
        from app import light_manager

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
            if self.current_mode is None:
                return
            if self.current_mode == 0:
                light_manager.close()
                return
            if self.system_running:
                current_flow = self._get_current_flow()
                current_diff_pressure = self._get_current_diff_pressure()
                current_temp = self._get_current_SLT()
                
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
                light_manager.change_state(state, 'g')
        
        self._check_light_state_task = set_interval_fn(_check_light_state, 2)

    def _create_get_filtering_vlaue(self, get_value: Callable[[], float], filter_count: int = 5):
        data: list[float] = []
        def _get_filtering_value():
            value = get_value()
            data.append(value)
            if len(data) < filter_count:
                return value
            else:
                res = sum(data) / filter_count
                _ = data.pop(0)
                return res
        return _get_filtering_value

    def _get_sensitivity_value(self, key: str):
        sensitivity_key = f'{key}.sensitivity.value'
        return get_dict_value_by_path(self.params_config.config, sensitivity_key)

    def _create_get_safe_target_temp(self, key: str) -> Callable[[], float]:
        def get_safe_target_temp():
            return_temp = get_dict_value_by_path(self.params_config.config, f'{key}.target_value.value') or 0
            dew_point_temp = self._get_dew_point_temp()
            safe_value = get_dict_value_by_path(self.params_config.config, f'{key}.dewPoint.value') or 0
            if dew_point_temp is None:
                _dew_point_temp = get_dict_value_by_path(self.params_config.config, 'supply_temp_params.tempDewPoint.value')
                dew_point_temp = _dew_point_temp or 0
            return max(return_temp, dew_point_temp + safe_value)
    
        return get_safe_target_temp
