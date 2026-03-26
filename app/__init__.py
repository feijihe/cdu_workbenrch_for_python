# from app.models.Sensor import Sensor
# import asyncio
import logging
import logging.handlers
import threading
import os
from typing import Any
from quart import Quart

# 项目内导入
from .controllers import create_routes
from .utils import run_async_scheduler, async_scheduler, calc_times, get_global_config
from .models import ControlMode, SystemState, PumpManager
from .models.Emiter import emiter
from .init_model import (
    init_config, 
    init_plugin_manager, 
    init_modbus_client_manager, 
    init_snmp_server, 
    init_modbus_server, 
    init_modbus_clients, 
    # init_run_config, 
    init_light_manager,
    init_alarm_config,
)

# alarm_log = AlarmLog()
global buzzer

global_config = get_global_config()
# 初始化核心组件
modbus_client_manager = init_modbus_client_manager()
plugin_manager = init_plugin_manager()
run_config, params_config, sensor_config, pid_objects = init_config()

times_config = run_config.config['MB_server_config']['RunPump']['children']
timeout_interval = calc_times(times_config[0].get('value', 0), times_config[1].get('value', 0), times_config[2].get('value', 0))
pump_manager = PumpManager(timeout_interval)
# run_config = init_run_config()
light_manager = init_light_manager()
alarm_config = init_alarm_config()

_is_update_data = False  # 是否更新插件数据

system_state = SystemState()

@emiter.on("modbus_connected_change")
def connected_change(is_connected: bool):
    """处理Modbus连接状态变化
    
    Args:
        is_connected: 是否连接
    """
    global _is_update_data
    _is_update_data = is_connected  # 当Modbus连接建立时, 启动插件数据更新任务
    if is_connected:
        print('Modbus连接已建立, 启动插件数据更新任务')
    else:
        print('Modbus连接已断开, 取消插件数据更新任务')

# @emiter.on('switch_run_sensor')
# async def switch_run_sensor(plugin_name: str, stop_sensor: Sensor, start_sensor: Sensor, step: int = 10):
#     """
#     切换传感器的状态，先把占空比调小，再用低占空比开启新水泵，
#     等新水泵运行到指定时间，再关闭旧水泵，
#     最后把占空比调回原来的比例。
#     """
#     if plugin_name == 'Pumps':
#         try:
#             value = int(start_sensor.name[4:])
#             if value != run_config.config['MB_server_config']['RunPump']['value']:
#                 run_config.config['MB_server_config']['RunPump']['value'] = value
#                 run_config.save_config()
#                 target_duty = stop_sensor._format_data('DutyCycle')
#                 start_duty = start_sensor._format_data('DutyCycle')
#                 end_duty = target_duty
#                 emiter.emit('change_pause_pid', True)
#                 while True:
#                     end_duty = 0 if start_duty == target_duty else max(0, end_duty - step)
#                     start_duty = min(target_duty, start_duty + step * 2)
#                     emiter.emit('plugin_control_by_name', 'Pumps', {"DutyCycle": start_duty}, start_sensor.name, False)
#                     emiter.emit('plugin_control_by_name', 'Pumps', {"DutyCycle": end_duty}, stop_sensor.name, False)
#                     if start_duty == target_duty and end_duty == 0:
#                         break
#                     await asyncio.sleep(1)
#         except Exception:
#             import traceback
#             traceback.print_exc()
#         finally:
#             emiter.emit('change_pause_pid', False)

