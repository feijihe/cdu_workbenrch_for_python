from datetime import datetime
import threading
import time
import logging
import json
import asyncio
from typing import TypedDict, Literal 

"""
{
    0: "Manual Mode",
    1: "Flow and Maximum RPM",
    2: "T1 and Maximum Flow",
    3: "T1 and Flow",
    4: "differentialPressureAndT1"
}
"""

class Option(TypedDict):
    mode: Literal[0, 1, 2, 3, 4]  # 控制模式
    interval: float # 轮询间隔时间（秒, 支持小数）
    target_t1: float # 目标T1值（℃）
    target_flow: float # 目标流量值（L/min）
    target_differential_pressure: float # 目标压差值（MPa）

class ControlMode:
    def __init__(self, app, option: Option = {"mode": 0, "interval": 5}):
        if option["mode"] not in [0, 1, 2, 3, 4]:
            raise ValueError(f"Invalid mode {option['mode']}, must be 0-4")
        if option["interval"] <= 0:
            raise ValueError(f"Invalid interval {option['interval']}, must be greater than 0")

        self.app = app
        self.current_mode = option["mode"]
        self._interval = option["interval"]
        self._running = False
        self._thread = None
        self._stop_event = threading.Event()  # 新增事件对象
        self.mode_handlers = {
            1: self.flow_and_maximum_rpm,
            2: self.t1_and_maximum_flow,
            3: self.t1_and_flow,
            4: self.differential_pressure_and_t1
        }

        self.start_polling_service()

        # 初始化日志记录器
        self.logger = logging.getLogger("ControlMode")
        
    def get_current_mode(self):
        return self.current_mode
    
    def set_current_mode(self, mode):
        if self._running:
            return False
        self.current_mode = mode
        self.start_polling_service()
        return True

    def _polling_task(self, app):
        self._running = True # 启动时设置运行状态
        # thread_id = threading.get_ident()  # 获取当前线程ID
        while self._running:
            try:
                if self.current_mode == 0:  # 如果当前模式是0，不执行任何操作
                    print(f"当前为手动模式， 跳过轮询")
                    self._stop_event.wait(self._interval) # 间隔2秒轮询
                    continue
                self.mode_handlers[self.current_mode]()
                self._stop_event.wait(self._interval) # 间隔2秒轮询
            except Exception as e:
                print(f"Polling error: {str(e)}")
                time.sleep(30)
        self._running = False  # 结束时设置运行状态为False

    def start_polling_service(self):
        print(f"控制模式已启动，当前模式: {self.current_mode}")
        if self.current_mode == 0:  # 如果当前模式是0，不启动轮询服务
            return
        # 添加线程存活检查
        if self._thread and self._thread.is_alive():
            print("控制模式已在运行中")
            return
        
        self._running = True
        self._thread = threading.Thread(target=self._polling_task, args=(self.app,))
        self._thread.daemon = True
        self._thread.start()
        self._stop_event.clear()  # 重置事件状态

    def stop_polling_service(self):
        self._running = False  # 设置运行状态为False，停止轮询
        self._stop_event.set()  # 设置事件，通知线程停止
        if self._thread and self._thread.ident != threading.get_ident():
            self._thread.join(timeout=5)  # 等待线程结束(最多5秒)
            if self._thread.is_alive():
                print("控制模式停止失败，线程未正确停止")
            self._thread = None  # 清除线程引用

        self._stop_event.clear()  # 重置事件状态

    def flow_and_maximum_rpm(self):
        """
        流量与最大转速模式的处理逻辑

        目标流量： 40, +-1范围内常量绿灯， > +—1 绿灯闪烁表示系统在稳定调节
        """
        from app import plugin_manager
        from app.models.plugins.Fan import Fan

        fan_plugin: Fan = plugin_manager.get_plugin_by_name(Fan.name)
        result = fan_plugin.write_modbus({
            "DutyCycle": 100
        })

        if result["code"] == 0:
            self.stop_polling_service()

    def t1_and_maximum_flow(self):
        """
        温度与最大流量模式的处理逻辑

        目标温度： 25 , +-1范围，常亮绿灯 >+-1 绿灯闪烁表示系统在稳定调节
        """
        from app import plugin_manager
        from app.models.plugins import Pump

        pump_plugin: Pump = plugin_manager.get_plugin_by_name(Pump.name)
        result = pump_plugin.write_modbus({
            "DutyCycle": 100
        })

        if result["code"] == 0:
            self.stop_polling_service()

    def t1_and_flow(self):
        """
        温度与流量模式的处理逻辑
        职责：控制温度和流量的协调，可能包含传感器数据读取、阈值判断等操作

        目标温度: 25 根据当前温度与目标温度的差值，调节风扇和水泵占空比
        """
        from app import flow_pid
        from app import fan_pid
        from app import plugin_manager

        flow_plugin = plugin_manager.get_plugin_by_name("Flow")
        pump_plugin = plugin_manager.get_plugin_by_name('Pump')
        fan_plugin = plugin_manager.get_plugin_by_name('Fans')
        temperature_plugin = plugin_manager.get_plugin_by_name('Temperature')
        current_flow = flow_plugin.data[-1]["value"] # Edit 流量值传感器
        current_temperature = temperature_plugin.data[-1]["value"] # Edit 温度值传感器
        print('current_flow: ', current_flow, 'current_temperature: ', current_temperature)
        
        pump_duty_cycle = flow_pid.calculate(current_flow)
        fan_duty_cycle = fan_pid.calculate(current_temperature)
        print('pump_duty_cycle: ', pump_duty_cycle)
        print('fan_duty_cycle: ', fan_duty_cycle)
        pump_res = pump_plugin.write_modbus({
            "DutyCycle": int(pump_duty_cycle)
        })

        fan_res = fan_plugin.write_modbus({
            "DutyCycle": int(fan_duty_cycle)
        })

    def differential_pressure_and_t1(self):
        """
        压力差与温度模式的处理逻辑

        目标压力: 5 根据当前压力差与目标压力差的差值调整水泵占空比， 维持目标压力平衡
        目标温度： 25 根据当前温度与目标温度的差值，调节风扇占空比
        """
        from app import pressure_pid
        from app import fan_pid
        from app import plugin_manager

        pressure_plugin = plugin_manager.get_plugin_by_name("Pressure")
        pump_plugin = plugin_manager.get_plugin_by_name("Pump")
        fan_plugin = plugin_manager.get_plugin_by_name("Fans")
        temperature_plugin = plugin_manager.get_plugin_by_name("Temperature")

        current_pressure_diff = pressure_plugin.data[-1]["value"] - pressure_plugin.data[-2]["value"] # Edit 压差计算方式
        current_pressure = pressure_plugin.data[-1]["value"] # Edit 压力值传感器
        current_temperature = temperature_plugin.data[-1]["value"] # Edit 温度值传感器
        print('current_pressure: ', current_pressure, 'current_temperature: ', current_temperature)

        fan_duty_cycle = fan_pid.calculate(current_temperature)
        pump_duty_cycle = pressure_pid.calculate(current_pressure_diff)
        pump_res = pump_plugin.write_modbus({
            "DutyCycle": int(pump_duty_cycle)
        })

        fan_res = fan_plugin.write_modbus({
            "DutyCycle": int(fan_duty_cycle)
        })
