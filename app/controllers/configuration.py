from quart import Blueprint, request, jsonify

configuration_bp = Blueprint("configuration", __name__)

@configuration_bp.route("/configuration", methods=["GET"])
async def get_configuration():
    from app import setting_object

    config = setting_object.config
    return jsonify({"code": 0, "message": "", "data": config}), 200

@configuration_bp.route("/configuration", methods=["POST"])
async def set_configuration():
    from app import setting_object

    json_data = await request.json
    # 遍历请求字段替换原配置
    for key, value in json_data.items():
        setting_object.config[key] = value

    result = setting_object.save_config()
    if not result:
        return jsonify({"code": 1, "message": "set config failed"}), 200, {"Content-Type": "application/json"}

    return jsonify({"code": 0, "message": "set config successful"}), 200, {"Content-Type": "application/json"}

@configuration_bp.route("/configuration/default", methods=["GET"])
def get_default_configuration():
    from app import setting_object

    default_config = setting_object.get_default_config()

    return jsonify({"code": 0, "message": "", "data": default_config}), 200, {"Content-Type": "application/json"}