@emiter.on('change_system_run_state')
def change_system_run_state(run_state: bool, write2mbs: bool = True) -> bool:
    """切换系统运行状态
    
    Args:
        run_state: 目标运行状态
        
    Returns:
        bool: 是否成功切换状态
    """
    try:
        # 根据状态调用相应的插件管理器方法
        if run_state:
            plugin_manager.system_run()
            on_backup_mode_time_change()
            light_manager.close('r')
            light_manager.open('g')
        else:
            plugin_manager.system_stop()
            light_manager.close('g')
            light_manager.open('r')
            
        # 检查是否需要更新状态
        if system_state.state == run_state:
            return False
            
        if write2mbs:
            address = run_config.config['MB_server_config']['system_run']['address']
            emiter.emit('modbus_client_write', "write_registers", address, run_state, 1)
            # emiter.emit('mb_server_set_values', 'holding_registers', address, run_state)
        
        print(f'切换系统运行状态为: {run_state}')
        
        # 更新系统信息并触发状态变化事件
        # system_state.set_state(run_state)
        emiter.emit('on_change_system_run_state', run_state)
        
        return True
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f'切换系统运行状态失败: {str(e)}')
        return False

@emiter.on('on_plugin_error_change')
def on_plugin_error_change(has_error: bool):
    """处理插件错误状态变化
    
    Args:
        has_error: 是否有错误
    """
    if has_error:
        if buzzer:
            buzzer.open()
        emiter.emit('change_light_state', 'r', 1)
        # emiter.emit('change_system_run_state', False)
    else:
        if buzzer:
            buzzer.close()
        if system_state.state:
            emiter.emit('change_light_state', 'r', 0)

@emiter.on('on_plugin_warning_change')
def on_plugin_warning_change(has_warning: bool):
    """处理插件警告状态变化
    
    Args:
        has_warning: 是否有警告
    """
    light_manager.open('y') if has_warning else light_manager.close('r')

# def pump_start_auto_switch():
#     """启动自动切换泵"""
#     pump_plugin = plugin_manager.get_plugin_by_name('Pumps')
#     if not pump_plugin:
#         return

#     cur_run_pump = run_config.config['MB_server_config']['RunPump']['value']
#     cur_run_pump_name = f'Pump{cur_run_pump}'
#     all_pump_name_list = list(pump_plugin.sensors.keys())
#     times_config = run_config.config['MB_server_config']['RunPump']['children']
#     timeout_interval = calc_times(times_config[0].get('value', 0), times_config[1].get('value', 0), times_config[2].get('value', 0))
#     pump_plugin.auto_switch(cur_run_pump_name, all_pump_name_list, timeout_interval)

@emiter.on('on_backup_mode_time_change')
def on_backup_mode_time_change():
    is_hot_backup_mode = run_config.config['MB_server_config']['HotBackupMode']['value']
    # if not is_hot_backup_mode:
    #     pump_start_auto_switch()

@emiter.on('on_modbus_config_change')
def on_modbus_config_change(data_type, address: int, path: str, value: int):
    if 'system_run' in path:
        emiter.emit('change_system_run_state', bool(value), False)
        return
    if 'run_pump' in path:
        if not run_config.config['MB_server_config']['HotBackupMode']['value']:
            emiter.emit('plugin_control_close_other_sensors', 'Pumps', str(value))
        return
    if 'control_mode' in path:
        emiter.emit('change_control_mode', value, False)
        return
    if 'RunPump.children' in path:
        emiter.emit('on_backup_mode_time_change')
        return 
    if 'TimeZone' in path:
        emiter.emit('change_time_zone', value)
        return
    if 'pid' in path:
        emiter.emit('on_pid_change', path)

# @emiter.on('on_backup_mode_change')
# def on_backup_mode_change(value: bool):
#     pump_plugin = plugin_manager.get_plugin_by_name('Pumps')
#     if not pump_plugin:
#         return
#     if not value:
#         pump_plugin.cancel_auto_switch()
#         pump_start_auto_switch()
#     else:
#         pump_plugin.cancel_auto_switch()

