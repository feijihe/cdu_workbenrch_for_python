import threading
from typing import Optional

from app.models.Emiter import emiter
from app.models import ModbusClientsManager, PluginManager
from app.utils import get_time_zone_offset, set_config_value_by_path, get_dict_value_by_path, set_timeout, async_scheduler, run_async_scheduler
from app.models.MBServerApp.address import *


def init_plugin_manager():
    """初始化插件管理器
    
    创建插件管理器实例并注册相关事件处理器
    
    Returns:
        PluginManager: 初始化后的插件管理器实例
    """
    plugin_manager = PluginManager()

    @emiter.on('plugin_control_by_name')
    def plugin_control_by_name(name: str, values: dict, id: Optional[str] = None, is_save: bool = True, is_close_other = False):
        """处理插件控制事件
        
        Args:
            name: 插件名称
            values: 控制参数值
            id: 可选的插件ID
            is_close_other: 是否关闭其他插件，默认False
            
        Returns:
            成功时返回True，失败时返回错误信息
        """
        plugin = plugin_manager.get_plugin_by_name(name)
        if not plugin:
            return
        
        try:
            if id is not None:
                valid, result = plugin.validate_query(id)
                if not valid:
                    print(f"插件{name}查询参数校验失败: {result}")
                    return result
            
            valid, result = plugin.validate_body(values)
            if not valid:
                print(f"插件{name}参数校验失败: {result}")
                return result
            
            if id is not None and is_close_other:
                set_timeout(lambda: close_other_pumps(name, id), 2)
            
            success, res = plugin.write_modbus(values, id, is_save)
            if not success:
                print(f"插件{name}写入失败: {res}")
                return res
            
            return True
        except Exception as e:
            error_msg = f"插件{name}控制异常: {str(e)}"
            print(error_msg)
            return error_msg

    @emiter.on('plugin_control_by_address')
    def plugin_control_by_address(address: int, values: list[int]) -> bool:
        """通过索引控制插件
        
        Args:
            index: 插件索引
            address: 寄存器地址
            values: 写入的值
            
        Returns:
            bool: 操作是否成功
        """
        from app import system_state
        
        if not system_state.state:
            print('系统未运行，无法控制插件')
            return False
            
        try:
            if address not in plugin_manager._address_config:
                print(f'写入失败, 地址 {address} 不存在')
                return False

            config = plugin_manager._address_config[address]
            plugin_index = config.get('index') 
            plugin = plugin_manager.get_plugin_by_index(plugin_index)
            if not plugin:
                print(f'未找到索引为{plugin_index}的插件')
                return False
            sensor_name = config.get('name')
            
            if sensor_name is None:
                sensor_list = plugin.get_sensors
            else:
                sensor_list = [sensor for sensor in plugin.get_sensors if sensor.name == sensor_name]
            for sensor in sensor_list:
                sensor.open(values[0])
            return True
        except Exception as e:
            print(f'插件控制异常: {str(e)}')
            return False

    @emiter.on('plugin_control_close_other_sensors')
    def close_other_pumps(name, id = None):
        """
        关闭其他传感器
        """
        plugin = plugin_manager.get_plugin_by_name(name)
        if not plugin:
            return
        
        try:
            for sensor in plugin.sensors.values():
                if sensor.name != id:
                    sensor.close()
            # print(f'[plugin_control_close_other_sensors] sensor id {id} is not exist')
        except Exception as e:
            error_msg = f"插件{name}关闭异常: {str(e)}"
            print(error_msg)
            return error_msg

    return plugin_manager

def init_modbus_client_manager():
    """初始化Modbus客户端管理器"""
    from .models import ModbusClientsManager
    modbus_client_manager = ModbusClientsManager()
    
    @emiter.on('modbus_client_write')
    def modbus_client_write(write_method: str, address: int, values: list[int], device_id: int = 1):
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

