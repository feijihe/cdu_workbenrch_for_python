import serial
import threading
import time
import asyncio

class UARTBridge:
    def __init__(self, port='/dev/com1', baudrate=9600, timeout=1, retry_count=3, response_callback=None):
        self.ser = serial.Serial(
            port=port,
            baudrate=baudrate,
            timeout=timeout  # 增加超时时间，便于等待确认
        )
        self.timeout = timeout
        self.running = True
        self.retry_count = retry_count
        self.ack_received = False
        self.ack_lock = threading.Lock()
        # 响应回调函数，用于自定义响应内容
        self.response_callback = response_callback
        
        # 用于保存接收到的响应内容
        self.received_response = None
        self.response_lock = threading.Lock()
        # 用于异步等待响应的事件
        self.response_event = asyncio.Event()
        
        print(f"串口 {port} 已打开，波特率 {baudrate}")
    
    def receiver(self):
        """接收线程函数，包含确认回复机制"""
        while self.running:
            try:
                if self.ser.in_waiting:
                    data = self.ser.readline()
                    if data:
                        message = data.decode('utf-8', errors='ignore').strip()
                        
                        # 检查是否是确认消息
                        if message == "ACK":
                            with self.ack_lock:
                                self.ack_received = True
                                print(f"\n[系统] 收到确认信号")
                        else:
                            print(f"\n[接收] {message}")
                            
                            # 保存接收到的响应内容
                            with self.response_lock:
                                self.received_response = message
                            # 设置事件，通知异步send方法
                            self.response_event.set()
                            
                            # 生成响应内容
                            if self.response_callback:
                                # 使用自定义回调函数生成响应
                                response = self.response_callback(message)
                            else:
                                # 默认响应为ACK
                                response = "ACK"
                            
                            # 发送响应消息
                            self.ser.write((response + '\n').encode('utf-8'))
                            print(f"[发送响应] {response}")
            except Exception as e:
                print(f"\n接收错误: {e}")
                break
    
    def sender(self, message):
        """发送用户输入，包含确认等待机制"""
        try:
            while self.running:
                if message.lower() == 'exit':
                    break
                
                success = False
                for i in range(self.retry_count):
                    # 发送消息
                    self.ser.write((message + '\n').encode('utf-8'))
                    print(f"\n[系统] 第 {i+1}/{self.retry_count} 次发送: {message}")
                    
                    # 等待确认
                    start_time = time.time()
                    with self.ack_lock:
                        self.ack_received = False
                    
                    while time.time() - start_time < self.timeout:
                        with self.ack_lock:
                            if self.ack_received:
                                success = True
                                break
                        time.sleep(0.1)  # 短暂休眠，减少CPU占用
                    
                    if success:
                        break
                
                if success:
                    print(f"[系统] 消息发送成功，已确认")
                else:
                    print(f"[系统] 消息发送失败，未收到确认")
        except KeyboardInterrupt:
            pass
    
    async def async_send(self, message):
        """异步发送消息并等待响应内容"""
        try:
            if message.lower() == 'exit':
                return None
            
            for i in range(self.retry_count):
                # 重置响应事件和响应内容
                self.response_event.clear()
                with self.response_lock:
                    self.received_response = None
                
                # 发送消息
                self.ser.write((message + '\n').encode('utf-8'))
                print(f"\n[系统] 异步发送 - 第 {i+1}/{self.retry_count} 次: {message}")
                
                try:
                    # 等待响应，超时时间为self.timeout
                    await asyncio.wait_for(self.response_event.wait(), timeout=self.timeout)
                    
                    # 获取响应内容
                    with self.response_lock:
                        response = self.received_response
                    
                    if response:
                        print(f"[系统] 异步发送成功，收到响应: {response}")
                        return response
                except asyncio.TimeoutError:
                    print(f"[系统] 异步发送超时，正在重试...")
                    continue
            
            print(f"[系统] 异步发送失败，已重试 {self.retry_count} 次")
            return None
        except Exception as e:
            print(f"[系统] 异步发送错误: {e}")
            return None
    
    def run(self):
        # 启动接收线程
        recv_thread = threading.Thread(target=self.receiver)
        recv_thread.daemon = True
        recv_thread.start()
        
        # 主线程处理发送
        self.sender("hello")
        
        # 清理
        self.running = False
        self.ser.close()
        print("程序退出")
    
    async def async_run_example(self):
        """异步运行示例，展示如何使用async_send方法"""
        # 启动接收线程
        recv_thread = threading.Thread(target=self.receiver)
        recv_thread.daemon = True
        recv_thread.start()
        
        try:
            # 异步发送消息并等待响应
            response1 = await self.async_send("hello")
            print(f"[示例] 收到响应1: {response1}")
            
            # 异步发送另一条消息
            response2 = await self.async_send("command test")
            print(f"[示例] 收到响应2: {response2}")
            
        finally:
            # 清理
            self.running = False
            self.ser.close()
            print("异步程序退出")

if __name__ == "__main__":
    # 示例：自定义响应内容的回调函数
    def custom_response(message):
        """自定义响应逻辑示例"""
        if message == "hello":
            return "HELLO_ACK"
        elif message.startswith("command"):
            return f"COMMAND_RECEIVED: {message.split()[1]}"
        else:
            return f"CUSTOM_ACK: {message}"
    
    # 同步版本示例
    # 使用自定义响应回调创建UARTBridge实例
    # bridge = UARTBridge(response_callback=custom_response)
    # bridge.run()
    
    # 默认使用ACK响应的同步示例
    # bridge = UARTBridge()
    # bridge.run()
    
    # 异步版本示例
    async def main():
        # 创建UARTBridge实例，可选择使用自定义响应回调
        # bridge = UARTBridge(response_callback=custom_response)
        bridge = UARTBridge()
        await bridge.async_run_example()
    
    # 运行异步主函数
    # asyncio.run(main())
    
    # 默认运行同步版本（注释掉上面两行，取消下面注释即可运行异步版本）
    bridge = UARTBridge()
    bridge.run()