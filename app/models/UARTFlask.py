import serial
import threading
import time
import asyncio
from typing import Optional

class UARTFlask:
    def __init__(self, port='/dev/com1', baudrate=9600, timeout=1, retry_count=3):
        self.ser = serial.Serial(
            port=port,
            baudrate=baudrate,
            timeout=timeout
        )
        self.timeout = timeout
        self.running = True
        self.retry_count = retry_count
        
        # 路由字典，用于存储消息与处理函数的映射
        self.routes = {}
        # 默认路由处理函数
        self.default_handler = None
        
        # 用于异步通信的变量
        self._expected_response = False  # 标记是否正在等待响应
        self._response_waiting = False   # 标记是否有响应等待处理
        self._last_response = None       # 上一次发送的响应，用于过滤
        self._response_lock = threading.Lock()
        
        # 用于send方法的响应存储
        self._send_response = None
        self._send_response_event = threading.Event()
        
        # 用于async_send方法的响应存储
        self._async_response = None
        self._async_response_ready = asyncio.Event()
        
        # 启动接收线程
        self.recv_thread = threading.Thread(target=self.receiver)
        self.recv_thread.daemon = True
        self.recv_thread.start()
        
        print(f"UARTFlask 串口 {port} 已打开，波特率 {baudrate}")
    
    def route(self, message: str):
        """路由装饰器，用于注册消息处理函数
        
        Args:
            message: 要监听的消息内容
        """
        def decorator(func):
            self.routes[message] = func
            return func
        return decorator
    
    def default(self, func):
        """注册默认路由处理函数
        
        Args:
            func: 默认处理函数，当没有匹配的路由时调用
        """
        self.default_handler = func
        return func
    
    def receiver(self):
        """接收线程函数，处理接收到的消息并调用相应的处理函数"""
        while self.running:
            try:
                if self.ser.in_waiting:
                    data = self.ser.readline()
                    if data:
                        message = data.decode('utf-8', errors='ignore').strip()
                        
                        print(f"\n[UARTFlask 接收] {message}")
                        
                        # 检查是否有等待响应的发送操作
                        if self._send_response_event.is_set() or self._async_response_ready.is_set():
                            # 这是一个响应消息，传递给等待的发送方法
                            print(f"[UARTFlask 识别] 这是一个响应消息，传递给等待的发送方法")
                            
                            # 传递给同步send方法
                            if self._send_response_event.is_set():
                                self._send_response = message
                                self._send_response_event.clear()
                            
                            # 传递给异步async_send方法
                            if self._async_response_ready.is_set():
                                self._async_response = message
                                self._async_response_ready.set()
                            
                            # 不处理为新的请求消息
                            continue
                        else:
                            # 这是一个请求消息，查找匹配的路由处理函数
                            handler = self.routes.get(message, self.default_handler)
                            
                            if handler:
                                try:
                                    # 调用处理函数获取响应
                                    response = handler(message)
                                    # 发送响应
                                    self.ser.write((response + '\n').encode('utf-8'))
                                    print(f"[UARTFlask 发送响应] {response}")
                                except Exception as e:
                                    print(f"[UARTFlask 处理错误] {e}")
                                    error_response = f"ERROR: {e}"
                                    self.ser.write((error_response + '\n').encode('utf-8'))
                                    print(f"[UARTFlask 发送错误响应] {error_response}")
                            else:
                                # 没有匹配的处理函数，不发送响应
                                print(f"[UARTFlask 无匹配] 没有匹配的路由处理函数，不发送响应")
            except Exception as e:
                print(f"\n[UARTFlask 接收错误] {e}")
                break
    
    def send(self, message: str) -> Optional[str]:
        """发送消息并等待响应
        
        Args:
            message: 要发送的消息
        
        Returns:
            接收到的响应内容，超时或错误时返回None
        """
        try:
            # 重置响应状态
            self._send_response = None
            
            # 发送消息
            self.ser.write((message + '\n').encode('utf-8'))
            print(f"[UARTFlask 发送] {message}")
            
            # 设置等待响应的标记
            self._send_response_event.set()
            
            # 等待响应
            start_time = time.time()
            while time.time() - start_time < self.timeout:
                if not self._send_response_event.is_set():
                    # 收到响应
                    return self._send_response
                time.sleep(0.1)  # 短暂休眠，减少CPU占用
            
            # 超时，清除标记
            self._send_response_event.clear()
            print(f"[UARTFlask 发送超时] 未收到响应")
            return None
        except Exception as e:
            # 发生错误，清除标记
            self._send_response_event.clear()
            print(f"[UARTFlask 发送错误] {e}")
            return None
    
    async def async_send(self, message: str) -> Optional[str]:
        """异步发送消息并等待响应
        
        Args:
            message: 要发送的消息
        
        Returns:
            接收到的响应内容，超时或错误时返回None
        """
        try:
            # 重置响应状态
            self._async_response = None
            self._async_response_ready.clear()
            
            # 发送消息
            self.ser.write((message + '\n').encode('utf-8'))
            print(f"[UARTFlask 异步发送] {message}")
            
            # 异步等待响应
            try:
                await asyncio.wait_for(self._async_response_ready.wait(), timeout=self.timeout)
                return self._async_response
            except asyncio.TimeoutError:
                print(f"[UARTFlask 异步发送超时] 未收到响应")
                return None
        except Exception as e:
            print(f"[UARTFlask 异步发送错误] {e}")
            return None
    
    def run(self):
        """持续运行UARTFlask服务，直到调用stop方法或收到KeyboardInterrupt"""
        try:
            print("UARTFlask 服务已启动，开始持续监听...")
            print("按 Ctrl+C 停止服务")
            
            # 持续运行，直到self.running变为False
            while self.running:
                time.sleep(0.5)  # 短暂休眠，减少CPU占用
        except KeyboardInterrupt:
            print("\n收到中断信号，正在停止服务...")
            self.stop()
        except Exception as e:
            print(f"\n运行错误: {e}")
            self.stop()
    
    def stop(self):
        """停止UARTFlask服务"""
        self.running = False
        self.ser.close()
        self.recv_thread.join(timeout=1.0)
        print("UARTFlask 服务已停止")


# 示例用法
if __name__ == "__main__":
    # 创建UARTFlask实例
    app = UARTFlask()
    
    # 注册路由处理函数
    @app.route("hello")
    def handle_hello(msg: str) -> str:
        return "HELLO_ACK"
    
    @app.route("command")
    def handle_command(msg: str) -> str:
        return "COMMAND_RECEIVED"
    
    # 注册默认处理函数
    @app.default
    def handle_default(msg: str) -> str:
        return f"DEFAULT_RESPONSE: {msg}"
    
    # 示例1：发送消息并获取响应（短暂运行）
    try:
        response1 = app.send("hello")
        print(f"[示例] 收到响应: {response1}")
        
        # response2 = app.send("command")
        # print(f"[示例] 收到响应: {response2}")
        
        # response3 = app.send("unknown")
        # print(f"[示例] 收到响应: {response3}")
    finally:
        pass
        # app.stop()
    
    # 示例2：持续监听（取消上面注释，注释下面一行即可运行示例1）
    app.run()
