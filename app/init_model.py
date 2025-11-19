from app.models.Emiter import emiter
from app.models import ModbusClientsManager, PluginManager
from typing import Dict, List
import threading

def init_plugin_manager():
    """初始化插件管理器"""
    # from .models.plugins.PluginManager import PluginManager
    plugin_manager = PluginManager()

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
        from app import system_info
        
        if not system_info.get('run'):
            print('系统未运行')
            return False
        if index < 100:
            plugin = plugin_manager.get_plugin_by_index(index * 10)
        else:
            plugin = plugin_manager.get_plugin_by_index(index)
        if not plugin:
            print('未找到索引为{}的插件'.format(index))
            return False
        if address == (plugin.index / 10): 
            return plugin.write_modbus({'DutyCycle': values[0]}) # 批量写入
        try:
            write_address, write_method, sensor = plugin._address_map.get(address, (None, None, None))
            if not write_address:
               print('未找到地址为{}的插件'.format(write_address))
               return False
            if not write_method:
                print('未找到地址为{}的插件的写入方法'.format(write_address))
                return False
            if not sensor:
                print('未找到地址为{}的插件的传感器'.format(write_address))
                return False
            # emiter.emit('modbus_client_write', write_method, write_address, values)
            return plugin.write_modbus({'DutyCycle': values[0]}, sensor.name) # 单个写入
        except Exception as e:
            print('插件控制异常', e)
            return False

    return plugin_manager

def init_modbus_client_manager():
    """初始化Modbus客户端管理器"""
    from .models import ModbusClientsManager
    modbus_client_manager = ModbusClientsManager()
    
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

    return modbus_client_manager

def init_modbus_server(config, control_mode_config):
    """初始化Modbus服务器"""
    from .models import MBServerApp, SerialPortMonitor
    mb_server_app = MBServerApp(
        address_length=65535,
        identity_info_name={
            'VendorName': "CDU-20U",
            'ProductCode': "CDU-20U",
            'VendorUrl': "https://www.cdu.com",
            'ProductName': "CDU-20U",
        },
    )

    @mb_server_app.add_event_listener('read')
    def on_read(event_name, address, result):
        # print(f"读取事件: {event_name}, 地址: {address}, 结果: {result}")
        pass

    @mb_server_app.add_event_listener('write')
    def on_write(event_name, address, values):
        """写入操作监听处理"""
        # 系统状态
        if address == 1:
            emiter.emit('change_system_run_state', bool(values[0]))
            return
        # 控制模式
        if address == 10:
            emiter.emit('change_control_mode', values[0])
            return
        control_mode_address = {
            2000: "target_flow",
            2001: "target_temp",
            2002: "diff_pressure",
            2003: 'valve'
        }
        if address in control_mode_address:
            emiter.emit('change_control_mode_config', {control_mode_address[address]: values[0]})
            return

        if address < 100:
            index = address
        else:
            index = address // 100 * 100
        emiter.emit('plugin_control_by_index', index, address, values)
        # print(f"写入事件: {event_name}, 地址: {address}, 值: {value}")
        pass
    
    # 获取配置
    mb_server_config = config.get('modbus_server', {})

    tcp_config = mb_server_config.get('tcp', {})
    serial_config = mb_server_config.get('serial', {})
    
    # 处理串口端口自动检测
    # serial_port = serial_config.get('port', 'auto')
    # if serial_port == 'auto':
    #     try:
    #         ports = SerialPortMonitor.get_ports_info()
    #         if ports:
    #             serial_config['port'] = ports[0]
    #             print(f"自动检测到串口: {serial_config.get('port', 'auto')}")
    #         else:
    #             print("警告: 未找到可用的串口设备")
    #             serial_config['port'] = None  # 设为None表示不启动串口服务器
    #     except Exception as e:
    #         print(f"串口自动检测失败: {e}")
    #         serial_config['port'] = None
    # else:
    #     is_connected = SerialPortMonitor.is_port_connected(serial_port)

    #     if not is_connected:
    #         print(f"警告: 串口 {serial_port} 未连接")
    #         serial_config['port'] = None  # 设为None表示不启动串口服务器
    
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
    
    from .utils import to_u16

    for key, config in control_mode_config.config.items():
        address = config.get('address')
        _value = config.get('value', 0)
        decimal_places = config.get('decimal_places', 0)
        value = _value * (10 ** decimal_places)
        value = to_u16(int(value))
        mb_server_app.set_values('holding_registers', address, [value])

    return mb_server_app

