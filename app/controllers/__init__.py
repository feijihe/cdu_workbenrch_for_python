from quart import Quart, send_from_directory
# from app.controllers.fan import create_fan_routes
from app.controllers.redfish.thermal import create_thermal_routes
from app.controllers.configuration import configuration_bp
from app.controllers.control_mode import control_mode_bp
from app.controllers.cdu import create_components_routes
from app.controllers.address import address_bp
from app.models import SnmpAPP
from app.models.plugins import Plugin

def create_routes(app: Quart):
    # 使用绝对路径来配置静态文件服务，确保路径的准确性
    import os
    static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../static_resources')

    # 先注册蓝图，确保API路由优先匹配
    app.register_blueprint(configuration_bp, url_prefix='/cdu')
    app.register_blueprint(control_mode_bp, url_prefix='/cdu')
    app.register_blueprint(address_bp, url_prefix='/cdu')
    # app.register_blueprint(cdu_bp, url_prefix='/cdu')
    create_components_routes(app, '/cdu')
    create_thermal_routes(app, '/redfish/v1/Chassis/1/Thermal')

    # @app.route('/redfish/v1/SessionService/Sessions', methods=['POST'])
    # async def create_session():
    #     data = await request.get_json()
    #     username = data.get('UserName')
    #     password = data.get('Password')
    #     if username == 'admin' and password == 'admin':
    #         return jsonify({'message': 'Session created successfully'}), 201
    #     else:
    #         return jsonify({'error': 'Invalid credentials'}), 401
    
    @app.route("/assets/<path:filename>")
    async def serve_static(filename: str):
        return await send_from_directory(f"{static_dir}/assets", filename)

    # 提供 HTML 文件，catch_all路由应该最后注册，避免覆盖API路由
    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>", methods=["GET"])
    async def catch_all(path):
        return await send_from_directory(f"{static_dir}", "index.html")

    # create_fan_routes(app, '/redfish/v1/Chassis/1/Thermal')


def bind_get_request(snmp_app: SnmpAPP, ):
    from app import plugin_manager

    # python 3.7 以上版本遍历字典，遍历顺序与注册顺序一致, 所以可以直接遍历插件字典
    # 注册插件oid
    i = 1
    for _, plugin in plugin_manager.plugin_dict.items():
        j = 1
        devices = plugin.config.get('devices', {})
        # plugin = plugin_manager.get_plugin_by_name(key)
        for sensor_id, value in devices.items():
            k = 0
            for device_key in value:
                k += 1
                item_key = device_key
                current_plugin = plugin  # 绑定当前插件实例

                def closure_factory(plugin_ref: Plugin, key_ref: str, sensor_id: str):
                    def handler():
                        sensor = plugin_ref.get_sensor_by_name(sensor_id)
                        if sensor is None:
                            return 'N/A'
                        return sensor._format_data(key_ref)
                    return handler

                handler = closure_factory(current_plugin, item_key, sensor_id)
                snmp_app.oid(f"1.3.5.1.2.1.{i}.{j}.{k}", methods=['GET', 'GETNEXT'])(handler)
            j += 1
        i += 1

def bind_set_request(snmp_app: SnmpAPP, ):
    from app import plugin_manager

    # 注册插件oid
    i = 1
    for name, plugin in plugin_manager.plugin_dict.items():
        j = 1
        # plugin = plugin_manager.get_plugin_by_name(key)
        if not plugin_manager.check_plugin_can_write(name):
            continue
        devices = plugin.config.get('devices', {})
        defaults = plugin.config.get('defaults', {})
        for _, value in devices.items():
            k = 0
            for device_key in value:
                k += 1
                item_key = device_key
                write_method = defaults['param_defaults'].get(device_key, {}).get('write_method', None)
                if write_method is None:
                    continue
                current_plugin = plugin  # 绑定当前插件实例

                def closure_factory(plugin_ref, key_ref, index_ref):
                    def handler(val):
                        res = plugin_ref.write_modbus({key_ref: int(val)}, str(index_ref))
                        
                        return  res.code == 0 
                    return handler

                handler = closure_factory(current_plugin, item_key, j)
                snmp_app.oid(f"1.3.5.1.2.2.{i}.{j}.{k}", methods=['SET'])(handler)
            j += 1
        i += 1

    return snmp_app
