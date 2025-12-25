import serial
import serial.tools.list_ports
import time
from typing import List, Dict, Callable, Optional

class SerialPortMonitor:
    """串口监控器，用于检测串口的插入和拔出"""
    
    def __init__(self, callback: Optional[Callable[[str, List[Dict]], None]] = None):
        """
        初始化串口监控器
        
        Args:
            callback: 当串口状态变化时的回调函数，接收操作类型('add'/'remove')和端口列表
        """
        self.previous_ports = set()
        self.callback = callback
    
    @staticmethod
    def get_ports_info() -> List[Dict]:
        """
        获取当前所有可用串口的详细信息
        
        Returns:
            串口信息列表，每个元素包含设备、描述、VID和PID等信息
        """
        ports_info = []
        for port in serial.tools.list_ports.comports():
            port_dict = {
                'device': port.device,
                'name': port.name,
                'description': port.description,
                'hwid': port.hwid,
                'vid': port.vid,
                'pid': port.pid,
                'serial_number': port.serial_number,
                'location': port.location,
                'manufacturer': port.manufacturer,
                'product': port.product
            }
            ports_info.append(port_dict)
        return ports_info
    
    @staticmethod
    def is_port_connected(port_name: str) -> bool:
        """
        检查特定串口是否已连接
        
        Args:
            port_name: 串口名称，如'COM3'或'/dev/ttyUSB0'
            
        Returns:
            如果串口已连接返回True，否则返回False
        """
        ports = serial.tools.list_ports.comports()
        return any(p.device == port_name or p.name == port_name for p in ports)
    
    def update(self):
        """
        更新串口状态，检测是否有串口插入或拔出
        
        Returns:
            如果有串口状态变化返回True，否则返回False
        """
        current_ports = {p.device for p in serial.tools.list_ports.comports()}
        
        # 检测新增的串口
        added_ports = current_ports - self.previous_ports
        if added_ports and self.callback:
            self.callback('add', [p for p in self.get_ports_info() if p['device'] in added_ports])
        
        # 检测移除的串口
        removed_ports = self.previous_ports - current_ports
        if removed_ports and self.callback:
            # 对于已移除的端口，我们只能提供设备名称
            removed_info = [{'device': port} for port in removed_ports]
            self.callback('remove', removed_info)
        
        # 更新端口状态
        has_changed = added_ports or removed_ports
        self.previous_ports = current_ports
        return has_changed
    
    def run_monitor(self, interval: float = 1.0):
        """
        启动串口监控，定期检查串口状态
        
        Args:
            interval: 检查间隔时间（秒）
        """
        print(f"开始监控串口状态变化，按Ctrl+C停止...")
        try:
            while True:
                self.update()
                time.sleep(interval)
        except KeyboardInterrupt:
            print("串口监控已停止")
    
    def try_connect_port(self, port_name: str, baudrate: int = 9600, timeout: float = 1.0) -> bool:
        """
        尝试连接到特定串口，用于验证串口是否可用
        
        Args:
            port_name: 串口名称
            baudrate: 波特率
            timeout: 超时时间
            
        Returns:
            如果成功连接返回True，否则返回False
        """
        try:
            with serial.Serial(port=port_name, baudrate=baudrate, timeout=timeout) as ser:
                return ser.is_open
        except (serial.SerialException, FileNotFoundError):
            return False

# 使用示例
def port_change_callback(action: str, ports: List[Dict]):
    """串口变化回调函数"""
    for port in ports:
        if action == 'add':
            print(f"串口已插入: {port['device']} - {port['description']}")
        else:
            print(f"串口已拔出: {port['device']}")

# 使用方法示例
if __name__ == "__main__":
    # 初始化监控器
    monitor = SerialPortMonitor(callback=port_change_callback)
    
    # 检查特定串口是否连接
    port_to_check = "COM3"  # 根据需要修改
    print(f"串口 {port_to_check} 连接状态: {monitor.is_port_connected(port_to_check)}")
    
    # 尝试连接串口
    print(f"尝试连接 {port_to_check}: {monitor.try_connect_port(port_to_check)}")
    
    # 获取所有可用串口
    print("\n当前可用串口:")
    for port in monitor.get_ports_info():
        print(f"- {port['device']}: {port['description']}")
    
    # 启动监控
    monitor.run_monitor()