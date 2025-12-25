from typing import Any
from unittest import result
from quart import Quart, jsonify, request
import time
# from app.utils import get_response_data
from app.controllers.utils import get_redfish_thermal_result, get_redfish_error_result, get_redfish_result, validate_system_run
from app.controllers.ErrorValidator import error_validator

def create_thermal_routes(app: Quart, path: str):
    from app import plugin_manager

    @app.route(f"{path}", methods=["GET"])
    @error_validator.validator()
    async def get_thermal():
        data = plugin_manager.get_all_plugin_data()

        return jsonify(get_redfish_thermal_result(data, "Thermal", "Thermal")), 200

    @app.route(f"{path}/<string:name>", methods=["GET"])
    @error_validator.validator()
    async def get_thermal_name(name: str):
        plugin = plugin_manager.get_plugin_by_name(name)
        if plugin is None:
            return jsonify(get_redfish_error_result(f"Thermal device {name} not found", 1)), 404

        try:
            result = plugin.get_redfish_data()
            
            return jsonify(get_redfish_thermal_result({name: result}, name, name)), 200
        except Exception as e:
            import traceback
            traceback.print_exc()
            return jsonify(get_redfish_error_result(str(e), 1)), 500
    
    @app.route(f"{path}/<string:name>/<string:id>", methods=["GET"])
    @error_validator.validator()
    async def get_thermal_by_id(name: str, id: str):
        plugin = plugin_manager.get_plugin_by_name(name)
        if plugin is None:
            return jsonify(get_redfish_error_result(f"Thermal device {name} with ID {id} not found", 1)), 404

        try:
            valid, result = plugin.validate_query(id) # 校验查询参数是否合法

            if not valid:
                return jsonify(result), 400

            response = plugin.get_redfish_data_by_id(id)

            return jsonify(get_redfish_thermal_result(response, name, name)), 200
        except Exception as e:
            import traceback
            traceback.print_exc()
            return jsonify(get_redfish_error_result("Modbus操作失败: " + str(e), 1)), 500
    
    @app.route(f"{path}/<string:name>", methods=["PATCH"])
    @error_validator.validator()
    async def set_thermal(name: str):
        if not validate_system_run():
            return jsonify(get_redfish_error_result("系统未运行", 1)), 400

        if not plugin_manager.check_plugin_can_write(name):
            return jsonify({
                "message": f"Thermal device {name} not found",
                "code": 1
            }), 404
        body = await request.json
        if(body is None):
            return jsonify(get_redfish_error_result("values is None", 1)), 400
        
        plugin = plugin_manager.get_plugin_by_name(name)
        if plugin is None:
            return jsonify({
                "message": f"Thermal device {name} not found",
                "code": 1
            }), 404
        try:
            valid, result = plugin.validate_body(body)
            if not valid:
                return jsonify(get_redfish_error_result(result, 1)), 400
            success, result = plugin.write_modbus(body)
            if not success:
                return jsonify(get_redfish_error_result(result, 1)), 500
            
            return jsonify(get_redfish_result(1, result)), 200
        except Exception as e:
            return jsonify(get_redfish_error_result("异常错误: " + str(e), 1)), 500
    
    @app.route(f"{path}/<string:name>/<string:id>", methods=["PATCH"])
    @error_validator.validator()
    async def set_thermal_by_id(name: str, id: str):
        if not validate_system_run():
            return jsonify(get_redfish_error_result("系统未运行", 1)), 400
        
        if not plugin_manager.check_plugin_can_write(name):
            return jsonify({
                "message": f"Thermal device {name} not found",
                "code": 1
            }), 404
        values = await request.json
        if(values is None):
            return jsonify({"error": 'values is None'}), 400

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
            valid, result = plugin.validate_body(values)
            if not valid:
                return jsonify(result), 400
            success, res = plugin.write_modbus(values, id)
            if not success:
                return jsonify(get_redfish_error_result(res, 1)), 500

            return jsonify(get_redfish_result(1, res)), 200
        except Exception as e:
            return jsonify({
                "message": "Modbus操作失败: " + str(e),
                "code": 1,
            }), 500

def check_name_safe(name) -> bool:
    name_list = ('Fans', 'Pump', 'Temperature', 'Pressure', 'Flow')

    return name in name_list

def measure_time(func, *args, **kwargs):
    start_time = time.perf_counter()
    result = func(*args, **kwargs)
    end_time = time.perf_counter()
    execution_time = end_time - start_time
    print(f"函数 {func.__name__} 执行时间: {execution_time:.6f} 秒")
    return result


async def timing_async(func, *args, **kwargs):
    start_time = time.perf_counter()
    result = await func(*args, **kwargs)
    end_time = time.perf_counter()
    print(f"异步函数 {func.__name__} 执行时间: {end_time - start_time:.6f} 秒")
    return result
