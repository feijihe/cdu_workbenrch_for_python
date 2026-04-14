from pymodbus.server import StartTcpServer, StartSerialServer
import serial
from pymodbus.datastore import ModbusDeviceContext, ModbusServerContext
from pymodbus.pdu.device import ModbusDeviceIdentification
# from pymodbus.datastore.store import BaseModbusDataBlock
# from pymodbus.constants import ExcCodes
# import logging
# from datetime import datetime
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

        self._interceptors: dict[str, list[Callable]] = {
            'read': [],
            'write': [],
        }

    def get_data_block(self, data_type: str) -> AdvancedMonitoredDataBlock:
        """根据数据类型获取数据块"""
        for block in self.data_blocks:
            if block.name == data_type:
                return block
        raise ValueError(f"未知数据类型: {data_type}")
    
    def set_value(self, data_type: str, address: int, value: int) -> bool:
        """设置指定数据类型和地址的值
        
        Args:
            data_type: 数据类型，可选值: 'discrete_inputs', 'coils', 'holding_registers', 'input_registers'
            address: 寄存器地址
            value: 要设置的值
            
        Returns:
            bool: 设置是否成功
        """
        try:
            data_block = self.get_data_block(data_type)
            # 使用setValues方法设置单个值
            result = data_block.setValues(address, [value])
            # 如果result为None表示成功
            success = result is None
            if success:
                # print(f"✓ 成功设置 {data_type} 地址 {address} = {value}")
                pass
            else:
                print(f"✗ 设置 {data_type} 地址 {address} 失败: {result}")
            return success
        except Exception as e:
            print(f"✗ 设置值时出错: {e}")
            return False
    
    def set_values(self, data_type: str, address: int, values: list[int], is_listen: bool = False) -> bool:
        """设置指定数据类型和起始地址的多个值
        
        Args:
            data_type: 数据类型，可选值: 'discrete_inputs', 'coils', 'holding_registers', 'input_registers'
            address: 起始寄存器地址
            values: 要设置的值列表
            
        Returns:
            bool: 设置是否成功
        """
        try:
            data_block = self.get_data_block(data_type)
            # 使用setValues方法设置多个值
            result = data_block.setValues(address, values, is_listen)
            # 如果result为None表示成功
            success = result is None
            if success:
                # print(f"✓ 成功设置 {data_type} 地址 {address}-{address+len(values)-1} = {values}")
                pass
            else:
                print(f"✗ 设置 {data_type} 地址 {address}-{address+len(values)-1} 失败: {result}")
            return success
        except Exception as e:
            print(f"✗ 设置多个值时出错: {e}", values)
            return False
    
    def update_data_block(self, data_type: str, values: list[int]) -> bool:
        """更新整个数据块的值
        
        Args:
            data_type: 数据类型，可选值: 'discrete_inputs', 'coils', 'holding_registers', 'input_registers'
            values: 新的值列表
            
        Returns:
            bool: 更新是否成功
        """
        try:
            data_block = self.get_data_block(data_type)
            # 直接更新values属性
            data_block.values = values
            print(f"✓ 成功更新 {data_type} 数据块，新值数量: {len(values)}")
            return True
        except Exception as e:
            print(f"✗ 更新数据块时出错: {e}")
            return False
    
    def clear_data(self, data_type: str | None = None) -> bool:
        """清空数据为默认值（全0）
        
        Args:
            data_type: 数据类型，如果为None则清空所有数据块
            
        Returns:
            bool: 清空是否成功
        """
        try:
            if data_type:
                # 清空特定数据块
                data_block = self.get_data_block(data_type)
                data_block.values = [0] * len(data_block.values)
                print(f"✓ 成功清空 {data_type} 数据块")
            else:
                # 清空所有数据块
                for block in self.data_blocks:
                    block.values = [0] * len(block.values)
                    print(f"✓ 成功清空 {block.name} 数据块")
            return True
        except Exception as e:
            print(f"✗ 清空数据时出错: {e}")
            return False

    def run_tcp_server(self, host: str, port: int = 502):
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
    
    def add_event_listener(self, event_type: str, data_type: str = 'holding_registers'):
        """添加事件监听器装饰器
        
        用于监听Modbus操作事件，支持的事件类型包括：
        - 'read': 读取操作事件
        - 'write': 写入操作事件
        - 'read_specific': 特定地址的读取操作
        - 'write_specific': 特定地址的写入操作
        
        示例用法：
        @app.add_event_listener('read', 'holding_registers')
        def handle_read_event(data_type, address, values):
            print(f"读取事件: {data_type}, 地址: {address}, 值: {values}")
        """
        def decorator(func):
            event_name = event_type + '__' + data_type
            if event_type not in self.event_listeners:
                self.event_listeners[event_name] = []
            self.event_listeners[event_name].append(func)
            return func
        return decorator
    
    def trigger_event(self, event_type: str, data_type: str, *args, **kwargs):
        """触发事件并执行所有注册的监听器
        
        Args:
            event_type: 事件类型
            *args, **kwargs: 传递给监听器的参数
        """
        event_name = event_type + '__' + data_type
        if event_name in self.event_listeners:
            for listener in self.event_listeners[event_name]:
                try:
                    listener(*args, **kwargs)
                except Exception as e:
                    print(f"事件监听器执行错误 [{event_name}]: {e}")
    
    def interceptors(self, operation: str, func: Callable | None = None):
        """拦截器装饰器，用于注册请求和响应拦截器
        
        支持两种使用方式：
        1. @mb_server.interceptors('write')
           def interceptor_function(data_type, address, values, is_request):
               pass
        
        2. mb_server.interceptors('write', my_function)
        
        拦截器函数应该接收以下参数：
        - data_type: 数据类型 ('discrete_inputs', 'coils', 'holding_registers', 'input_registers')
        - address: 寄存器地址
        - values: 值列表（写入操作）或None（读取操作前）
        - is_request: 是否为请求阶段（True为请求前，False为响应后）
        
        拦截器可以返回：
        - 对于请求拦截（is_request=True）：
          - None 或 True: 继续处理请求
          - False 或 (False, error_code): 拒绝请求，可指定错误码
          - 修改后的values: 替换原始值
        - 对于响应拦截（is_request=False）：
          - None: 使用原始响应值
          - 任何值: 替换原始响应值
        """
        # 如果提供了func参数，直接注册拦截器
        if func is not None:
            if operation in self._interceptors:
                self._interceptors[operation].append(func)
                print(f"拦截器已注册: {func.__name__} (操作类型: {operation})")
            return func
        
        # 装饰器工厂模式：返回真正的装饰器函数
        def decorator(user_func):
            if operation in self._interceptors:
                self._interceptors[operation].append(user_func)
                print(f"拦截器已注册: {user_func.__name__} (操作类型: {operation})")
            return user_func
        
        return decorator

    def set_intercept_rules(self, rules: dict):
        """设置拦截器规则
        
        Args:
            operation: 操作类型 ('read', 'write')
            rules: 拦截器函数列表
        """
        # self._interceptors[operation] = rules
        # print(f"已设置 {operation} 操作的拦截器规则: {[rule.__name__ for rule in rules]}")
        for block in self.data_blocks:
            if hasattr(block, 'update_intercept_rules'):
                block.update_intercept_rules(rules)
