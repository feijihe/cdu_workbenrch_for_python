from quart import Quart, jsonify, request
import time
from app.controllers.utils import get_response_data, validate_system_run
from app.models.Emiter import emiter

def create_components_routes(app: Quart, path: str):
    from app import plugin_manager

    @app.route(f"{path}/components/<string:name>", methods=["GET"])
    async def get_components(name: str):
        if name == 'Sensors':
            data = plugin_manager.get_all_sensor_data()
            
            return jsonify(get_response_data(data)), 200
        if name =='Components':
            data = plugin_manager.get_all_component_data()
            return jsonify(get_response_data(data)), 200

        plugin = plugin_manager.get_plugin_by_name(name)
        if plugin is None:
            return jsonify({
                "message": f"Thermal device {name} not found",
                "code": 1
            }), 404

        try:
            result = plugin.get_cdu_data()
            return jsonify(get_response_data(result)), 200
        except Exception as e:
            return jsonify({
                "message": "Modbus操作失败: " + str(e),
                "code": 1,
            }), 500
    
    @app.route(f"{path}/components/<string:name>/<string:id>", methods=["GET"])
    async def get_component_by_id(name: str, id: str):
        plugin = plugin_manager.get_plugin_by_name(name)
        if plugin is None:
            return jsonify({
                "message": f"Thermal device {name} with ID {id} not found",
                "code": 1
            }), 404

        try:
            valid, result = plugin.validate_query(id) # 校验查询参数是否合法

            if not valid:
                return jsonify(result), 400

            response = plugin.get_cdu_data_by_id(id)

            return jsonify(get_response_data(response)), 200
        except Exception as e:
            return jsonify({
                "message": "Modbus操作失败: " + str(e),
                "code": 1
            }), 500
    
    @app.route(f"{path}/components/<string:name>", methods=["PATCH"])
    async def set_components(name: str):
        if not validate_system_run():
            return jsonify({"message": "系统未运行", "code": 1}), 400

        if not plugin_manager.check_plugin_can_write(name):
            return jsonify({
                "message": f"Thermal device {name} not found",
                "code": 1
            }), 404
        values = await request.json
        if(values is None):
            return jsonify({"error": 'values is None'}), 400

        plugin = plugin_manager.get_plugin_by_name(name)
        try:
            response = plugin.write_modbus(values, None)

            return jsonify(response), 200
        except Exception as e:
            return jsonify({
                "message": "Modbus操作失败: " + str(e),
                "code": 1,
            }), 500
    
    @app.route(f"{path}/components/<string:name>/<string:id>", methods=["PATCH"])
    async def set_component_by_id(name: str, id: str):
        if not validate_system_run():
            return jsonify({"message": "系统未运行", "code": 1}), 400
        
        if not plugin_manager.check_plugin_can_write(name):
            return jsonify({
                "message": f"Thermal device {name} not found",
                "code": 1
            }), 404
        values = await request.json
        if(values is None):
            return jsonify({"error": 'values is None'}), 400

        plugin = plugin_manager.get_plugin_by_name(name)
        try:
            valid, result = plugin.validate_query(id) # 校验查询参数是否合法
            print(f'validate_query {id} result: {valid}')

            if not valid:
                return jsonify(result), 400
            

            success, msg = plugin.write_modbus(values, id)
            if not success:
                return jsonify({
                    "message": msg,
                    "code": 1,
                }), 400

            return jsonify({
                "message": msg,
                "code": 0,
            }), 200
        except Exception as e:
            return jsonify({
                "message": "Modbus操作失败: " + str(e),
                "code": 1,
            }), 500

    @app.route(f"{path}/sensors", methods=["GET"])
    async def get_all_sensors():
        data = plugin_manager.get_all_sensor_data()
            
        return jsonify(get_response_data(data)), 200

    @app.route(f"{path}/system-state", methods=["GET"])
    async def get_system_state():
        from app import system_info
        return jsonify(get_response_data({
            "status": 1 if system_info['run'] else 0
        })), 200
    
    @app.route(f"{path}/system-state", methods=["POST"])
    async def set_system_state():
        values = await request.json
        if(values is None):
            return jsonify({"error": 'values is None'}), 400
        if 'status' not in values:
            return jsonify({"error": 'status is None'}), 400
        status = values['status']
        if status not in [0, 1]:
            return jsonify({"error": 'status is invalid'}), 400
        
        is_success = emiter.emit('change_system_run_state', status == 1)

        return jsonify({
            'code': 0 if is_success else 1,
            'message': 'success' if is_success else 'failed',
        }), 200
