import threading
from typing import Optional

from app.models.Emiter import emiter
from app.models import ModbusClientsManager, PluginManager
from app.utils import set_timeout, get_path_and_type_with_address, get_time_zone_offset, set_config_value_by_path, calc_config_value
from app.models.MBServerApp.address import *


def init_plugin_manager():
    """初始化插件管理器
    
    创建插件管理器实例并注册相关事件处理器
    
    Returns:
        PluginManager: 初始化后的插件管理器实例
    """
    plugin_manager = PluginManager()

    @emiter.on('plugin_control_by_name')
    def plugin_control_by_name(name: str, values: dict, id: Optional[str] = None, is_close_other: bool = False):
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
            
            success, res = plugin.write_modbus(values, id)
            if not success:
                print(f"插件{name}写入失败: {res}")
                return res
            
            return True
        except Exception as e:
            error_msg = f"插件{name}控制异常: {str(e)}"
            print(error_msg)
            return error_msg

    @emiter.on('plugin_control_by_index')
    def plugin_control_by_index(index: int, address: int, values: list[int]) -> bool:
        """通过索引控制插件
        
        Args:
            index: 插件索引
            address: 寄存器地址
            values: 写入的值
            
        Returns:
            bool: 操作是否成功
        """
        from app import system_info
        
        if not system_info.get('run'):
            print('系统未运行，无法控制插件')
            return False
            
        # 根据索引获取插件
        try:
            plugin_index = index * 10 if index < 100 else index
            plugin = plugin_manager.get_plugin_by_index(plugin_index)
            
            if not plugin:
                print(f'未找到索引为{plugin_index}的插件')
                return False
                
            # 处理批量写入
            if address == (plugin.index / 10):
                success, result = plugin.write_modbus({'DutyCycle': values[0]}, None)
                if not success:
                    print(f'插件{plugin.name}批量写入失败: {result}')
                return success
                
            # 处理单个写入
            write_address, write_method, sensor = plugin._address_map.get(address, (None, None, None))
            
            if not write_address:
                print(f'未找到地址为{address}的映射配置')
                return False
                
            if not write_method:
                print('未找到地址为{}的插件的写入方法'.format(write_address))
                return False
                
            if not sensor:
                print('未找到地址为{}的插件的传感器'.format(write_address))
                return False
                
            write_value = values[0]
            # decimal_places = plugin.config['defaults']['param_defaults']['DutyCycle'].get('write_decimal_places', 0)
            # write_value = write_value * (10 ** decimal_places)
            success, result = plugin.write_modbus({'DutyCycle': write_value}, sensor.name)
            if not success:
                print(f'插件{plugin.name}单个写入失败: {result}')
                
            return success
            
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