def init_modbus_config_store(run_config, params_config, alarm_config, sensor_config):
    """初始化Modbus配置存储"""
    from .models.ModbusConfigStore import mb_config_store


    (params_config_key, run_config_key, alarm_config_key, sensor_config_key) = ('params_config', 'run_config', 'alarm_config', 'sensor_config')
    mb_config_store.add_store(params_config_key, params_config)
    mb_config_store.add_store(run_config_key, run_config)
    mb_config_store.add_store(alarm_config_key, alarm_config, 'single')
    mb_config_store.add_store(sensor_config_key, sensor_config)

    @emiter.on('read_reset_config_address')
    def read_reset_config_address():
        result = emiter.emit('modbus_client_read', 'read_coils', RESET_ALL_SETTINGS_ADDRESS, 3, 1)
        if result is not None and isinstance(result, list) and isinstance(result[0], list):
            for i, res in enumerate(result[0]):
                if not res:
                    continue
                address = i + RESET_ALL_SETTINGS_ADDRESS
                if address == RESET_ALL_SETTINGS_ADDRESS:
                    mb_config_store.reset_register_config()
                elif address == RESET_THRESHOLD_SETTINGS_ADDRESS:
                    mb_config_store.reset_register_config_by_key(alarm_config_key)
                elif address == RESET_PARAMS_SETTINGS_ADDRESS:
                    mb_config_store.reset_register_config_by_key(params_config_key)
                emiter.emit('modbus_client_write', 'write_coils', address, 0, 1)

    mb_config_store.write_register_all()

    threading.Thread(target=run_async_scheduler, daemon=True, name='read_register', args=(async_scheduler, mb_config_store.read_register, 0.5)).start()

    return mb_config_store

