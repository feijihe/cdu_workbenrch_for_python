from asyncio import Task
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
        
        # @run_config.change()
        # def run_config_change(config, old_config):
        #     _old_config = old_config['MB_server_config']['AutoSwitchToAutoMode']
        #     _new_config = config['MB_server_config']['AutoSwitchToAutoMode']
        #     (old_value, old_children) = _old_config.get('value'), _old_config.get('children')
        #     (new_value, new_children) = _new_config.get('value'), _new_config.get('children')

        #     if new_value != old_value and new_value:
        #         self._switch_auto_mode()
        #     if any([new_children[i].get('value') != old_children[i].get('value') for i in range(3)]):
        #         self._switch_auto_mode()
        
        self.app = app
        self.system_running = run_config.config['MB_server_config']['system_run']['value']
        # 通过依赖注入传入plugin_manager，而不是直接导入
        self.plugin_manager = plugin_manager
        # 通过依赖注入传入PID控制器，避免直接导入
        self.pid_controllers = pid_controllers or {}
        self.control_mode_config = control_mode_config
        self._task_dict: dict[str, Optional[Task]] = {"valve": None, "pump": None, "fan": None}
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
        for key, task in self._task_dict.items():
            if task is not None:
                task.cancel()
                self._task_dict[key] = None

    def manual_mode(self):
        # if self._auto_switch_auto_mode['value']:
        #     self._switch_auto_mode()
        pass

    # def _switch_auto_mode(self, mode = 1):
    #     # delay = self._auto_switch_auto_mode.get('delay', 60)
    #     times_config = self._auto_switch_auto_mode.get('children', [])
    #     timeout_interval = calc_times(times_config[0].get('value', 0), times_config[1].get('value', 0), times_config[2].get('value', 0))
    #     def __switch_auto_mode():
    #         if self._auto_switch_auto_mode.get('value'):
    #             emiter.emit('change_control_mode', mode)
    #     set_timeout(__switch_auto_mode, timeout_interval)
    
    def SLT_flow(self):
        self._seek_flow()
        self._seek_supply_liquid_temperature()
        pass

    def RLT_flow(self):
        self._seek_flow()
        self._seek_return_liquid_temperature()
        pass

    def SLT_diff_pressure(self):
        # self._seek_diff_pressure()
        self._seek_supply_liquid_temperature()
        pass

    def RLT_diff_pressure(self):
        # self._seek_diff_pressure()
        self._seek_return_liquid_temperature()
        pass

    def _seek_supply_liquid_temperature(self):
        self._seek_temp(self._get_current_SLT, "supply_temp_pid")
    
    def _seek_return_liquid_temperature(self):
        self._seek_temp(self._get_current_RLT, "return_temp_pid")

    def _seek_temp(self, get_current_temp: Callable, pid_name: str):
        temp_pid = self.pid_controllers.get(pid_name)
        if temp_pid is None:
            return

        if self._task_dict['fan']:
            self._task_dict['fan'].cancel()

        def _temp():
            if self.system_running:
                current_temp = get_current_temp()
                duty_cycle = temp_pid.calculate(current_temp, self.last_fan_duty_cycle, -1)
                fan_duty_cycle = self._calculate_duty_cycle(duty_cycle, 'fan')
                emiter.emit('plugin_control_by_name', 'Fans', {
                    "DutyCycle": int(fan_duty_cycle)
                })
                self.last_fan_duty_cycle = fan_duty_cycle

            temp_task = set_timeout(_temp, temp_pid.dt)
            self._task_dict['fan'] = temp_task

            return temp_task
        
        set_timeout(_temp, temp_pid.dt)

    def _seek_flow(self):
        flow_pid = self.pid_controllers.get('flow_pid')
        if flow_pid is None:
            return
        if self._task_dict['pump']:
            self._task_dict['pump'].cancel()
        _pump_critical_value = None

        def _flow():
            if self.system_running and not self.switching:
                set_value = get_dict_value_by_path(self.control_mode_config.config, 'valve_params.critical.value')
                target_value = get_dict_value_by_path(self.control_mode_config.config, 'flow_params.target_value.value')
                current_value = self._get_current_flow()
                if set_value >= target_value:
                    """
                    调水泵
                    """
                    duty_cycle = flow_pid.calculate(current_value, self.last_pump_duty_cycle)
                    pump_duty_cycle = self._calculate_duty_cycle(duty_cycle, 'pump')
                    emiter.emit('plugin_control_by_name', 'Pumps', {
                        "DutyCycle": pump_duty_cycle
                    }, get_run_pump_id())
                    self.last_pump_duty_cycle = pump_duty_cycle
                else: 
                    """
                    调比例阀
                    """
                    nonlocal _pump_critical_value
                    pump_critical_value = get_dict_value_by_path(self.control_mode_config.config, 'pump_params.critical.value')
                    if _pump_critical_value is None or _pump_critical_value != pump_critical_value:
                        emiter.emit('plugin_control_by_name', 'Pumps', {
                            "DutyCycle": pump_critical_value
                        })
                        _pump_critical_value = pump_critical_value
                    duty_cycle = flow_pid.calculate(current_value, self.last_valve_duty_cycle)
                    valve_duty_cycle = self._calculate_duty_cycle(duty_cycle, 'valve')
                    emiter.emit('plugin_control_by_name', 'Valves', {
                        "DutyCycle": valve_duty_cycle
                    }, get_run_pump_id())
                    self.last_valve_duty_cycle = valve_duty_cycle

            flow_task = set_timeout(_flow, flow_pid.dt)
            self._task_dict['pump'] = flow_task

            return flow_task
        set_timeout(_flow, flow_pid.dt)

    def _seek_diff_pressure(self):
        pressure_pid = self.pid_controllers.get('pressure_pid')
        if pressure_pid is None:
            return
        if self._task_dict['pump']:
            self._task_dict['pump'].cancel()

        # 压差模式关闭比例阀
        emiter.emit('plugin_control_by_name', 'Valves', {
            "DutyCycle": 0
        })

        def _diff_pressure():
            if self.system_running and not self.switching:
                current_diff_pressure = self._get_current_diff_pressure()
                duty_cycle = pressure_pid.calculate(current_diff_pressure, self.last_pump_duty_cycle)
                pump_duty_cycle = self._calculate_duty_cycle(duty_cycle, 'pump')
                emiter.emit('plugin_control_by_name', 'Pumps', {
                    "DutyCycle": pump_duty_cycle
                })

                self.last_pump_duty_cycle = pump_duty_cycle

            dp_task = set_timeout(_diff_pressure, pressure_pid.dt)
            self._task_dict['pump'] = dp_task

            return dp_task
        set_timeout(_diff_pressure, pressure_pid.dt)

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
        P3 = pressure_plugin.get_sensor_by_name('P3')
        if P3 is None:
            return 0
        P3_value = P3.get_cdu_data()["value"]
        P1_value = P1.get_cdu_data()["value"]
        current_diff_pressure = P3_value - P1_value
        return current_diff_pressure

    def _calculate_duty_cycle(self, duty_cycle, type):
        type_params = {"fan": "fan_params", "pump": "pump_params", "valve": "valve_params"}
        config_key = type_params.get(type, None)
        if config_key is None:
            return duty_cycle
        params = self.control_mode_config.config.get(config_key)
        if params is None:
            return duty_cycle
        min_value = params.get("min", {}).get('value', 0)
        max_value = params.get("max", {}).get('value', 100)
        return max(min(duty_cycle, min_value), max_value)

    # def check_light_state(self):
    #     if self._check_light_state_task is not None:
    #         self._check_light_state_task.cancel()
    #     flow_pid = self.pid_controllers.get('flow_pid')
    #     temp_pid = self.pid_controllers.get('temp_pid')
    #     pressure_pid = self.pid_controllers.get('pressure_pid')
    #     if flow_pid is None or temp_pid is None or pressure_pid is None:
    #         return

    #     mode_types = {
    #         1: ['flow'],
    #         2: ['diff_pressure'],
    #         3: ['flow', 'temp'],
    #         4: ['diff_pressure', 'temp']
    #     }

    #     def light_control(type, current_value, target_value):
    #         threshold = light_config.get(type, {}).get('threshold', 0)
    #         if abs(current_value - target_value) > threshold:
    #             return -1
    #         else:
    #             return 1

    #     def _check_light_state():
    #         if self.current_mode == 0:
    #             emiter.emit('change_light_state', None, 0)
    #             return
    #         if self.system_running:
    #             current_flow = self._get_current_flow()
    #             current_diff_pressure = self._get_current_diff_pressure()
    #             current_temp = self._get_current_RLT()
                
    #             state = 1
    #             for type in mode_types[self.current_mode]:
    #                 if type == 'flow':
    #                     current_value = current_flow
    #                     target_value = flow_pid.target_value
    #                 elif type == 'diff_pressure':
    #                     current_value = current_diff_pressure
    #                     target_value = pressure_pid.target_value
    #                 elif type == 'temp':
    #                     current_value = current_temp
    #                     target_value = temp_pid.target_value
    #                 else:
    #                     raise ValueError(f"Unknown sensor type: {type}")
    #                 light_state = light_control(type, current_value, target_value)
    #                 if light_state == -1:
    #                     state = -1
    #             emiter.emit('change_light_state', 'g', state)

    #         self._check_light_state_task = set_timeout(_check_light_state, 2)
        
    #     self._check_light_state_task = set_timeout(_check_light_state, 2)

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
