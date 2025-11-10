from quart import jsonify, request
from functools import wraps
import base64
from app.controllers.utils import get_redfish_error_result



class ErrorValidator:
    def __init__(self):
        pass

    def check_client_connected(self):
        from app import modbus_client_manager

        if not modbus_client_manager.connected:
            return False, jsonify(get_redfish_error_result("Modbus client not connected", "Base.1.0.GeneralError"))

        return True, None

    # 校验 X-Auth-Token 头是否存在
    def check_auth_header(self):
        headers = request.headers
        authorization = headers.get('Authorization')
        if authorization:
            basic_auth = authorization.split(' ')[1]
            try:
                decoded = base64.b64decode(basic_auth).decode('utf-8')
                username, password = decoded.split(':')
                if username == 'admin' and password == 'admin':
                    return True, None
            except:
                return False, jsonify(get_redfish_error_result("Authorization header format error", "Base.1.0.GeneralError"))

            return False, jsonify(get_redfish_error_result("Authorization header missing", "Base.1.0.GeneralError"))
    
    def validator(self):
        def decorator(f):
            @wraps(f)
            async def wrapper(*args, **kwargs):
                try:
                    # 校验 Authorization 头
                    is_auth_valid, error_auth_response = self.check_auth_header()
                    if not is_auth_valid:
                        return error_auth_response, 401
                    
                    # 校验 Modbus 客户端是否连接
                    is_client_connected, error_client_response = self.check_client_connected()
                    if not is_client_connected:
                        return error_client_response, 400

                    return await f(*args, **kwargs)
                except Exception as e:
                    return jsonify({'error': str(e)}), 400
            return wrapper
        return decorator

error_validator = ErrorValidator()
