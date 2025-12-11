import logging
import threading
import os
from typing import Dict, List, Optional, Any
from quart import Quart

# 项目内导入
from .controllers import create_routes
from .utils import schedule_cron_job, get_next_item_in_list, run_async_scheduler, async_scheduler, set_timeout
from .models import ControlMode
from .models.Emiter import emiter
from .init_model import (
    init_pid_and_settings, 
    init_plugin_manager, 
    init_modbus_client_manager, 
    init_snmp_server, 
    init_modbus_server, 
    init_modbus_clients, 
    init_run_config, 
    init_light_manager,
    init_alarm_config
)

# alarm_log = AlarmLog()
global buzzer

# 初始化核心组件
modbus_client_manager = init_modbus_client_manager()
plugin_manager = init_plugin_manager()
setting_object, control_mode_config, temp_pid, flow_pid, pressure_pid = init_pid_and_settings()
run_config = init_run_config()
light_manager = init_light_manager()
alarm_config = init_alarm_config()

_is_update_data = False  # 是否更新插件数据

system_info = {
    "run": run_config.config['MB_server_config']['system_run']['value'],
}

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
            light_manager.close('r')
            light_manager.open('g')
        else:
            plugin_manager.system_stop()
            light_manager.close('g')
            light_manager.open('r')
            
        # 检查是否需要更新状态
        if system_info['run'] == run_state:
            return False
            
        # 更新并保存配置
        run_config.config['MB_server_config']['system_run']['value'] = run_state
        run_config.save_config()
        if write2mbs:
            address = run_config.config['MB_server_config']['system_run']['address']
            
            emiter.emit('mb_server_set_values', 'holding_registers', address, run_state)
        
        print(f'切换系统运行状态为: {run_state}')
        
        # 更新系统信息并触发状态变化事件
        system_info['run'] = run_state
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
        buzzer and buzzer.open()
        emiter.emit('change_light_state', 'r', 1)
        # emiter.emit('change_system_run_state', False)
    else:
        buzzer and buzzer.close()
        if system_info['run']:
            emiter.emit('change_light_state', 'r', 0)

@emiter.on('on_plugin_warning_change')
def on_plugin_warning_change(has_warning: bool):
    """处理插件警告状态变化
    
    Args:
        has_warning: 是否有警告
    """
    light_manager.open('y') if has_warning else light_manager.close('r')

@emiter.on('on_backup_mode_change')
def on_backup_mode_change(value: bool):
    """处理备份模式变化事件"""
    from app.utils.cronScheduler import cron_scheduler
    job_id = 'backup_mode_job'
    task = None
    if not value:
        print('开启冷备模式')
        from app.models.Sensor import sensor_state

        pump_plugin = plugin_manager.get_plugin_by_name('Pumps')
        if not pump_plugin:
            return
        cur_run_pump = run_config.config['MB_server_config']['RunPump']['value']
        cur_run_pump_name = f'Pump{cur_run_pump}'
        all_pump_name_list = list(pump_plugin.sensors.keys())
        timeout_interval = 0
        times_config = run_config.config['MB_server_config']['RunPump']['children']
        for i, time in enumerate(times_config):
            timeout_interval += time.get('value', 0) * (60 ** (2-i))
        if timeout_interval == 0:
            timeout_interval = 60

        def switch_pump():
            """切换指定水杯的状态"""
            nonlocal cur_run_pump_name
            nonlocal task
            next_pump_name = get_next_item_in_list(all_pump_name_list, cur_run_pump_name)
            next_pump_sensor = pump_plugin.sensors[next_pump_name]
            while next_pump_sensor.state == sensor_state['error']:
                next_pump_name = get_next_item_in_list(all_pump_name_list, next_pump_name)
                next_pump_sensor = pump_plugin.sensors[next_pump_name]
                if next_pump_name == cur_run_pump_name:
                    # 所有水杯都错误，无法切换
                    print('所有水杯都错误，无法切换')
                    return
            # pump_plugin._switch_run(cur_run_pump_name, next_pump_name)
            run_config.config['MB_server_config']['RunPump']['value'] = int(next_pump_name[4:])
            cur_run_pump_name = next_pump_name
            task = set_timeout(switch_pump, timeout_interval)
        # cron_scheduler.add_cron_job(
        #     func=switch_pump,
        #     cron_expression="*/20 * * * * *",  # 每天午夜执行
        # )
        task = set_timeout(switch_pump, timeout_interval)
    else:
        if task is not None:
            task.cancel()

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
    async def start_async_tasks():
        """在应用启动后初始化所有组件和任务"""
        try:
            # 配置前端路由
            create_routes(app)
            
            # 初始化Modbus客户端
            init_modbus_clients(config, modbus_client_manager)

            plugin_manager.init_plugins(run_config)
            from .models.LightAndBuzzer.Buzzer import Buzzer
            global buzzer 
            buzzer = Buzzer()
            # 初始化插件
            light_manager.init_lights()
            
            # 如果系统运行, 则启动插件
            if system_info['run']:
                plugin_manager.system_run()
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
                args=(async_scheduler, run_update_plugin_data, 0.5)
            )
            update_thread.start()
            
            # 初始化SNMP服务器
            init_snmp_server(config)
            # 初始化Modbus服务器
            init_modbus_server(config, run_config, setting_object, control_mode_config, alarm_config)

            # 配置PID控制器
            pid_controllers = {
                'temp_pid': temp_pid,
                'flow_pid': flow_pid,
                'pressure_pid': pressure_pid
            }
            
            # 初始化控制模式
            control_mode = ControlMode(
                app, 
                plugin_manager=plugin_manager, 
                pid_controllers=pid_controllers,
                control_mode_config=control_mode_config,
                run_config=run_config,
                option={
                    "mode": run_config.config.get('MB_server_config')['control_mode']['value'], 
                    "interval": 2
                }
            )
            app.control_mode = control_mode

            # 注册控制模式变更处理函数
            @emiter.on('change_control_mode')
            def change_control_mode(mode: int, write2mbs: bool = True):
                """处理控制模式变更"""
                try:
                    from app.models.MBServerApp.address import CONTROL_MODE_ADDRESS
                    control_mode.set_current_mode(mode)
                    run_config.config['MB_server_config']['control_mode']['value'] = mode
                    run_config.save_config()
                    if write2mbs:
                        emiter.emit('mb_server_set_values', 'holding_registers', CONTROL_MODE_ADDRESS, mode)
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
                    app.snmp_app.stop()
                    print('已停止SNMP应用')
                except Exception as e:
                    print(f'停止SNMP应用失败: {str(e)}')
            
            print('应用资源清理完成')
            
        except Exception as e:
            print(f'应用停止清理失败: {str(e)}')

    return app
