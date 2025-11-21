from quart import Quart
import threading
from .controllers import create_routes
from .utils import async_scheduler, run_async_scheduler
from .models import ControlMode
from .models.Emiter import emiter
from typing import Dict, List
from .init_model import init_pid_and_settings, init_plugin_manager, init_modbus_client_manager, init_snmp_server, init_modbus_server, init_modbus_clients, init_run_config

# alarm_log = AlarmLog()

modbus_client_manager = init_modbus_client_manager() 
plugin_manager = init_plugin_manager()
setting_object, control_mode_config, temp_pid, flow_pid, pressure_pid = init_pid_and_settings()
run_config = init_run_config()

_is_update_date = False # 是否更新插件数据

system_info = {
    "run": run_config.config['system_run'],
}

@emiter.on('change_backup_mode')
def change_backup_mode(value):
    setting_object.config["BackupMode"]['HotMode'] = value
    setting_object.save_config()

@emiter.on('change_run_pump')
def change_run_pump(value):
    setting_object.config["BackupMode"]['RunPump'] = value
    setting_object.save_config()

@emiter.on('change_auto_switch_to_auto_mode')
def change_auto_switch_to_auto_mode(value):
    setting_object.config['AutoSwitchToAutoMode'] = value
    setting_object.save_config()

@emiter.on("modbus_connected_change")
def connected_change(is_connected: bool):
    global _is_update_date
    _is_update_date = is_connected # 当Modbus连接建立时, 启动插件数据更新任务
    if is_connected:
        print('Modbus连接已建立, 启动插件数据更新任务')
    else:
        print('Modbus连接已断开, 取消插件数据更新任务')

@emiter.on('change_system_run_state')
def change_system_run_state(run_state: bool):
    if run_state:
        plugin_manager.system_run()
    else:
        plugin_manager.system_stop()
    if system_info['run'] == run_state:
        return False
    run_config.config['system_run'] = run_state
    run_config.save_config()
    print(f'切换系统运行状态为: {run_state}')
    system_info['run'] = run_state
    emiter.emit('on_change_system_run_state', run_state)
    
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
        init_modbus_clients(config, modbus_client_manager)

        plugin_manager.init_plugins(run_config) # 先注册插件，再更新数据
        def run_update_plugin_data():
            global _is_update_date
            if _is_update_date:
                plugin_manager.update_plugin_data()

        threading.Thread(target=run_async_scheduler, daemon=True, name='Plugin-Update', args=(async_scheduler, run_update_plugin_data, 0.5)).start()
        
        init_snmp_server(config)
        init_modbus_server(config, run_config, setting_object, control_mode_config)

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
            run_config = run_config,
            option={"mode": run_config.config.get('control_mode'), "interval": 2}
        ) # 创建控制模式实例并注册到app
        app.control_mode = control_mode

        @emiter.on('change_control_mode')
        def change_control_mode(mode: int):
            control_mode.set_current_mode(mode)
            run_config.config['control_mode'] = mode
            run_config.save_config()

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

    return app
