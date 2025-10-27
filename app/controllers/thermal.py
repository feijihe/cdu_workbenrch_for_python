from typing import Any


from turtle import update
from unittest import result
from quart import Quart, jsonify, request
import time
# from app.utils import get_response_data
from app.controllers.utils import get_redfish_result, get_redfish_error_result, redfish_version
from app.controllers.ErrorValidator import error_validator

def create_thermal_routes(app: Quart, path: str):
    from app import plugin_manager

    @app.route(f"{path}", methods=["GET"])
    @error_validator.validator()
    async def get_thermal():
        data = plugin_manager.get_all_plugin_data()
        # result.update(data)

        return jsonify(get_redfish_result(data, "Thermal", "Thermal")), 200

    @app.route(f"{path}/<string:name>", methods=["GET"])
    @error_validator.validator()
    async def get_thermal_name(name: str):
        if name == 'Sensors':
            data = plugin_manager.get_all_sensor_data()
            # data = measure_time(plugin_manager.get_all_plugin_data)
            
            return get_redfish_result(data, "Sensors", "Sensor")
        if name =='Components':
            data = plugin_manager.get_all_component_data()
            return get_redfish_result(data, "Components", "Component")

        plugin = plugin_manager.get_plugin_by_name(name)
        if plugin is None:
            return jsonify(get_redfish_error_result(f"Thermal device {name} not found", 1)), 404

        try:
            result = plugin.get_data()
            
            return jsonify(get_redfish_result({name: result}, name, name)), 200
        except Exception as e:
            import traceback
            traceback.print_exc()
            return jsonify(get_redfish_error_result(str(e), 1)), 500
    
    @app.route(f"{path}/<string:name>/<string:id>", methods=["GET"])
    @error_validator.validator()
    async def get_thermal_by_id(name: str, id: str):
        print(f'id: {id}, name: {name}')
        plugin = plugin_manager.get_plugin_by_name(name)
        if plugin is None:
            return jsonify(get_redfish_error_result(f"Thermal device {name} with ID {id} not found", 1)), 404

        try:
            valid, result = plugin.validate_query(id) # 校验查询参数是否合法

            if not valid:
                return jsonify(result), 400

            response = plugin.get_data_by_id(id)

            return jsonify(get_redfish_result(response, name, name)), 200
        except Exception as e:
            return jsonify(get_redfish_error_result("Modbus操作失败: " + str(e), 1)), 500
    
    @app.route(f"{path}/<string:name>", methods=["PATCH"])
    @error_validator.validator()
    async def set_thermal(name: str):
        if not plugin_manager.check_plugin_can_write(name):
            return jsonify({
                "message": f"Thermal device {name} not found",
                "code": 1
            }), 404
        body = await request.json
        if(body is None):
            return jsonify(get_redfish_error_result("values is None", 1)), 400
        
        values = []
        id_set = set()
        if not isinstance(body, list):
            # 去重，按照后的为准
            body = [body]
            for item in body.reverse():
                oem = item.get('Oem', None)
                odata_id = item.get('@odata.id', None)
                if oem is None or odata_id is None:
                    return jsonify(get_redfish_error_result("Oem or @odata.id is None", 1)), 400
                if not odata_id in id_set:
                    id_set.add(odata_id)
                    values.insert(0, item)

        plugin = plugin_manager.get_plugin_by_name(name)
        try:
            success, result = plugin.write_modbus(values)
            if not success:
                return jsonify(result), 500
            
            return jsonify(result), 200
        except Exception as e:
            return jsonify(get_redfish_error_result("异常错误: " + str(e), 1)), 500
    
    # @app.route(f"{path}/<string:name>/<string:id>", methods=["PATCH"])
    # @error_validator.validator()
    # async def set_thermal_by_id(name: str, id: str):
    #     if not plugin_manager.check_plugin_can_write(name):
    #         return jsonify({
    #             "message": f"Thermal device {name} not found",
    #             "code": 1
    #         }), 404
    #     values = await request.json
    #     if(values is None):
    #         return jsonify({"error": 'values is None'}), 400

    #     plugin = plugin_manager.get_plugin_by_name(name)
    #     try:
    #         valid, result = plugin.validate_query(id) # 校验查询参数是否合法

    #         if not valid:
    #             return jsonify(result), 400

    #         res = plugin.write_modbus(values, id)

    #         return jsonify({
    #             "@odata.id": request.path,
    #             "@odata.type": f"#Thermal.{plugin.redfish_version}.Thermal",
    #             "@odata.context": f"/redfish/v1/$metadata#Thermal.{plugin.redfish_version}.Thermal",
    #             "Id": name,
    #             "Name": name,
    #             name: res
    #         }), 200
    #     except Exception as e:
    #         return jsonify({
    #             "message": "Modbus操作失败: " + str(e),
    #             "code": 1,
    #         }), 500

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