def init_modbus_server(config, run_config, control_mode_config, alarm_config, pid_params_config):
    """初始化Modbus服务器"""
    from .models import MBServerApp
    mb_server_app = MBServerApp(
        address_length=65535,
        identity_info_name={
            'VendorName': "CDU-20U",
            'ProductCode': "CDU-20U",
            'VendorUrl': "https://www.cdu.com",
            'ProductName': "CDU-20U",
        },
    )

    control_mode_config_address = get_path_and_type_with_address(control_mode_config.config)
    alarm_config_address_map = get_path_and_type_with_address(alarm_config.config['single'])
    run_config_address_map = get_path_and_type_with_address(run_config.config['MB_server_config'])
    pid_params_config_address_map = get_path_and_type_with_address(pid_params_config.config)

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
        def change_RUN_PUMP_ADDRESS(value):
            emiter.emit('change_run_config_mbs', {'RunPump': value})
            # 冷备模式关闭另一个水杯
            if not run_config.config['MB_server_config']['HotBackupMode']['value']:
                emiter.emit('plugin_control_close_other_sensors', 'Pumps', str(value))
                pass

        address_handlers = {
            SYSTEM_RUN_STATE_ADDRESS: lambda: emiter.emit('change_system_run_state', bool(values[0]), False),
            RUN_PUMP_ADDRESS: lambda: change_RUN_PUMP_ADDRESS(values[0]),
            CONTROL_MODE_ADDRESS: lambda: emiter.emit('change_control_mode', values[0], False)
        }
        
        # 先检查普通地址处理器
        if address in address_handlers:
            address_handlers[address]()
            return
    
        def validate_address_in_config(address, config: dict) -> bool:
            return address in config and config[address].get('data_type') == 'holding_registers'
        
        # 检查控制模式配置地址
        if validate_address_in_config(address, control_mode_config_address):
            emiter.emit('change_control_mode_config', {control_mode_config_address[address]["path"]: values[0]})
            return
        
        if validate_address_in_config(address, alarm_config_address_map):
            path = alarm_config_address_map[address].get('path')
            emiter.emit('change_alarm_config', path, values[0])
            return
        if validate_address_in_config(address, run_config_address_map):
            path = run_config_address_map[address].get('path')
            emiter.emit('change_run_config_mbs_by_path', path, values[0])
            return
        if validate_address_in_config(address, pid_params_config_address_map):
            path = pid_params_config_address_map[address].get('path')
            emiter.emit('change_pid_params_config_by_path', path, values[0])
            return
        # 处理插件控制
        index = address if address < 100 else address // 100 * 100
        emiter.emit('plugin_control_by_index', index, address, values)
    
    @mb_server_app.add_event_listener('write', 'coils')
    def on_write_coils(address, values):
        """处理线圈寄存器的写入操作
        
        根据不同的线圈地址执行相应的布尔值操作，通过事件发射器通知系统其他部分
        
        Args:
            address: 线圈地址
            values: 写入的布尔值列表
        """
        if address == RESET_THRESHOLD_SETTINGS_ADDRESS:
            if values[0]:
                emiter.emit('reset_alarm_config')
        if address == RESET_PID_PARAMS_SETTINGS_ADDRESS:
            if values[0]:
                emiter.emit('reset_pid_params_config')

        def change_BACKUP_MODE(value):
            emiter.emit('change_run_config_mbs', {'HotBackupMode': value})
            if not value:
                cur_pump = run_config.config['MB_server_config']['RunPump'].get('value', '0')
                # 冷备模式关闭另一个水杯
                emiter.emit('plugin_control_close_other_sensors', 'Pumps', str(cur_pump))
            emiter.emit('on_backup_mode_change', value)

        coil_handlers = {
            BACKUP_MODE_ADDRESS: lambda: change_BACKUP_MODE(bool(values[0])),
            AUTO_SWITCH_TO_AUTO_MODE_ADDRESS: lambda: emiter.emit('change_run_config_mbs', {'AutoSwitchToAutoMode': bool(values[0])}),
        }
        
        # 执行对应的处理函数
        if address in coil_handlers:
            coil_handlers[address]()

    @emiter.on('on_time_update')
    def on_time_update(address, value):
        mb_server_app.set_values('holding_registers', address, [value])

    # 获取配置
    mb_server_config = config.get('modbus_server', {})

    tcp_config = mb_server_config.get('tcp', {})
    serial_config = mb_server_config.get('serial', {})

    def run_dual_servers():
        if tcp_config['enable']:
            mb_server_app.run_tcp_server(host=tcp_config['host'], port=tcp_config['port'])
        elif serial_config['enable']:
            mb_server_app.run_serial_server(port=serial_config['port'], baudrate=serial_config['baudrate'], timeout=serial_config['timeout'])
    
    # 创建并启动Modbus双服务器应用线程
    mb_server_thread = threading.Thread(target=run_dual_servers, daemon=True, name='MB-Dual-Servers')
    mb_server_thread.start()
    
    @emiter.on('mb_server_set_values')
    def on_set_values(data_type, address, values):
        if isinstance(values, int):
            values = [values]
        mb_server_app.set_values(data_type, address, values)

    from app import system_info

    @mb_server_app.interceptors('write')
    def write_interceptor(name, address, values):
        if name == 'coils':
            return True
        if address in [SYSTEM_RUN_STATE_ADDRESS, RUN_PUMP_ADDRESS, CONTROL_MODE_ADDRESS, TIME_ZONE_ADDRESS] or address in control_mode_config_address:
            return True
        if address in alarm_config_address_map:
            return True
        if address in pid_params_config_address_map:
            return True

        if not system_info['run']:
            print('系统未运行，不允许写入')
            return False

        if address == 200: # 比例阀不做限制
            return True
        
        if address in alarm_config_address_map:
            return True
        if address in run_config_address_map:
            return True
        # 非手动模式禁止修改
        return run_config.config['MB_server_config']['control_mode']['value'] == 0
    
    mb_server_app.set_intercept_rules({
        # 'protected_addresses': [100, 101, 102],  # 保护这些地址不被写入
        'special_rules': {1: [0, 1], 10: [0, 1, 2, 3, 4]}  # 地址1的特殊值规则
    })

    from .utils import set_registers_values

    for config in control_mode_config.config.values():
        set_registers_values(config)

    mbs_cfg = run_config.config['MB_server_config']
    for cfg in mbs_cfg.values():
        set_registers_values(cfg)

    for items in alarm_config.config['single'].values():
        for item in items:
            set_registers_values(item)
    
    for cfg in pid_params_config.config.values():
        set_registers_values(cfg)
    
    is_hot_backup_mode = mbs_cfg['HotBackupMode']['value']
    from app import on_backup_mode_change
    on_backup_mode_change(is_hot_backup_mode)

    clock = init_time_zone_clock(run_config)
    clock.start()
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

