from quart import Quart
import threading
from .controllers import create_routes, bind_get_request, bind_set_request
from .utils import async_scheduler, get_pid_object, unit_convert, run_async_scheduler, get_global_config, set_timeout
from .models import ControlMode, PluginManager, SnmpAPP, FileStore, ModbusTcpClient, ModbusSerialClient, ModbusClientsManager, MBServerApp, AlarmLog, SerialPortMonitor
from .models.Emiter import emiter
from typing import Dict, List

alarm_log = AlarmLog()

modbus_client_manager = ModbusClientsManager() 

plugin_manager = PluginManager()

setting_object = FileStore("app/configuration/settings.json", "app/configuration/default.json")
setting_config = setting_object.config

fan_pid = get_pid_object(setting_object.config["PIDControl"]["Fan"], "Fan", setting_object.config["TargetConfig"]["TargetTemperature"])
flow_pid = get_pid_object(setting_object.config["PIDControl"]["Flow"], "Flow", setting_object.config["TargetConfig"]["TargetFlow"])
pressure_pid = get_pid_object(setting_object.config["PIDControl"]["Pressure"], "Pressure", setting_object.config["TargetConfig"]["TargetPressureDiff"])

# 监听配置文件变化, 变化后更新pid
@setting_object.change()
def setting_change(config):
    flow_pid_config = config["PIDControl"]["Flow"]
    pressure_pid_config = config["PIDControl"]["Pressure"]
    fan_pid_config = config["PIDControl"]["Fan"]
    fan_pid.change_option({
        "Kp": fan_pid_config["Kp"],
        "Ki": fan_pid_config["Ki"],
        "Kd": fan_pid_config["Kd"],
        "Dt": unit_convert(fan_pid_config['Dt'], fan_pid_config['Unit']),
        "taget_value": config["TargetConfig"]["TargetFan"],
    })
    flow_pid.change_option({
        "Kp": flow_pid_config["Kp"],
        "Ki": flow_pid_config["Ki"],
        "Kd": flow_pid_config["Kd"],
        "Dt": unit_convert(flow_pid_config['Dt'], flow_pid_config['Unit']),
        "taget_value": config["TargetConfig"]["TargetFlow"],
    })
    pressure_pid.change_option({
        "Kp": pressure_pid_config["Kp"],
        "Ki": pressure_pid_config["Ki"],
        "Kd": pressure_pid_config["Kd"],
        "Dt": unit_convert(pressure_pid_config['Dt'], pressure_pid_config['Unit']),
        "taget_value": config["TargetConfig"]["TargetPressureDiff"],
    })

@emiter.on('modbus_client_write')
def modbus_client_write(write_method: str, address: int, values: List[int], device_id: int = 1):
    mb_client = modbus_client_manager.get_connected_client()
    if not mb_client:
        print("未连接Modbus客户端")
        return
    return mb_client.write(write_method, address, values, device_id)

@emiter.on('modbus_client_read')
def modbus_client_read(read_method: str, address: int, count: int = 1, device_id: int = 1):
    mb_client = modbus_client_manager.get_connected_client()
    if not mb_client:
        print("未连接Modbus客户端")
        return None
    return mb_client.read(read_method, address, count, device_id)
    
@emiter.on('plugin_control')
def plugin_control(name: str, values: Dict, id: str = None):
    plugin = plugin_manager.get_plugin_by_name(name)
    if not plugin:
        return
    try:
        if not id == None:
            valid, result = plugin.validate_query(id) # 校验查询参数是否合法
            if not valid:
                return result
        valid, result = plugin.validate_body(values)
        if not valid:
            return result
        success, res = plugin.write_modbus(values, id)
        if not success:
            return res
        return True
    except Exception as e:
        return "异常错误: " + str(e)

