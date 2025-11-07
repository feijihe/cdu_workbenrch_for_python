import asyncio
import threading
# from pymodbus.client import ModbusTcpClient
from .ModbusTcpClient import ModbusTcpClient
from app.models.Emiter import emiter

class ModbusClientsManager:
    def __init__(self):
        self.clients: dict[str, ModbusTcpClient] = {}
        self._default_client_name = ''
        self._current_client_name = ''
        self.last_connected = False
        self.on_connected_change_callback = None
        self.last_connected_client = None
        self._default_client = None
        self._closed = False  # 标记是否已关闭
    
    @property
    def current_client(self):
        if self.last_connected_client and self.last_connected_client.connected:
            return self.last_connected_client

        self.last_connected_client = self.get_connected_client()
        return self.last_connected_client

    @property
    def connected(self):
        for name, client in self.clients.items():
            if name == self._default_client_name and not client.connected:
                client._connect()
                if client._connect():
                    self._current_client_name = name
                    print(f'Modbus client switch to: {name}')
                    return True
                
            if client.connected:
                self._current_client_name = name
                return True
        return False

    def connect(self):
        def _connect():
            for name, client in self.clients.items():
                if not client.connected:
                    if client._connect():
                        self._current_client_name = name
                        self.last_connected_client = client
                        return True
                else:
                    return True
            return False
        
        is_connected = _connect()

        if is_connected != self.last_connected:
            self._change_last_connected(is_connected)
        return is_connected

    def add_client(self, client: ModbusTcpClient):
        """Add a modbus client to the manager.
        Args:
            name (str): The name of the client.
            client (ModbusClient): The modbus client instance.
        """
        # 设置默认客户端，默认是第一个添加的客户端
        if self._default_client == None:
            self._default_client = client
        print(f'Add modbus client: {client.name}')
        if client.name in self.clients:
            raise ValueError(f"Client name '{client.name}' already exists.")
        self.clients[client.name] = client
        # client._connect()
        if not self.connected:
            self.last_connected_client = self.get_connected_client()

    def get_client(self, name):
        return self.clients.get(name, None)
    
    def remove_client(self, name):
        if name in self.clients:
            del self.clients[name]

    def get_connected_client(self):
        for name, client in self.clients.items():
            if client.connected:
                self._current_client_name = name
                return client
        if self.last_connected:
            self._change_last_connected(False)
        return None

    def close(self):
        """关闭所有客户端连接并停止检查线程"""
        self._closed = True  # 标记为已关闭，停止检查线程
        for name, client in self.clients.items():
            try:
                client.close()
                print(f'Close modbus client: {name}')
            except Exception as e:
                print(f'关闭客户端 {name} 时出错: {e}')

    # 装饰器
    def on_connected_change(self):
        def callback(func):
            self.on_connected_change_callback = func
        return callback

    def _change_last_connected(self, connected):
        print('connected: ', connected)
        """Run the connected change callback if it exists."""
        self.last_connected = connected
        if not connected:
            self.last_connected_client = None
        # global emiter
        emiter.emit("modbus_connected_change", connected)
        # if self.on_connected_change_callback:
        #     try:
        #         loop = asyncio.get_event_loop()
        #         if loop.is_running():
        #             # 如果事件循环已在运行，创建一个任务
        #             loop.create_task(self.on_connected_change_callback(connected))
        #         else:
        #             # 如果事件循环未运行，直接运行异步方法
        #             loop.run_until_complete(self.on_connected_change_callback(connected))
        #     except RuntimeError:
        #         # 如果没有事件循环，创建一个新的
        #         asyncio.run(self.on_connected_change_callback(connected))


    # modbus客户端添加完后调用， 开始检查链接状态
    def init_finish(self):
        from app.utils import run_async_scheduler, async_scheduler
        self.connect()
        threading.Thread(target=run_async_scheduler, daemon=True, name='check-connect', args=(async_scheduler, self.check_connected, 2)).start()

    # 检查链接状态， 如果链接失败， 则尝试重新连接
    def check_connected(self):
        # 如果已关闭，不再检查连接
        if self._closed:
            return
        
        connected = False
        if not self._default_client.connected:
            if self._default_client._connect():
                connected = True

        for name, client in self.clients.items():
            # 如果已关闭，停止检查
            if self._closed:
                return
            if client == self._default_client and  client.connected:
                connected = True
                break
            if not client.connected:
                print(f'{name} client is not connected, try to connect.')
                if client._connect():
                    connected = True
                    # 使用默认客户端
                    if client == self._default_client:
                        print(f'Current client is {name} client.')
                        self._current_client_name = name
                        self.last_connected_client = client
                    break
            else:
                connected = True
        if connected != self.last_connected:
            self._change_last_connected(connected)
