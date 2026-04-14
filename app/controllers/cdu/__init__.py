from quart import Quart, jsonify, request
from app.controllers.utils import get_response_data, validate_system_run, human_readable_size
from app.models.Emiter import emiter

def create_components_routes(app: Quart, path: str):
    from app import plugin_manager

    @app.route(f"{path}/components/<string:name>", methods=["GET"])
    async def get_components(name: str):
        if name == 'Sensors':
            data = plugin_manager.get_all_sensor_data()
            
            return jsonify(get_response_data(data)), 200
        if name =='Components':
            data = plugin_manager.get_all_component_state()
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
        if plugin is None:
            return jsonify({
                "message": f"Thermal device {name} not found",
                "code": 1
            }), 404
        try:
            is_success, msg = plugin.set_sensor_value(values, None)
            if not is_success:
                return jsonify({
                    "message": msg,
                    "code": 1,
                }), 200

            return jsonify({
                "message": msg,
                "code": 0,
            }), 200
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
        if values is None:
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
            
            success, msg = plugin.set_sensor_value(values, id)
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

    @app.route(f"{path}/components", methods=["GET"])
    async def get_all_components():
        data = plugin_manager.get_all_component_state()
        data['Tank'] = 1
        data['PHE'] = 1
        data['C1'] = 1
        data['C2'] = 1
        data['LL1'] = 1
        data['R1'] = 1
        data['E_Tank'] = 1

        return jsonify(get_response_data(data)), 200

    @app.route(f"{path}/system-state", methods=["GET"])
    async def get_system_state():
        from app import system_state
        return jsonify(get_response_data({
            "status": 1 if system_state.state else 0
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
        
        is_success = emiter.emit('change_system_run_state', status == 1, True)

        return jsonify({
            'code': 0 if is_success else 1,
            'message': 'success' if is_success else 'failed',
        }), 200

    # @app.route(f"{path}/settings", methods=['GET'])
    # def get_settings():
    #     from app import setting_object

    #     config = setting_object.config
    #     return jsonify({"code": 0, "message": "", "data": config}), 200
    
    # @app.route(f"{path}/settings", methods=["POST"])
    # async def set_settings():
    #     from app import setting_object

    #     json_data = await request.json
    #     # 遍历请求字段替换原配置
    #     for key, value in json_data.items():
    #         setting_object.config[key]['value'] = value

    #     result = setting_object.save_config()
    #     if not result:
    #         return jsonify({"code": 1, "message": 'save error'})
    #     return jsonify({'code': 0, "message": 'save successful'})

    @app.route(f"{path}/data-logs", methods=["GET"])
    async def get_log_files():
        import os
        import time
        log_dir = 'logs/datas'
        
        try:
            # 检查目录是否存在
            if not os.path.exists(log_dir):
                return jsonify(get_response_data({"files": []})), 200
            
            # 获取目录下所有文件及其详细信息
            file_details = []
            for f in os.listdir(log_dir):
                file_path = os.path.join(log_dir, f)
                if os.path.isfile(file_path):
                    # 获取文件统计信息
                    stat_info = os.stat(file_path)
                    file_details.append({
                        "name": f,
                        "size": stat_info.st_size,  # 文件大小（字节）
                        "size_human": human_readable_size(stat_info.st_size),  # 人类可读的文件大小
                        "mtime": int(stat_info.st_mtime * 1000),  # 修改时间（13位毫秒级时间戳）
                        "mtime_str": time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(stat_info.st_mtime)),  # 格式化的修改时间
                        "ctime": int(stat_info.st_ctime * 1000),  # 创建/状态更改时间（13位毫秒级时间戳）
                        "ctime_str": time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(stat_info.st_ctime))  # 格式化的创建时间
                    })
            
            # 按修改时间排序，最新的在前
            file_details.sort(key=lambda x: x['mtime'], reverse=True)
            
            return jsonify(get_response_data({"files": file_details})), 200
        except Exception as e:
            return jsonify({
                "message": "获取日志文件失败: " + str(e),
                "code": 1,
            }), 500
    
    @app.route(f"{path}/data-logs/download", methods=["POST"])
    async def download_log_file():
        import os
        import zipfile
        import tempfile
        from quart import send_from_directory
        
        log_dir = 'logs/datas'
        zip_file_path = None
        
        try:
            # 获取请求参数
            data = await request.get_json()
            if not data:
                return jsonify({"message": "缺少请求参数", "code": 1}), 400
            
            # 确保日志目录存在
            if not os.path.exists(log_dir):
                return jsonify({"message": f"日志目录不存在: {log_dir}", "code": 1}), 404
            
            # 单文件下载
            if 'file' in data:
                file_name = data['file']
                file_path = os.path.join(log_dir, file_name)
                
                if not os.path.isfile(file_path):
                    return jsonify({"message": "文件不存在", "code": 1}), 404
                
                # 使用更明确的方式发送文件，手动设置响应头
                directory = os.path.dirname(file_path)
                filename = os.path.basename(file_path)
                
                # 直接发送文件并设置正确的Content-Disposition头
                response = await send_from_directory(
                    directory,
                    filename,
                    as_attachment=True,
                    attachment_filename=file_name
                )
                # 明确设置Content-Type头
                response.headers['Content-Type'] = 'application/octet-stream'
                return response
            
            # 多文件下载
            elif 'files' in data:
                files_to_download = data['files']
                if not files_to_download or not isinstance(files_to_download, list):
                    return jsonify({"message": "文件列表无效", "code": 1}), 400
                
                # 收集有效文件
                valid_files = []
                for file_name in files_to_download:
                    file_path = os.path.join(log_dir, file_name)
                    if os.path.isfile(file_path):
                        valid_files.append((file_name, file_path))
                
                if not valid_files:
                    return jsonify({"message": "没有有效的文件可供下载", "code": 1}), 404
                
                # 创建临时zip文件
                with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as temp_zip:
                    zip_file_path = temp_zip.name
                
                # 将文件添加到zip
                try:
                    with zipfile.ZipFile(zip_file_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                        for file_name, file_path in valid_files:
                            zipf.write(file_path, arcname=file_name)
                except Exception as zip_error:
                    _cleanup_temp_file(zip_file_path)
                    return jsonify({"message": f"创建压缩文件失败: {str(zip_error)}", "code": 1}), 500
                
                # 使用send_from_directory并手动设置响应头来确保下载正确触发
                import os
                from quart import send_from_directory
                zip_dir = os.path.dirname(zip_file_path)
                zip_filename = os.path.basename(zip_file_path)
                
                # 直接发送ZIP文件并设置明确的下载头
                response = await send_from_directory(
                    zip_dir,
                    zip_filename,
                    as_attachment=True,
                    attachment_filename='logs_backup.zip'
                )
                # 确保设置正确的Content-Type和Content-Disposition头
                response.headers['Content-Type'] = 'application/zip'
                response.headers['Content-Disposition'] = f'attachment; filename="logs_backup.zip"'
                return response
            
            else:
                return jsonify({"message": "请提供file或files参数", "code": 1}), 400
                
        except Exception as e:
            _cleanup_temp_file(zip_file_path)
            print(f"下载文件异常: {str(e)}")
            return jsonify({"message": f"下载失败: {str(e)}", "code": 1}), 500

    def _cleanup_temp_file(file_path):
        import os
        """清理临时文件"""
        if file_path and os.path.exists(file_path):
            try:
                os.unlink(file_path)
            except Exception as e:
                print(f"清理临时文件失败: {str(e)}")

    @app.route(f"{path}/history-data", methods=['GET'])
    async def get_history_data():
        """获取历史数据"""
        from app.utils.query_data import query_data

        start = request.args.get("start")  # 获取查询参数中的开始时间戳
        if start is not None:
            start = int(start)
        else:
            return jsonify({"message": "start is None", "code": 1}), 400

        end = request.args.get("end")  # 获取查询参数中的结束时间戳
        if end is not None:
            end = int(end)
        else:
            return jsonify({"message": "end is None", "code": 1}), 400
        if end < start:
            return jsonify({"message": "end must be greater than start", "code": 1}), 400
        step = request.args.get("step", "1s")  # 获取查询参数中的步长，默认为1m
        if not step.endswith("s") and not step.endswith("m") and not step.endswith("h"):
            return jsonify({"message": "步长格式错误，单位必须为s、m或h", "code": 1}), 400

        if not step[:-1].isdigit():
            return jsonify({"message": "步长格式错误，数字部分必须为整数", "code": 1}), 400
        
        data = query_data(start, end, step, [])

        return jsonify(get_response_data(data)), 200