@emiter.on('plugin_control_by_index')
def plugin_control_by_index(index: int, address: int, values: Dict = None):
    plugin = plugin_manager.get_plugin_by_index(index)
    if not plugin:
        return '未找到索引为{}的插件'.format(index)
    try:
        write_address, write_method = plugin._address_map.get(address, (None, None))
        if not write_address:
            return '未找到地址为{}的插件'.format(write_address)
        if not write_method:
            return '未找到地址为{}的插件的写入方法'.format(write_address)
        emiter.emit('modbus_client_write', write_method, write_address, values)
        return True
    except Exception as e:
        print('插件控制异常', e)
        return "异常错误: " + str(e)

_is_update_date = False # 是否更新插件数据

system_info = {
    "run": False,
}

@emiter.on('change_system_run_state')
def change_system_run_state(run_state: bool):
    if system_info['run'] == run_state:
        return False
    system_info['run'] = run_state
    emiter.emit('on_change_system_run_state', run_state)
    if run_state:
        plugin_manager.system_run()
    else:
        plugin_manager.system_stop()
    
    return True

def create_quart_app(config, controller=None):
    app = Quart(__name__)

    # 日志配置
    import logging
    from logging.handlers import RotatingFileHandler
    import os
    if not os.path.exists('logs'):
        os.mkdir('logs')
    file_handler = RotatingFileHandler('logs/app.log', maxBytes=10240, backupCount=10)
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
    ))
    file_handler.setLevel(logging.INFO)
    app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)
    # app.logger.info('Redfish API startup')

    # # 存储控制器实例以便路由访问
    # app.config['CONTROLLER'] = controller

    # 使用before_serving钩子在应用启动后启动异步任务
    @app.before_serving
    async def start_async_tasks():
        # 配置前端路由
        create_routes(app)
        init_modbus_clients(config)

        def run_update_plugin_data():
            global _is_update_date
            if _is_update_date:
                plugin_manager.update_plugin_data()

        threading.Thread(target=run_async_scheduler, daemon=True, name='Plugin-Update', args=(async_scheduler, run_update_plugin_data, 2)).start()

        plugin_manager.init_plugins()
        run_snmp_app(config)
        run_mb_server_app(config)

        pid_controllers = {
            'fan_pid': fan_pid,
            'flow_pid': flow_pid,
            'pressure_pid': pressure_pid
        }
        # 初始化控制模式
        app.control_mode = ControlMode(
            app, 
            plugin_manager=plugin_manager, 
            pid_controllers=pid_controllers, 
            option={"mode": 0, "interval": 5}
        ) # 创建控制模式实例并注册到app
        
    # 使用after_serving钩子在应用停止时清理资源
    @app.after_serving
    async def cleanup_on_shutdown():
        # 取消插件数据更新任务
        global _is_update_date
        _is_update_date = False
        print("插件数据更新任务已取消")
        
        # 清理Modbus客户端连接
        print('关闭Modbus客户端连接')
        modbus_client_manager.close()

        # 停止SNMP应用
        if hasattr(app, 'snmp_app'):
            app.snmp_app.stop()

    # http_config = global_config['http']
    # app.run(host=http_config['host'], port=http_config['port'], debug=False)
    return app

def create_snmp_app():
    snmp_app = SnmpAPP()

    # 注册处理函数
    @snmp_app.oid('1.3.6.1.2.1.1.3.0')
    def getSystemInfo():
        return '0'

    @snmp_app.oid("1.3.6.1.2.1.1.1.0")
    def getFanData():
        plugin = plugin_manager.get_plugin_by_name('Pumps')
        data = plugin.sensors['1']._format_data('DutyCycle')
        return data

    bind_get_request(snmp_app) # 绑定 GET GETNEXT 请求处理函数
    bind_set_request(snmp_app) # 绑定 SET 请求处理函数

    return snmp_app

def run_snmp_app(config):
    snmp_app = create_snmp_app()
    snmp_config = config['snmp']
    if not snmp_config['enable']:
        return

    def run_snmp_app():
        snmp_app.run_with_thread(host=snmp_config['host'], port=snmp_config['port'], community=snmp_config['community'])
    # 创建并启动SNMP应用线程
    snmp_thread = threading.Thread(target=run_snmp_app, daemon=True, name='SNMP-App')
    snmp_thread.start()