def init_snmp_server(config):
    """初始化SNMP服务器"""
    from .models import SnmpAPP
    from .controllers import bind_get_request, bind_set_request


    snmp_config = config['snmp']
    if not snmp_config['enable']:
        return

    snmp_app = SnmpAPP()
    # 注册处理函数
    # @snmp_app.oid('1.3.6.1.2.1.1.3.0')
    # def getSystemInfo():
    #     return '0'

    # @snmp_app.oid("1.3.6.1.2.1.1.1.0")
    # def getFanData():
    #     plugin = plugin_manager.get_plugin_by_name('Pumps')
    #     data = plugin.sensors['1']._format_data('DutyCycle')
    #     return data

    bind_get_request(snmp_app) # 绑定 GET GETNEXT 请求处理函数
    bind_set_request(snmp_app) # 绑定 SET 请求处理函数

    def run_snmp_app():
        snmp_app.run_with_thread(host=snmp_config['host'], port=snmp_config['port'], community=snmp_config['community'])
    # 创建并启动SNMP应用线程
    snmp_thread = threading.Thread(target=run_snmp_app, daemon=True, name='SNMP-App')
    snmp_thread.start()

    return snmp_app

def init_pid_and_settings():
    """初始化PID控制器"""
    from .models import FileStore
    from .utils import get_pid_object, to_u16

    setting_object = FileStore("app/configuration/settings.json", "app/configuration/default.json")
    setting_config = setting_object.config
    control_mode_config = FileStore("app/configuration/control_mode_config.yaml")
    
    @emiter.on('change_control_mode_config')
    def change_control_mode_config(config: Dict):
        is_change = False
        for key, value in config.items():
            if key not in control_mode_config.config:
                continue
            decimal_places = control_mode_config.config[key].get('decimal_places', 0)
            value = int(value / (10 ** decimal_places))
            if value != control_mode_config.config[key]['value']:
                control_mode_config.config[key]['value'] = value
                is_change = True
        if is_change:
            control_mode_config.save_config()
    
    @control_mode_config.change()
    def on_change_control_mode_config(config: Dict):
        temp_pid.change_option({ "taget_value": config["target_temp"]['value'] })
        flow_pid.change_option({ "taget_value": config["target_flow"]['value'] })
        pressure_pid.change_option({ "taget_value": config["diff_pressure"]['value'] })

    temp_pid = get_pid_object(setting_config["PIDControl"]["Temp"], "Temp", control_mode_config.config["target_temp"]['value'])
    flow_pid = get_pid_object(setting_config["PIDControl"]["Flow"], "Flow", control_mode_config.config["target_flow"]['value'])
    pressure_pid = get_pid_object(setting_config["PIDControl"]["Pressure"], "Pressure", control_mode_config.config["diff_pressure"]['value'])

    return setting_object, control_mode_config, temp_pid, flow_pid, pressure_pid

def init_modbus_clients(config, modbus_client_manager: ModbusClientsManager):
    """初始化Modbus客户端"""
    from .models import ModbusTcpClient, ModbusSerialClient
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

    modbus_client_manager.init_finish()

def init_run_config():
    from .models import FileStore

    run_config = FileStore("app/configuration/run.config.yaml")

    @emiter.on('change_run_config')
    def on_change_run_config(config: Dict):
        is_changed = False
        for key, value in config.items():
            if key not in run_config.config:
                print(f"警告: 配置项 {key} 不存在于当前配置中")
                continue
            if value != run_config.config[key] and value != None:
                is_changed = True
                run_config.config[key] = value
        if is_changed:
            run_config.save_config()
        return is_changed

    return run_config
