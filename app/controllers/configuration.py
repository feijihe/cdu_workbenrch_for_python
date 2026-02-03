from quart import Blueprint, request, jsonify

configuration_bp = Blueprint("configuration", __name__)

@configuration_bp.route("/configuration", methods=["GET"])
async def get_configuration():
    from app import params_setting_config
    from app import plugin_manager

    config = params_setting_config.config
    valve_plugin = plugin_manager.get_plugin_by_name('Valves')
    res = {}
    for key, value in config.items():
        res[key] = value.get('value', 0)
    if valve_plugin:
        res.update({"valve": valve_plugin.sensors['Valve1']._format_data('DutyCycle')})
    return jsonify({"code": 0, "message": "", "data": res}), 200

@configuration_bp.route("/configuration", methods=["POST"])
async def set_configuration():
    from app import params_setting_config

    json_data = await request.json
    # 遍历请求字段替换原配置
    for key, value in json_data.items():
        params_setting_config.config[key]['value'] = value

    result = params_setting_config.save_config()
    if not result:
        return jsonify({"code": 1, "message": "set config failed"}), 200, {"Content-Type": "application/json"}

    return jsonify({"code": 0, "message": "set config successful"}), 200, {"Content-Type": "application/json"}

# @configuration_bp.route("/configuration/default", methods=["GET"])
# def get_default_configuration():
#     from app import setting_object

#     default_config = setting_object.get_default_config()

#     return jsonify({"code": 0, "message": "", "data": default_config}), 200, {"Content-Type": "application/json"}