def create_mb_server_app():
    mb_server_app = MBServerApp(
        address_length=4096,
        identity_info_name={
            'VendorName': "CDU-20U",
            'ProductCode': "CDU-20U",
            'VendorUrl': "https://www.cdu.com",
            'ProductName': "CDU-20U",
        },
    )

    @mb_server_app.add_event_listener('read')
    def on_read(event_name, address, result):
        print(f"读取事件: {event_name}, 地址: {address}, 结果: {result}")

    @mb_server_app.add_event_listener('write')
    def on_write(event_name, address, value):
        # print(f"写入事件: {event_name}, 地址: {address}, 值: {value}")
        pass


    return mb_server_app

def run_mb_server_app(config):
    global _global_mb_server_app
    mb_server_app = create_mb_server_app()
    _global_mb_server_app = mb_server_app  # 保存全局引用以便清理时停止
    
    # 获取配置
    mb_server_config = config.get('modbus_server', {})
    

    tcp_config = mb_server_config.get('tcp', {})
    serial_config = mb_server_config.get('serial', {})
    
    # 处理串口端口自动检测
    serial_port = serial_config.get('port', 'auto')
    if serial_port == 'auto':
        try:
            ports = SerialPortMonitor.get_ports_info()
            if ports:
                serial_config['port'] = ports[0]
                print(f"自动检测到串口: {serial_config.get('port', 'auto')}")
            else:
                print("警告: 未找到可用的串口设备")
                serial_config['port'] = None  # 设为None表示不启动串口服务器
        except Exception as e:
            print(f"串口自动检测失败: {e}")
            serial_config['port'] = None
    else:
        is_connected = SerialPortMonitor.is_port_connected(serial_port)

        if not is_connected:
            print(f"警告: 串口 {serial_port} 未连接")
            serial_config['port'] = None  # 设为None表示不启动串口服务器
    
    def run_dual_servers():
        # 使用新方法在同一线程中运行TCP和Serial服务器
        # print(f"准备启动服务器: TCP={tcp_config}, Serial={serial_config}")
        # if tcp_config['enable'] and serial_config['enable']:
        #     mb_server_app.run_servers_together(tcp_config, serial_config)
        if tcp_config['enable']:
            mb_server_app.run_tcp_server(host=tcp_config['host'], port=tcp_config['port'])
        elif serial_config['enable']:
            mb_server_app.run_serial_server(port=serial_config['port'], baudrate=serial_config['baudrate'], timeout=serial_config['timeout'])
    
    # 创建并启动Modbus双服务器应用线程
    mb_server_thread = threading.Thread(target=run_dual_servers, daemon=True, name='MB-Dual-Servers')
    mb_server_thread.start()
    
    @emiter.on('mb_server_set_values')
    def on_set_values(data_type, address, values):
        # print(f"写入事件: {data_type}, 地址: {address}, 值: {values}")
        if isinstance(values, int):
            values = [values]
        mb_server_app.set_values(data_type, address, values)

def init_modbus_clients(config):
    modbus_client_config = config['modbus_client']
    tcp_config = modbus_client_config['tcp']
    serial_config = modbus_client_config['serial']
    if not tcp_config['enable'] and not serial_config['enable']:
        return
    # 初始化TCP客户端
    if tcp_config['enable']:
        TCP_client = ModbusTcpClient(host=tcp_config['host'], port=tcp_config['port'], timeout=tcp_config['timeout'])
        modbus_client_manager.add_client(TCP_client)
    # 初始化RTU客户端
    if serial_config['enable']:
        RTU_client = ModbusSerialClient(port=serial_config['port'], baudrate=serial_config['baudrate'], timeout=serial_config['timeout'])
        modbus_client_manager.add_client(RTU_client)

    @emiter.on("modbus_connected_change")
    def connected_change(is_connected: bool):
        global _is_update_date
        _is_update_date = is_connected # 当Modbus连接建立时, 启动插件数据更新任务
        if is_connected:
            print('Modbus连接已建立, 启动插件数据更新任务')
        else:
            print('Modbus连接已断开, 取消插件数据更新任务')

    modbus_client_manager.init_finish()