def init_config():
    """初始化PID控制器"""
    from .models import FileStore
    from .utils import get_pid_object

    setting_object = FileStore("app/configuration/settings.json", "app/configuration/default.json")
    # setting_config = setting_object.config
    control_mode_config = FileStore("app/configuration/control_mode_config.yaml")
    run_config = init_run_config()
    pid_params_config = init_pid_params_config()
    
    @emiter.on('change_control_mode_config')
    def change_control_mode_config(config: dict):
        is_change = False
        for key, value in config.items():
            if key not in control_mode_config.config:
                continue
            decimal_places = control_mode_config.config[key].get('decimal_places', 0)
            value = calc_config_value(value, decimal_places)
            if value != control_mode_config.config[key]['value']:
                control_mode_config.config[key]['value'] = value
                is_change = True
            if key == 'valve':
                emiter.emit('plugin_control_by_name', 'Valves', {
                    "DutyCycle": int(value)
                })
        if is_change:
            control_mode_config.save_config()

    @emiter.on('change_backup_mode')
    def change_backup_mode(value):
        setting_object.config["BackupMode"]['HotMode'] = value
        setting_object.save_config()

    @emiter.on('change_run_pump')
    def change_run_pump(value):
        setting_object.config["BackupMode"]['RunPump'] = f'pump{value}'
        setting_object.save_config()

    @emiter.on('change_auto_switch_to_auto_mode')
    def change_auto_switch_to_auto_mode(value):
        setting_object.config['AutoSwitchToAutoMode'] = value
        setting_object.save_config()
    
    @pid_params_config.change()
    def on_pid_params_config_change(config, old_config):
        for key, value in config.items():
            if key not in old_config:
                continue
            cfg = value.get('children')
            [Kp, Ki, Kd, Dt, min, max] = cfg
            option = {
                "Kp": Kp.get("value", 0),
                "Ki": Ki.get("value", 0),
                "Kd": Kd.get("value", 0),
                "Dt": Dt.get("value", 0),
                "min_value": min.get("value", 0),
                "max_value": max.get("value", 100),
            }
            pid_obj = temp_pid
            if key == 'pressure_pid':
                pid_obj = pressure_pid
            if key == 'flow_pid':
                pid_obj = flow_pid
            pid_obj.change_option(option)

    @control_mode_config.change()
    def on_change_control_mode_config(config: dict, oldConfig: dict):
        if config["target_temp"]['value'] != oldConfig["target_temp"]['value']:
            temp_pid.change_option({ "target_value": config["target_temp"]['value'] })
        if config["target_flow"]['value'] != oldConfig["target_flow"]['value']:
            flow_pid.change_option({ "target_value": config["target_flow"]['value'] })
        if config["diff_pressure"]['value'] != oldConfig["diff_pressure"]['value']:
            pressure_pid.change_option({ "target_value": config["diff_pressure"]['value'] })

    temp_pid = get_pid_object(pid_params_config.config["temp_pid"]["children"], "Temp", control_mode_config.config["target_temp"]['value'])
    flow_pid = get_pid_object(pid_params_config.config["flow_pid"]["children"], "Flow", control_mode_config.config["target_flow"]['value'])
    pressure_pid = get_pid_object(pid_params_config.config["pressure_pid"]["children"], "Pressure", control_mode_config.config["diff_pressure"]['value'])

    return setting_object, run_config, control_mode_config, pid_params_config, temp_pid, flow_pid, pressure_pid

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

    @emiter.on('change_run_config_mbs')
    def on_change_run_config_mbs(config: dict):
        is_changed = False
        for key, value in config.items():
            cfg = run_config.config['MB_server_config']
            if key not in cfg:
                print(f"警告: 配置项 {key} 不存在于当前配置中")
                continue
            decimal_places = cfg[key].get('decimal_places', 0)
            if decimal_places > 0:
                value = calc_config_value(value, decimal_places)
            if value != cfg[key]['value'] and value != None:
                is_changed = True
                cfg[key]['value'] = value
                # @emiter.emit('mb_server_set_values', cfg['data_type'], cfg['address'], value)
        if is_changed:
            run_config.save_config()
        return is_changed

    @emiter.on('change_run_config_mbs_by_path')
    def change_run_config_mbs_by_path(path, value):
        # config = get_dict_value_by_path(run_config.config['MB_server_config'], path)
        # if config is None:
        #     return f'{path} not exit.'
        # key = config.get('key', 'value')
        # decimal_places = config.get('decimal_places', 0)
        # if decimal_places > 0:
        #     value = value / (10 ** decimal_places)
        # old_value = config.get(key)
        # if old_value is None:
        #     return f'{path} not exit.'
        # if old_value == value:
        #     return False
        # set_dict_value_by_path(run_config.config['MB_server_config'], f"{path}.{key}", value)
        is_success = set_config_value_by_path(run_config.config['MB_server_config'], path, value)
        if not is_success:
            return
        run_config.save_config()
        if 'RunPump.children' in path:
            emiter.emit('on_backup_mode_time_change')
        if 'TimeZone' in path:
            time_zone = get_time_zone_offset(value)
            emiter.emit('change_time_zone', time_zone)
        if 'pid' in path:
            emiter.emit('on_pid_change', path)
        return True

    return run_config