def create_quart_app(config: dict[str, Any], controller: Any | None = None) -> Quart:
    """创建Quart应用实例并配置所有组件
    
    Args:
        config: 应用配置字典
        controller: 可选的控制器实例
        
    Returns:
        Quart: 配置好的Quart应用实例
    """
    app = Quart(__name__)

    # 日志配置
    if not os.path.exists('logs'):
        os.makedirs('logs')
    file_handler = logging.handlers.RotatingFileHandler(
        'logs/app.log', 
        maxBytes=10240, 
        backupCount=10
    )
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
    ))
    file_handler.setLevel(logging.INFO)
    app.logger.addHandler(file_handler)
    app.logger.setLevel(logging.INFO)

    # 使用before_serving钩子在应用启动后启动异步任务
    @app.before_serving
    async def start_async_tasks_() -> None:
        """在应用启动后初始化所有组件和任务"""
        try:
            # 配置前端路由
            create_routes(app)
            
            # 初始化Modbus客户端
            init_modbus_clients(config, modbus_client_manager)

            plugin_manager.init_plugins()
            pump_plugin = plugin_manager.get_plugin_by_name('Pumps')
            if pump_plugin is not None:
                pump_manager.init_pumps(list(pump_plugin.sensors.values()))

            from .models.LightAndBuzzer.Buzzer import Buzzer
            global buzzer 
            buzzer = Buzzer()
            # 初始化插件
            light_manager.init_lights()
            
            # 如果系统运行, 则启动插件
            if system_state.state:
                plugin_manager.system_run()
                on_backup_mode_time_change()
                light_manager.only_open('g')
            else:
                light_manager.only_open('r')
            
            # 定义插件数据更新函数
            def run_update_plugin_data():
                global _is_update_data
                if _is_update_data:
                    try:
                        plugin_manager.update_plugin_data()
                    except Exception as e:
                        import traceback
                        traceback.print_exc()
                        print(f'插件数据更新失败: {str(e)}')
            # schedule_cron_job(run_update_plugin_data, '*/1 * * * * *')
            # 启动插件数据更新线程
            update_thread = threading.Thread(
                target=run_async_scheduler, 
                daemon=True, 
                name='Plugin-Update', 
                args=(async_scheduler, run_update_plugin_data, 0.3)
            )
            update_thread.start()
            
            # 初始化SNMP服务器
            init_snmp_server(config)
            # 初始化Modbus服务器
            init_modbus_server(config, run_config, params_config, alarm_config, sensor_config)
            
            # 初始化控制模式
            control_mode = ControlMode(
                plugin_manager=plugin_manager, 
                pid_controllers=pid_objects,
                pump_manager=pump_manager,
                params_config=params_config,
                run_config=run_config,
                option={
                    "mode": run_config.config.get('MB_server_config', {})['control_mode']['value'],
                }
            )
            app.control_mode = control_mode # type: ignore

            # 注册控制模式变更处理函数
            @emiter.on('change_control_mode')
            def change_control_mode(mode: int, write2mbs: bool = True):
                """处理控制模式变更"""
                try:
                    control_mode.set_current_mode(mode)
                    if write2mbs:
                        address = run_config.config['MB_server_config']['control_mode']['address']
                        # from app.models.MBServerApp.address import CONTROL_MODE_ADDRESS
                        emiter.emit('modbus_client_write', 'write_registers', address, mode, 1)
                        # emiter.emit('mb_server_set_values', 'holding_registers', address, mode, True)
                except Exception as e:
                    print(f'切换控制模式失败: {str(e)}')

        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f'应用启动失败: {str(e)}')

    # 使用after_serving钩子在应用停止时清理资源
    @app.after_serving
    async def cleanup_on_shutdown():
        """在应用停止时清理所有资源"""
        try:
            # 取消插件数据更新任务
            global _is_update_data
            _is_update_data = False
            print("插件数据更新任务已取消")
            
            # 清理Modbus客户端连接
            print('关闭Modbus客户端连接')
            modbus_client_manager.close()

            # 停止SNMP应用
            if hasattr(app, 'snmp_app'):
                try:
                    app.snmp_app.stop() # type: ignore
                    print('已停止SNMP应用')
                except Exception as e:
                    print(f'停止SNMP应用失败: {str(e)}')
            
            print('应用资源清理完成')
            
        except Exception as e:
            print(f'应用停止清理失败: {str(e)}')

    return app
