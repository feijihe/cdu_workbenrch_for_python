from pymodbus.server import StartTcpServer, StartSerialServer
import serial
import asyncio
import sys
from pymodbus.datastore import ModbusDeviceContext, ModbusServerContext
from pymodbus.pdu.device import ModbusDeviceIdentification
# from pymodbus.datastore.store import BaseModbusDataBlock
# from pymodbus.constants import ExcCodes
# import logging
# from datetime import datetime
from typing import  Callable, Awaitable, List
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
    
    def set_values(self, data_type: str, address: int, values: List[int]) -> bool:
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
            result = data_block.setValues(address, values, False)
            # 如果result为None表示成功
            success = result is None
            if success:
                # print(f"✓ 成功设置 {data_type} 地址 {address}-{address+len(values)-1} = {values}")
                pass
            else:
                print(f"✗ 设置 {data_type} 地址范围失败: {result}")
            return success
        except Exception as e:
            print(f"✗ 设置多个值时出错: {e}", values)
            return False
    
    def update_data_block(self, data_type: str, values: List[int]) -> bool:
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
    
    def clear_data(self, data_type: str = None) -> bool:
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

    async def run_tcp_server_async(self, host: str, port: int):
        """异步启动Modbus TCP服务器"""
        print(f"{get_formatted_datetime()} Running Modbus TCP Server on {host}:{port}")
        try:
            # StartTcpServer是阻塞函数，需要在单独的协程中运行
            # 使用asyncio.to_thread将阻塞调用转换为异步调用
            await asyncio.to_thread(
                StartTcpServer,
                context=self.store,
                identity=self.identity,
                address=(host, port)
            )
        except Exception as e:
            print(f"Modbus TCP服务器运行错误: {e}")
            # 不再抛出异常，允许其他服务器继续运行
            return False
        return True
            
    async def run_serial_server_async(self, port: str, baudrate: int = 9600, timeout: float = 1.0):
        """异步启动Modbus串口服务器"""
        print(f"{get_formatted_datetime()} Running Modbus Serial Server on {port}")
        try:
            # 先检查串口是否存在
            try:
                import serial.tools.list_ports
                ports = [p.device for p in serial.tools.list_ports.comports()]
                if port not in ports:
                    print(f"警告: 串口 {port} 不存在，可用串口: {ports}")
                    # 如果是Windows系统，尝试使用一个默认的存在的串口
                    if 'win32' in str(sys.platform).lower() and ports:
                        print(f"尝试使用第一个可用串口: {ports[0]}")
                        port = ports[0]
            except ImportError:
                print("未安装pyserial.tools，跳过串口检测")
                
            # StartSerialServer是阻塞函数，需要在单独的协程中运行
            await asyncio.to_thread(
                StartSerialServer,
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
            print(f"Modbus串口服务器运行错误: {e}")
            # 不再抛出异常，允许TCP服务器继续运行
            return False
        return True
    
    def run_servers_together(self, tcp_config, serial_config):
        """在同一线程中同时运行TCP和串口服务器
        
        Args:
            tcp_config: TCP服务器配置，包含host和port
            serial_config: 串口服务器配置，包含port、baudrate和timeout
        """
        try:
            # 执行所有注册的before_serving函数
            for func in self.before_serving_funcs:
                run_async_scheduler(func)
            
            print(f"{get_formatted_datetime()} 启动Modbus双服务器模式 (TCP + Serial)")
            
            # 创建事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            # 创建任务列表
            tasks = []
            
            # 添加TCP服务器任务
            tasks.append(self.run_tcp_server_async(tcp_config['host'], tcp_config['port']))
            
            # 尝试添加串口服务器任务，但不阻止整个启动过程
            try:
                tasks.append(self.run_serial_server_async(
                    serial_config['port'], 
                    serial_config['baudrate'], 
                    serial_config['timeout']
                ))
            except Exception as e:
                print(f"添加串口服务器任务失败，但TCP服务器仍会启动: {e}")
            
            # 只有当有任务时才运行
            if tasks:
                # 使用asyncio.gather同时运行服务器，return_exceptions=True允许一个服务器失败不影响其他
                results = loop.run_until_complete(
                    asyncio.gather(*tasks, return_exceptions=True)
                )
                
                # 检查结果
                success_count = sum(1 for r in results if isinstance(r, bool) and r)
                error_count = sum(1 for r in results if isinstance(r, Exception))
                
                print(f"Modbus服务器状态: {success_count}个成功, {error_count}个失败")
            else:
                print("没有可用的服务器任务")
            
        except Exception as e:
            print(f"Modbus双服务器运行失败: {e}")
        except KeyboardInterrupt:
            print("\n关闭Modbus双服务器...")
            print("服务器已关闭")
        finally:
            if 'loop' in locals() and loop.is_running():
                loop.close()
    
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
