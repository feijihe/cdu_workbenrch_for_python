from typing import Optional
from pymodbus.client import ModbusTcpClient as BaseModbusTcpClient
from .utils import read_handler, write_handler


class ModbusTcpClient(BaseModbusTcpClient):
    name = 'TCP'
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.last_connected = False
        self._retry_task = None  # 重试任务引用
        # self._connect()

    def _connect(self) -> bool:
        """Connect to the modbus server.
        Returns:
            bool: True if connection is successful, False otherwise.
        """
        # 检查是否已连接
        if self.connected:
            return True
        try:
            is_success = super().connect()
            if is_success != self.last_connected:
                self.last_connected = is_success
            if is_success:
                print(f'Modbus {self.name}连接成功')
            return is_success
        except Exception as e:
            print(f"连接Modbus服务器失败: {e}")
            return False
    
    def read(self, read_method: str, address: int, count: int, device_id: Optional[int] = None):
        return read_handler(self, read_method, address, count, device_id)
    
    def write(self, write_method: str, address: int, values, device_id: Optional[int] = None, verify_write=False):
        return write_handler(self, write_method, address, values, device_id, verify_write)

    def close(self):
        """关闭Modbus客户端连接"""
        if hasattr(self, '_retry_task') and self._retry_task:
            try:
                self._retry_task.cancel()
            except Exception as e:
                print(f"取消重连任务失败: {str(e)}")
        super().close()
