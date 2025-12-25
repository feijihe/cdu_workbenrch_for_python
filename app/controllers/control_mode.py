from quart import Blueprint, request, jsonify, current_app
# from app.utils import get_response_data

control_mode_bp = Blueprint("control_mode", __name__)

@control_mode_bp.route('/control-mode', methods=["GET"])
def get_control_mode():
    """获取当前控制模式"""
    current_mode = current_app.control_mode.get_current_mode()  # type: ignore # 假设ControlMode类有get_current_mode方法
    return jsonify({"code": 0, "data": {"mode": current_mode}}), 200


@control_mode_bp.route('/control-mode', methods=["POST"])
async def set_control_mode():
    """设置当前控制模式"""
    data = await request.get_json()  # 从请求体中获取JSON数据
    mode = data.get("mode")  # 从JSON数据中获取mode字段
    if mode is None:
        return jsonify({"code": 1, "error": "Missing mode field"}), 400  # 如果mode字段不存在，返回错误响应

    # logger.info(f"set_control_mode: {mode}")
    result = current_app.control_mode.set_current_mode(mode) # type: ignore

    return jsonify({
        "code": 0 if result else 1,
        "message": f"Control mode set {'successfully' if result else 'unsuccessfully'}"
        }), 200  # 返回成功响应