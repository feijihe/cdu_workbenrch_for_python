from app.models.MBServerApp import MBServerApp
from .models import ModbusTcpClient, ModbusSeriaClient, ModbusClientsManager, PluginManager, FileStore
import threading
from .utils import async_scheduler, run_async_scheduler

MODBUS_TCP_HOST = '192.168.1.150'
MODBUS_TCP_PORT = 5000

MODBUS_RTU_PORT = 'COM3'
MODBUS_RTU_BAUDRATE = 115200

MODBUS_CLIENT_TIMEOUT = 4

_is_update_date = False # 是否更新插件数据

modbus_client_manager = ModbusClientsManager()
plugin_manager = PluginManager()

setting_object = FileStore("app/configuration/config.json", "app/configuration/default.json")

def create_app():
    app = MBServerApp(
        address_length=4096,
        identity_info_name={
            'VendorName': "CDU-20U",
            'ProductCode': "CDU-20U",
            'VendorUrl': "https://www.cdu.com",
            'ProductName': "CDU-20U",
        },
    )

    @app.add_event_listener('read')
    def on_read(event_name, address, result):
        print(f"读取事件: {event_name}, 地址: {address}, 结果: {result}")


    @app.before_serving
    async def before_serving():
        print('========================', 'after_serving')
        TCP_client = ModbusTcpClient(host=MODBUS_TCP_HOST, port=MODBUS_TCP_PORT, timeout=MODBUS_CLIENT_TIMEOUT)
        modbus_client_manager.add_client('TCP', TCP_client)
        RTU_client = ModbusSeriaClient(port=MODBUS_RTU_PORT, baudrate=MODBUS_RTU_BAUDRATE, timeout=MODBUS_CLIENT_TIMEOUT)
        modbus_client_manager.add_client('RTU', RTU_client)
        
        # modbus_client_manager.add_client_finish()

        def run_update_plugin_data():
            print('run_update_plugin_data')
            global _is_update_date
            if _is_update_date:
                plugin_manager.update_plugin_data()

        print('注册插件数据更新任务')
        threading.Thread(target=run_async_scheduler, daemon=True, name='Plugin-Update', args=(async_scheduler, run_update_plugin_data, 2)).start()
        
        @modbus_client_manager.on_connected_change()
        async def connected_change(is_connected: bool):
            global _is_update_date
            _is_update_date = is_connected # 当Modbus连接建立时, 启动插件数据更新任务
            if is_connected:
                print('Modbus连接已建立, 启动插件数据更新任务')
            else:
                print('Modbus连接已断开, 取消插件数据更新任务')

        modbus_client_manager.connect()

        from app.models.plugins import Fan, Pump, Pressure, Flow, Temperature

        plugin_manager.register_plugin(Fan())
        plugin_manager.register_plugin(Pump())
        plugin_manager.register_plugin(Pressure())
        plugin_manager.register_plugin(Flow())
        plugin_manager.register_plugin(Temperature())
        plugin_manager.register_finish() # 插件注册完成

        plugin_manager._update_merge_config()

    return app