def init_modbus_server(config, run_config, params_config, alarm_config, sensor_config):
    """初始化Modbus服务器"""
    from app import pump_manager
    from .models import MBServerApp
    from .models.ModbusConfigStore import mb_config_store
    mb_server_app = MBServerApp(
        address_length=200,
        identity_info_name={
            'VendorName': "CDU-20U",
            'ProductCode': "CDU-20U",
            'VendorUrl': "https://www.cdu.com",
            'ProductName': "CDU-20U",
        },
    )
    
    (params_config_key, run_config_key, alarm_config_key, sensor_config_key) = ('params_config', 'run_config', 'alarm_config', 'sensor_config')
    mb_config_store.add_store(params_config_key, params_config)
    mb_config_store.add_store(run_config_key, run_config)
    mb_config_store.add_store(alarm_config_key, alarm_config, 'single')
    mb_config_store.add_store(sensor_config_key, sensor_config)

    @mb_server_app.add_event_listener('read', 'holding_registers')
    def on_read(address, result):
        # if address == 1500:
        #     print(f"地址: {address}, 结果: {result}")
        # print(f"地址: {address}, 结果: {result}")
        pass
    @mb_server_app.add_event_listener('write', 'holding_registers')
    def on_write_holding_registers(address, values):
        """处理保持寄存器的写入操作
        
        根据不同的寄存器地址执行相应的操作，通过事件发射器通知系统其他部分
        
        Args:
            address: 寄存器地址
            values: 写入的值列表
        """

        address_handlers = {
            SYSTEM_RUN_STATE_ADDRESS: lambda: emiter.emit('change_system_run_state', bool(values[0]), False),
            # CONTROL_MODE_ADDRESS: lambda: emiter.emit('change_control_mode', values[0], False)
        }
        
        # 先检查普通地址处理器
        if address in address_handlers:
            address_handlers[address]()
            return
        
        if mb_config_store.address_in_config('holding_registers', address):
            mb_config_store.write_config('holding_registers', address, values[0])
            return
    
        # def validate_address_in_config(address, config: dict) -> bool:
        #     return address in config and config[address].get('data_type') == 'holding_registers'
        
        emiter.emit('plugin_control_by_address', address, values)
    
    @mb_server_app.add_event_listener('write', 'coils')
    def on_write_coils(address, values):
        """处理线圈寄存器的写入操作
        
        根据不同的线圈地址执行相应的布尔值操作，通过事件发射器通知系统其他部分
        
        Args:
            address: 线圈地址
            values: 写入的布尔值列表
        """
        if address == RESET_ALL_SETTINGS_ADDRESS:
            if values[0]:
                mb_config_store.reset_register_config()
            return
        if address == RESET_THRESHOLD_SETTINGS_ADDRESS:
            if values[0]:
                mb_config_store.reset_register_config_by_key(alarm_config_key)
            return
        if address == RESET_PARAMS_SETTINGS_ADDRESS:
            if values[0]:
                mb_config_store.reset_register_config_by_key(params_config_key)
            return

        def change_BACKUP_MODE(value):
            # if not value:
            #     cur_pump = run_config.config['MB_server_config']['RunPump'].get('value', '0')
            #     # 冷备模式关闭另一个水杯
            #     emiter.emit('plugin_control_close_other_sensors', 'Pumps', str(cur_pump))
            # emiter.emit('on_backup_mode_change', value)
            pump_manager.change_mode(value)

        # 执行对应的处理函数
        if address == BACKUP_MODE_ADDRESS:
            change_BACKUP_MODE(bool(values[0]))
        
        if mb_config_store.address_in_config('coils', address):
            mb_config_store.write_config('coils', address, values[0])
            return
        # 处理插件控制
        emiter.emit('plugin_control_by_address', address, values)

    @emiter.on('on_time_update')
    def on_time_update(address, value):
        emiter.emit('modbus_client_write', 'write_registers', address, value, 1)
        # mb_server_app.set_values('holding_registers', address, [value])

    # 获取配置
    mb_server_config = config.get('modbus_server', {})

    tcp_config = mb_server_config.get('tcp', {})
    serial_config = mb_server_config.get('serial', {})

    if tcp_config['enable']:
        def _run_tcp_server():
            mb_server_app.run_tcp_server(host=tcp_config['host'], port=tcp_config['port'])
        
        mb_server_thread = threading.Thread(target=_run_tcp_server, daemon=True, name='tcp_server')
        mb_server_thread.start()

    if serial_config['enable']:
        def _run_serial_server():
            mb_server_app.run_serial_server(port=serial_config['port'], baudrate=serial_config['baudrate'], timeout=serial_config['timeout'])
        
        mb_serial_server_thread = threading.Thread(target=_run_serial_server, daemon=True, name='serial_server')
        mb_serial_server_thread.start()
    
    @emiter.on('mb_server_set_values')
    def on_set_values(data_type, address, values, is_listen: bool = False):
        if isinstance(values, int):
            values = [values]
        mb_server_app.set_values(data_type, address, values, is_listen)

    from app import system_state

    @mb_server_app.interceptors('write')
    def write_interceptor(name, address, values):
        if name == 'coils':
            return True
        if address in [SYSTEM_RUN_STATE_ADDRESS, RUN_PUMP_ADDRESS, CONTROL_MODE_ADDRESS, TIME_ZONE_ADDRESS]:
            return True
        if mb_config_store.address_in_config(name, address):
            return mb_config_store.write_interceptors(name, address, values)

        if not system_state.state:
            print('系统未运行，不允许写入')
            return False

        if address == 200: # 比例阀不做限制
            return True
        
        # 非手动模式禁止修改
        return run_config.config['MB_server_config']['control_mode']['value'] == 0
    
    mb_server_app.set_intercept_rules({
        # 'protected_addresses': [100, 101, 102],  # 保护这些地址不被写入
        'special_rules': {1: [0, 1], 10: [0, 1, 2, 3, 4]}  # 地址1的特殊值规则
    })

    @emiter.on('read_reset_config_address')
    def read_reset_config_address():
        result = emiter.emit('modbus_client_read', 'read_coils', RESET_ALL_SETTINGS_ADDRESS, 3, 1)
        if result is not None and isinstance(result, list) and isinstance(result[0], list):
            for i, res in enumerate(result[0]):
                if not res:
                    continue
                address = i + RESET_ALL_SETTINGS_ADDRESS
                if address == RESET_ALL_SETTINGS_ADDRESS:
                    mb_config_store.reset_register_config()
                elif address == RESET_THRESHOLD_SETTINGS_ADDRESS:
                    mb_config_store.reset_register_config_by_key(alarm_config_key)
                elif address == RESET_PARAMS_SETTINGS_ADDRESS:
                    mb_config_store.reset_register_config_by_key(params_config_key)
                emiter.emit('modbus_client_write', 'write_coils', address, 0, 1)
    mb_config_store.write_register_all()
    mb_config_store.read_register()
    mbs_cfg = run_config.config['MB_server_config']
    is_hot_backup_mode = mbs_cfg['HotBackupMode']['value']
    # from app import on_backup_mode_change
    # on_backup_mode_change(is_hot_backup_mode)
    pump_manager.change_mode(is_hot_backup_mode)

    clock = init_time_zone_clock()
    clock.start()
    time_zone = get_time_zone_offset(run_config.config['MB_server_config']['TimeZone']['value'])
    clock.set_timezone(time_zone)
    
    ip_ctl = init_ip_ctl()
    try:
        eth1_ip_addr = ip_ctl.get_interface_ip("eth1")
        if eth1_ip_addr:
            eth1_ip_addr_list = eth1_ip_addr.split('.')
            mb_server_app.set_values('holding_registers', IP_START_ADDRESS, [int(num) for num in eth1_ip_addr_list])
    except ValueError as e:
        print('ip 获取错误', e)
        pass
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
    #     data = plugin.sensors['1'].get_value('DutyCycle')
    #     return data

    bind_get_request(snmp_app) # 绑定 GET GETNEXT 请求处理函数
    bind_set_request(snmp_app) # 绑定 SET 请求处理函数

    def run_snmp_app():
        snmp_app.run_with_thread(host=snmp_config['host'], port=snmp_config['port'], community=snmp_config['community'])
    # 创建并启动SNMP应用线程
    snmp_thread = threading.Thread(target=run_snmp_app, daemon=True, name='SNMP-App')
    snmp_thread.start()

    return snmp_app

