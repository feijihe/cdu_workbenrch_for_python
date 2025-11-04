from pymodbus.server import StartTcpServer, StartSerialServer
import serial
from pymodbus.datastore import ModbusDeviceContext, ModbusServerContext
from pymodbus.pdu.device import ModbusDeviceIdentification
# from pymodbus.datastore.store import BaseModbusDataBlock
# from pymodbus.constants import ExcCodes
import logging
from datetime import datetime
from typing import  Callable, Awaitable
# from collections import deque
# from .OperationLogger import OperationLogger
from .AdvancedMonitoredDataBlock import AdvancedMonitoredDataBlock
from app.utils import run_async_scheduler, get_formatted_datetime

class MBServerApp:
    def __init__(self, address_length: int, identity_info_name: dict, device_id=1):
        # 初始化事件监听器字典
        self.event_listeners: dict[str, list[Callable]] = {}
        # self.operation_logger = OperationLogger()
        # 将MBServerApp实例关联到logger，以便触发事件
        # self.operation_logger._parent_app = self
        
        di_block = AdvancedMonitoredDataBlock([0] * address_length, "discrete_inputs", self)
        co_block = AdvancedMonitoredDataBlock([0] * address_length, "coils", self)
        hr_block = AdvancedMonitoredDataBlock([0] * address_length, "holding_registers", self)
        ir_block = AdvancedMonitoredDataBlock([0] * address_length, "input_registers", self)
        device_context = ModbusDeviceContext(
            di=di_block,
            co=co_block,
            hr=hr_block,
            ir=ir_block,
        )

        self.store = ModbusServerContext(devices={device_id: device_context}, single=False)
        self.data_blocks = [di_block, co_block, hr_block, ir_block]
        self.identity = ModbusDeviceIdentification(info_name=identity_info_name)

        self.before_serving_funcs: list[Callable[[], Awaitable[None]]] = [] 
        self.after_serving_funcs: list[Callable[[], Awaitable[None]]] = []

    def get_data_block(self, data_type: str) -> AdvancedMonitoredDataBlock:
        """根据数据类型获取数据块"""
        for block in self.data_blocks:
            if block.name == data_type:
                return block
        raise ValueError(f"未知数据类型: {data_type}")

    def run_tcp_server(self, host: str, port: int):
        """启动Modbus服务器应用"""

        try:
            # 执行所有注册的before_serving函数
            for func in self.before_serving_funcs:
                run_async_scheduler(func)

            # 启动服务器
            print(f"{get_formatted_datetime()} Running Modbus TCP Server on {host}:{port} (CTRL + C to quit)")
            StartTcpServer(
                context=self.store,
                identity=self.identity,
                address=(host, port)
            )

        except Exception as e:
            print(f"Modbus服务器应用启动失败: {e}")
            raise
        except KeyboardInterrupt:
            print("\n关闭Modbus TCP服务器...")
            print("服务器已关闭")
    
    def run_serial_server(self, port: str, baudrate: int = 9600, timeout: float = 1.0):
        """启动Modbus串口服务器应用"""

        try:
            # 执行所有注册的before_serving函数
            for func in self.before_serving_funcs:
                run_async_scheduler(func)

            # 启动服务器
            print(f"{get_formatted_datetime()} Running Modbus Serial Server on {port} (CTRL + C to quit)")
            StartSerialServer(
                context=self.store,
                identity=self.identity,
                port=port,
                baudrate=baudrate,
                timeout=timeout,
                framer="rtu",
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False,
            )

        except Exception as e:
            print(f"Modbus串口服务器应用启动失败: {e}")
            raise
        except KeyboardInterrupt:
            print("\n关闭Modbus串口服务器...")
            print("服务器已关闭")
    
    def add_event_listener(self, event_type: str):
        """添加事件监听器装饰器
        
        用于监听Modbus操作事件，支持的事件类型包括：
        - 'read': 读取操作事件
        - 'write': 写入操作事件
        - 'read_specific': 特定地址的读取操作
        - 'write_specific': 特定地址的写入操作
        
        示例用法：
        @app.add_event_listener('read')
        def handle_read_event(data_type, address, values):
            print(f"读取事件: {data_type}, 地址: {address}, 值: {values}")
        """
        def decorator(func):
            if event_type not in self.event_listeners:
                self.event_listeners[event_type] = []
            self.event_listeners[event_type].append(func)
            print(f"事件监听器已注册: {event_type}")
            return func
        return decorator
    
    def trigger_event(self, event_type: str, *args, **kwargs):
        """触发事件并执行所有注册的监听器
        
        Args:
            event_type: 事件类型
            *args, **kwargs: 传递给监听器的参数
        """
        if event_type in self.event_listeners:
            for listener in self.event_listeners[event_type]:
                try:
                    listener(*args, **kwargs)
                except Exception as e:
                    print(f"事件监听器执行错误 [{event_type}]: {e}")

    def before_serving(self, func: Callable):
        self.before_serving_funcs.append(func)
        return func
