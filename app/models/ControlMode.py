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
    def __init__(self, 
                 app,
                 plugin_manager: Optional[PluginManager] = None,
                 pid_controllers: Optional[Dict[str, PID]] = None,
                 option: Option = {"mode": 0, "interval": 5}):
        if option["mode"] not in [0, 1, 2, 3, 4]:
            raise ValueError(f"Invalid mode {option['mode']}, must be 0-4")
        if option["interval"] <= 0:
            raise ValueError(f"Invalid interval {option['interval']}, must be greater than 0")

        self.app = app
        self.system_running = False
        # 通过依赖注入传入plugin_manager，而不是直接导入
        self.plugin_manager = plugin_manager
        # 通过依赖注入传入PID控制器，避免直接导入
        self.pid_controllers = pid_controllers or {}
        self._interval = option["interval"]
        self._task = None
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
            print(f"System running: {run_state}", self.current_mode)
            # if not run_state:
            #     # 系统停止时，取消所有任务
            #     if not self._task == None:
            #         self._task.cancel()
        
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
            self._task = self.mode_handlers[mode]()
        except Exception as e:
            self.logger.error(f"Error in mode {mode}: {e}")
            return False

        return True
    
    def _cancel_task(self):
        if not self._task == None:
            self._task.cancel()

    def manual_mode(self):
        pass

    def flow_valve(self):
        flow_plugin = self.plugin_manager.get_plugin_by_name("Flows")
        flow_pid = self.pid_controllers.get('flow_pid')
        last_pump_duty_cycle = 0

        def _flow_valve():
            if self.system_running:
                nonlocal last_pump_duty_cycle
                current_flow = flow_plugin.sensors['F2'].get_cdu_data()["value"]
                pump_duty_cycle = flow_pid.calculate(current_flow, last_pump_duty_cycle)
                emiter.emit('plugin_control', 'Pumps', {
                    "DutyCycle": int(pump_duty_cycle)
                }, '1')
                last_pump_duty_cycle = pump_duty_cycle
            self._cancel_task()
            self._task = set_timeout(_flow_valve, flow_pid.dt)

            return self._task

        return _flow_valve()
    def diff_pressure_valve(self):
        pressure_plugin = self.plugin_manager.get_plugin_by_name("Pressures")
        P3_value = pressure_plugin.sensors['P3'].get_cdu_data()["value"]
        P4_value = pressure_plugin.sensors['P4'].get_cdu_data()["value"]
        current_diff_pressure = P4_value - P3_value
        pressure_pid = self.pid_controllers.get('pressure_pid')

        def _diff_pressure_valve():
            pump_duty_cycle = pressure_pid.calculate(current_diff_pressure)
            emiter.emit('plugin_control', 'Pumps', {
                "DutyCycle": int(pump_duty_cycle)
            })
            self._task = set_timeout(_diff_pressure_valve, pressure_pid.dt)

            return self._task

        return _diff_pressure_valve()
    def flow_temp(self):
        temperature_plugin = self.plugin_manager.get_plugin_by_name('Temperatures')
        T4_value = temperature_plugin.sensors['T4'].get_cdu_data()["value"]
        
        flow_plugin = self.plugin_manager.get_plugin_by_name("Flows")
        F2_value = flow_plugin.sensors['F2'].get_cdu_data()["value"]
        flow_pid = self.pid_controllers.get('flow_pid')
        temp_pid = self.pid_controllers.get('temp_pid')

        def _flow_temp():
            pump_duty_cycle = flow_pid.calculate(T4_value)
            valve_duty_cycle = temp_pid.calculate(F2_value)
            emiter.emit('plugin_control', 'Pumps', {
                "DutyCycle": int(pump_duty_cycle)
            })
            emiter.emit('plugin_control', 'Valves', {
                "DutyCycle": int(valve_duty_cycle)
            })
            self._task = set_timeout(_flow_temp, flow_pid.dt)

            return self._task

        return _flow_temp()
    def diff_pressure_temp(self):
        pressure_plugin = self.plugin_manager.get_plugin_by_name("Pressures")
        P3_value = pressure_plugin.sensors['P3'].get_cdu_data()["value"]
        P4_value = pressure_plugin.sensors['P4'].get_cdu_data()["value"]
        current_diff_pressure = P4_value - P3_value

        temperature_plugin = self.plugin_manager.get_plugin_by_name('Temperatures')
        T4_value = temperature_plugin.sensors['T4'].get_cdu_data()["value"]
        pressure_pid = self.pid_controllers.get('pressure_pid')
        temp_pid = self.pid_controllers.get('temp_pid')

        def _diff_pressure_temp():
            pump_duty_cycle = pressure_pid.calculate(current_diff_pressure)
            valve_duty_cycle = temp_pid.calculate(T4_value)
            emiter.emit('plugin_control', 'Pumps', {
                "DutyCycle": int(pump_duty_cycle)
            })
            emiter.emit('plugin_control', 'Valves', {
                "DutyCycle": int(valve_duty_cycle)
            })
            self._task = set_timeout(_diff_pressure_temp, pressure_pid.dt)

            return self._task
        pass
    def flow_and_maximum_rpm(self):
        """
        流量与最大转速模式的处理逻辑, 风扇占空比设置为100%
        """
        emiter.emit('plugin_control', 'Fans', {
            "DutyCycle": 100
        })

    def t1_and_maximum_flow(self):
        """
        温度与最大流量模式的处理逻辑， 水泵占空比设置为100%
        """
        emiter.emit('plugin_control', 'Pumps', {
            "DutyCycle": 100
        })

    def t1_and_flow(self):
        """
        温度与流量模式的处理逻辑
        """
        # 确保plugin_manager和PID控制器已设置
        if not self.plugin_manager:
            raise ValueError("Plugin manager not set")
            
        # 从依赖注入的控制器中获取PID控制器，而不是直接导入
        flow_pid = self.pid_controllers.get('flow_pid')
        fan_pid = self.pid_controllers.get('fan_pid')
        
        if not flow_pid or not fan_pid:
            raise ValueError("Required PID controllers not provided")

        flow_plugin = self.plugin_manager.get_plugin_by_name("Flows")
        temperature_plugin = self.plugin_manager.get_plugin_by_name('Temperatures')

        def _run_t1_and_flow():
            print('run t1_and_flow  => mode = 3')
            current_flow = flow_plugin.sensors['Rate_Flow'].get_cdu_data()["value"] # Edit 流量值传感器
            current_temperature = temperature_plugin.sensors['Ambient_T3'].get_cdu_data()["value"] # Edit 温度值传感器
            
            pump_duty_cycle = flow_pid.calculate(current_flow)
            fan_duty_cycle = fan_pid.calculate(current_temperature)

            emiter.emit('plugin_control', 'Fans', {
                "DutyCycle": int(fan_duty_cycle)
            })
            emiter.emit('plugin_control', 'Pumps', {
                "DutyCycle": int(pump_duty_cycle)
            })
            self._task = set_timeout(_run_t1_and_flow, self._interval)

            return self._task
            
        return _run_t1_and_flow()

    def differential_pressure_and_t1(self):
        """
        压力差与温度模式的处理逻辑

        目标压力: 5 根据当前压力差与目标压力差的差值调整水泵占空比， 维持目标压力平衡
        目标温度： 25 根据当前温度与目标温度的差值，调节风扇占空比
        """
        # 确保plugin_manager和PID控制器已设置
        if not self.plugin_manager:
            raise ValueError("Plugin manager not set")
            
        # 从依赖注入的控制器中获取PID控制器，而不是直接导入
        pressure_pid = self.pid_controllers.get('pressure_pid')
        fan_pid = self.pid_controllers.get('fan_pid')
        
        if not pressure_pid or not fan_pid:
            raise ValueError("Required PID controllers not provided")

        pressure_plugin = self.plugin_manager.get_plugin_by_name("Pressures")
        temperature_plugin = self.plugin_manager.get_plugin_by_name("Temperatures")

        def _run_differential_pressure_and_t1():
            print('run_differential_pressure_and_t1, mode == 4')
            current_pressure_diff = pressure_plugin.sensors['Supply_Pressure_P4'].get_cdu_data()["value"] - pressure_plugin.sensors['Supply_Pressure_P3'].get_cdu_data()["value"] # Edit 压差计算方式
            current_temperature = temperature_plugin.sensors['Ambient_T3'].get_cdu_data()["value"] # Edit 温度值传感器

            fan_duty_cycle = fan_pid.calculate(current_temperature)
            pump_duty_cycle = pressure_pid.calculate(current_pressure_diff)
            emiter.emit('plugin_control', 'Pumps', {
                "DutyCycle": int(pump_duty_cycle)
            })
            emiter.emit('plugin_control', 'Fans', {
                "DutyCycle": int(fan_duty_cycle)
            })

            self._task = set_timeout(_run_differential_pressure_and_t1, self._interval)

            return self._task
    
        return _run_differential_pressure_and_t1()
