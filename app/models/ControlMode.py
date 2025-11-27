import logging
from typing import TypedDict, Literal, Optional, Dict, Any
from app.utils import set_timeout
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

class Option(TypedDict):
    mode: Literal[0, 1, 2, 3, 4]  # 控制模式
    interval: float # 轮询间隔时间（秒, 支持小数）
    target_t1: float # 目标T1值（℃）
    target_flow: float # 目标流量值（L/min）
    target_differential_pressure: float # 目标压差值（MPa）

class ControlMode:
    from app.models import FileStore
    def __init__(self, 
                 app,
                 plugin_manager: Optional[PluginManager] = None,
                 pid_controllers: Optional[Dict[str, PID]] = None,
                 run_config: FileStore = None,
                 option: Option = {"mode": 0, "interval": 5}):
        if option["mode"] not in [0, 1, 2, 3, 4]:
            raise ValueError(f"Invalid mode {option['mode']}, must be 0-4")
        if option["interval"] <= 0:
            raise ValueError(f"Invalid interval {option['interval']}, must be greater than 0")
        self._auto_switch_auto_mode = run_config.config['MB_server_config']['AutoSwitchToAutoMode']
        
        @run_config.change()
        def run_config_change(config, old_config):
            old_value = old_config['MB_server_config']['AutoSwitchToAutoMode']['value']
            new_value = config['MB_server_config']['AutoSwitchToAutoMode']['value']
            if new_value != old_value and new_value:
                self._switch_auto_mode()
        
        self.app = app
        self.system_running = run_config.config['MB_server_config']['system_run']['value']
        # 通过依赖注入传入plugin_manager，而不是直接导入
        self.plugin_manager = plugin_manager
        # 通过依赖注入传入PID控制器，避免直接导入
        self.pid_controllers = pid_controllers or {}
        self._interval = option["interval"]
        self._task_dict = {"valve": None, "pump": None}
        # self._stop_event = threading.Event()  # 新增事件对象
        self.logger = logging.getLogger("ControlMode")
        self.mode_handlers = {
            0: self.manual_mode,
            1: self.flow_valve,
            2: self.diff_pressure_valve,
            3: self.flow_temp,
            4: self.diff_pressure_temp
        }
        self.current_mode = 0
        self.set_current_mode(option["mode"])

        # 初始化日志记录器

        @emiter.on('on_change_system_run_state')
        def on_change_system_run_state(run_state: bool):
            self.system_running = run_state
            if not run_state:
                # 系统停止时，取消所有任务
                self._cancel_task()
            else:
                self._tasks = self.mode_handlers[self.current_mode]()
        
    def set_plugin_manager(self, plugin_manager: PluginManager):
        """设置插件管理器"""
        self.plugin_manager = plugin_manager
        
    def set_pid_controllers(self, pid_controllers: Dict[str, Any]):
        """设置PID控制器"""
        self.pid_controllers = pid_controllers
        
    def get_current_mode(self):
        return self.current_mode
    
    def set_current_mode(self, mode):
        if mode not in [0, 1, 2, 3, 4]:
            raise ValueError(f"Invalid mode {mode}, must be 0-4")
        if self.current_mode == mode:
            return True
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
        if self._auto_switch_auto_mode['value']:
            self._switch_auto_mode()

    def _switch_auto_mode(self, mode = 1):
        delay = self._auto_switch_auto_mode.get('delay', 60)
        def __switch_auto_mode():
            if self._auto_switch_auto_mode.get('value'):
                emiter.emit('change_control_mode', mode)
        set_timeout(__switch_auto_mode, delay)


    def flow_valve(self):
        flow_pid = self.pid_controllers.get('flow_pid')
        last_pump_duty_cycle = 0

        def _flow():
            if self.system_running:
                nonlocal last_pump_duty_cycle
                current_flow = self._get_current_flow()
                pump_duty_cycle = flow_pid.calculate(current_flow, last_pump_duty_cycle)
                emiter.emit('plugin_control', 'Pumps', {
                    "DutyCycle": int(pump_duty_cycle)
                }, get_run_pump_id())
                last_pump_duty_cycle = pump_duty_cycle
            self._cancel_task()
            flow_task = set_timeout(_flow, flow_pid.dt)
            self._task_dict['pump'] = flow_task

            return flow_task

        set_timeout(_flow, flow_pid.dt)

    def diff_pressure_valve(self):
        pressure_pid = self.pid_controllers.get('pressure_pid')
        last_pump_duty_cycle = 0

        def _diff_pressure():
            if self.system_running:
                nonlocal last_pump_duty_cycle
                current_diff_pressure = self._get_current_diff_pressure()
                pump_duty_cycle = pressure_pid.calculate(current_diff_pressure, last_pump_duty_cycle)
                emiter.emit('plugin_control', 'Pumps', {
                    "DutyCycle": int(pump_duty_cycle)
                }, get_run_pump_id())
                last_pump_duty_cycle = pump_duty_cycle
            dp_task = set_timeout(_diff_pressure, pressure_pid.dt)
            self._task_dict['pump'] = dp_task

            return dp_task

        set_timeout(_diff_pressure, pressure_pid.dt)
    
    def flow_temp(self):
        flow_pid = self.pid_controllers.get('flow_pid')
        temp_pid = self.pid_controllers.get('temp_pid')
        last_pump_duty_cycle = 0
        last_valve_duty_cycle = 100

        def _flow():
            if self.system_running:
                nonlocal last_pump_duty_cycle
                current_flow = self._get_current_flow()
                pump_duty_cycle = flow_pid.calculate(current_flow, last_pump_duty_cycle)
                emiter.emit('plugin_control', 'Pumps', {
                    "DutyCycle": int(pump_duty_cycle)
                }, get_run_pump_id())
                last_pump_duty_cycle = pump_duty_cycle

            flow_task = set_timeout(_flow, flow_pid.dt)
            self._task_dict['pump'] = flow_task

            return flow_task
        
        def _temp():
            if self.system_running:
                nonlocal last_valve_duty_cycle
                current_temp = self._get_current_temperature()
                valve_duty_cycle = temp_pid.calculate(current_temp, last_valve_duty_cycle, -1)
                emiter.emit('plugin_control', 'Valves', {
                    "DutyCycle": int(valve_duty_cycle)
                }, '1')
                last_valve_duty_cycle = valve_duty_cycle

            temp_task = set_timeout(_temp, temp_pid.dt)
            self._task_dict['valve'] = temp_task

            return temp_task

        set_timeout(_flow, flow_pid.dt)
        set_timeout(_temp, temp_pid.dt)

    def diff_pressure_temp(self):
        pressure_pid = self.pid_controllers.get('pressure_pid')
        temp_pid = self.pid_controllers.get('temp_pid')
        last_pump_duty_cycle = 0
        last_valve_duty_cycle = 100

        def _diff_pressure():
            if self.system_running:
                nonlocal last_pump_duty_cycle
                current_diff_pressure = self._get_current_diff_pressure()
                pump_duty_cycle = pressure_pid.calculate(current_diff_pressure, last_pump_duty_cycle)
                emiter.emit('plugin_control', 'Pumps', {
                    "DutyCycle": int(pump_duty_cycle)
                }, get_run_pump_id())

                last_pump_duty_cycle = pump_duty_cycle

            dp_task = set_timeout(_diff_pressure, pressure_pid.dt)
            self._task_dict['pump'] = dp_task

            return dp_task
        def _temp():
            if self.system_running:
                nonlocal last_valve_duty_cycle
                current_temperature = self._get_current_temperature()
                valve_duty_cycle = temp_pid.calculate(current_temperature, last_valve_duty_cycle, -1)
                emiter.emit('plugin_control', 'Valves', {
                    "DutyCycle": int(valve_duty_cycle)
                }, '1')
                last_valve_duty_cycle = valve_duty_cycle
            temp_task = set_timeout(_temp, temp_pid.dt)
            self._task_dict['valve'] = temp_task

            return temp_task

        set_timeout(_diff_pressure, pressure_pid.dt)
        set_timeout(_temp, temp_pid.dt)
    
    def _get_current_flow(self):
        flow_plugin = self.plugin_manager.get_plugin_by_name("Flows")
        current_flow = flow_plugin.sensors['F2'].get_cdu_data()["value"]
        return current_flow
    
    def _get_current_diff_pressure(self):
        pressure_plugin = self.plugin_manager.get_plugin_by_name("Pressures")
        P3_value = pressure_plugin.sensors['P3'].get_cdu_data()["value"]
        P4_value = pressure_plugin.sensors['P4'].get_cdu_data()["value"]
        current_diff_pressure = P4_value - P3_value
        return current_diff_pressure

    def _get_current_temperature(self):
        temperature_plugin = self.plugin_manager.get_plugin_by_name('Temperatures')
        current_temperature = temperature_plugin.sensors['T4'].get_cdu_data()["value"]
        return current_temperature


def get_run_pump_id():
    from app import run_config

    mbs_cfg = run_config.config['MB_server_config']
    is_hot_mode = mbs_cfg["HotBackupMode"]['value']
    if is_hot_mode:
        return None
    
    run_pump_id = mbs_cfg["RunPump"]['value']

    return str(run_pump_id)