def init_config():
    from .models import FileStore, PID
    from .utils import get_pid_object

    params_config = FileStore("configuration/params_config/config.yaml", "configuration/params_config/default.yaml")
    run_config = init_run_config()
    sensor_config = FileStore("configuration/sensor_config/config.yaml", "configuration/sensor_config/default.yaml")

    @params_config.change()
    def on_pid_params_config_change(config, old_config):
        for key, value in config.items():
            if key not in old_config:
                continue
            if 'children' not in value:
                continue
            cfg = value.get('children')
            [Kp, Ki, Kd, Dt, min, max] = cfg
            pid_obj = pid_objects.get(key)
            if pid_obj is None:
                print(f'pid_key "{key}" is not found.')
                continue
            new_target_value = get_dict_value_by_path(config, 'target_value.value')
            option = {
                "Kp": Kp.get("value", 0),
                "Ki": Ki.get("value", 0),
                "Kd": Kd.get("value", 0),
                "Dt": Dt.get("value", 0),
                "min_value": min.get("value", 0),
                "max_value": max.get("value", 100),
                "target_value": new_target_value,
            }
            
            pid_obj.change_option(option)
    
    pid_objects: dict[str, PID] = {}
    for cfg in params_config.config.values():
        pid_config = cfg.get("pid_config")
        if pid_config is None:
            continue
        target_value = cfg.get('target_value', {}).get('value')
        pid_key = pid_config.get('pid_key')
        pid_objects[pid_key] = get_pid_object(pid_config["children"], target_value)
    
    return run_config, params_config, sensor_config, pid_objects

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

    run_config = FileStore("configuration/run_config/config.yaml", "configuration/run_config/default.yaml")

    @emiter.on('change_run_config_mbc')
    def on_change_run_config_mbc(config: dict):
        is_changed = False
        for key, value in config.items():
            cfg = run_config.config['MB_client_config']
            if key not in run_config.config['MB_client_config']:
                print(f"警告: 配置项 {key} 不存在于当前配置中")
                continue
            if value != cfg[key] and value != None:
                is_changed = True
                cfg[key] = value
        if is_changed:
            run_config.save_config()
        return is_changed
    
    @run_config.change()
    def on_run_config_change(config, old_config):
        if config['MB_server_config']['DebugMode']['value']:
            from app import buzzer
            if buzzer:
                buzzer.close()

    flag = False
    if not run_config.config['MB_server_config']['auto_run']['value'] and run_config.config['MB_server_config']['system_run']['value']:
        run_config.config['MB_server_config']['system_run']['value'] = False
        flag = True
    if run_config.config['MB_server_config']['auto_run']['value']:
        if run_config.config['MB_server_config']['control_mode']['value'] == 0 and run_config.config['MB_server_config']['AutoSwitchToAutoMode']['value']:
            run_config.config['MB_server_config']['control_mode']['value'] = 1
            flag = True
    if flag:
        run_config.save_config()

    return run_config

def init_light_manager():
    from .models.LightAndBuzzer.LightManager import LightManager

    light_manager = LightManager()
    
    return light_manager

def init_alarm_config():
    from .models import FileStore
    from .utils import set_registers_values

    alarm_config = FileStore("configuration/alarm_config/config.yaml", "configuration/alarm_config/default.yaml")

    @emiter.on('change_alarm_config')
    def on_change_alarm_config(path, value):
        is_success = set_config_value_by_path(alarm_config.config['single'], path, value)
        if not is_success:
            return False
        alarm_config.save_config()
        return True
    
    @emiter.on('reset_alarm_config')
    def reset_alarm_config():
        alarm_config.reset_config()
        for items in alarm_config.config['single'].values():
            for item in items:
                set_registers_values(item)

    return alarm_config

def init_time_zone_clock():
    from .models.TimeZoneClock import clock

    # clock = TimeZoneClock()
    # clock.start()

    @emiter.on('change_time_zone')
    def change_time_zone(value):
        time_zone = get_time_zone_offset(value)
        clock.set_timezone(time_zone)
        return clock.timezone

    return clock

def init_ip_ctl():
    from .models import IpControl

    ip_ctl = IpControl()
    return ip_ctl
