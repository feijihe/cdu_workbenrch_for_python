from ModbusClient.ModbusSerialClient import ModbusSerialClient
from MBServerApp import MBServerApp
from typing import Optional

class Redundancy:
    async def __init__(self, config):
        self.config = config
        self.identity = self.config['identity']
        self.serial_config = {
            'port': self.config['port'],
            'baudrate': self.config['baudrate'],
            'timeout': self.config['timeout'],
            'data_bits': self.config['data_bits'],
            'parity': self.config['parity'],
            'stop_bits': self.config['stop_bits'],
        }
        self.client: Optional[ModbusSerialClient] = None
        self.server: Optional[MBServerApp] = None
        if self.identity == 'master':
            await self.create_server()
        else:
            self.create_client()

    async def change_identity(self, identity):
        self.config['identity'] = identity
        if identity == 'master':
            self.create_client()
            if self.server:
                await self.server.stop_server()
        else:
            await self.create_server()

    def init_client(self):
        self.create_client()
        self.query_master_state()

    def query_master_state(self):
        if self.client is None:
            return False
        if not self.client.connected:
            return False

        result = self.client.read(read_method='read_coils', address=0, count=1)
        print('result =', result)
        return self.config['identity'] == 'master'

    def connect_master(self):

        pass

    def disconnect_slave(self):
        pass

    def connect_slave(self):
        pass

    def create_client(self):
        """创建Modbus客户端"""
        if self.client:
            self.client.close()
        self.client = ModbusSerialClient(
            port=self.serial_config['port'], 
            baudrate=self.serial_config['baudrate'], 
            timeout=self.serial_config['timeout'], 
            data_bits=self.serial_config['data_bits'], 
            parity=self.serial_config['parity'], 
            stop_bits=self.serial_config['stop_bits']
        )

        self.client.connect()

    async def create_server(self):
        mb_server = MBServerApp(100, {
            'VendorName': "CDU-150KW-2-redundancy",
            'ProductCode': "CDU-150KW-2-redundancy",
            'VendorUrl': "https://www.cdu.com",
            'ProductName': "CDU-150KW-2-redundancy",
        })
        self.server = mb_server
        await mb_server.run_serial_server(port=self.serial_config['port'], baudrate=self.serial_config['baudrate'], timeout=self.serial_config['timeout'])
        
        return mb_server