def init_light_manager():
    from .models.LightAndBuzzer.LightManager import LightManager

    light_manager = LightManager()

    @emiter.on('change_light_state')
    def change_light_state(name, state):
        light_manager.change_state(state, name)
    
    return light_manager

def init_alarm_config():
    from .models import FileStore
    from .utils import set_registers_values

    alarm_config = FileStore("app/configuration/alarm_config/config.yaml", "app/configuration/alarm_config/default.yaml")

    @emiter.on('change_alarm_config')
    def on_change_alarm_config(path, value):
        # config = get_dict_value_by_path(alarm_config.config['single'], path)
        # # key = config.get('key', 'value')
        # key = 'value'
        # decimal_places = config.get('decimal_places', 0)
        # if decimal_places > 0:
        #     value = int(value / (10 ** decimal_places))
        # old_value = config.get(key)
        # if old_value is None:
        #     return f'{path} not exit.'
        # if old_value == value:
        #     return False
        # set_dict_value_by_path(alarm_config.config['single'], f"{path}.{key}", value)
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

def init_time_zone_clock(run_config):
    from .models.TimeZoneClock import clock

    # clock = TimeZoneClock()
    time_zone = get_time_zone_offset(run_config.config['MB_server_config']['TimeZone']['value'])
    clock.set_timezone(time_zone)
    # clock.start()

    @emiter.on('change_time_zone')
    def change_time_zone(time_zone):
        clock.set_timezone(time_zone)
        return clock.timezone

    return clock

def init_ip_ctl():
    from .models import IpControl

    ip_ctl = IpControl()
    return ip_ctl
    # try:
    #     ip_addr = ip_ctl.get_interface_ip("eth1")
    # except ValueError as e:
    #     pass

def init_pid_params_config():
    from .models import FileStore
    from .utils import set_registers_values

    pid_params_config = FileStore("app/configuration/pid_params_config/config.yaml", "app/configuration/pid_params_config/default.yaml")
    @emiter.on('reset_pid_params_config')
    def reset_pid_params_config():
        pid_params_config.reset_config()
        for item in pid_params_config.config.values():
            set_registers_values(item)

    @emiter.on('change_pid_params_config_by_path')
    def change_pid_params_config_by_path(path, value):
        # config = get_dict_value_by_path(pid_params_config.config, path)
        # key = config.get('key', 'value')
        # decimal_places = config.get('decimal_places', 0)
        # if decimal_places > 0:
        #     value = value / (10 ** decimal_places)
        # old_value = config.get(key)
        # if old_value is None:
        #     print(f'{path} not exit.')
        #     return False
        # if old_value == value:
        #     return False
        # set_dict_value_by_path(pid_params_config.config, f"{path}.{key}", value)
        is_success = set_config_value_by_path(pid_params_config.config, path, value)
        if not is_success:
            return False
        pid_params_config.save_config()
        return True

    return pid_params_config
