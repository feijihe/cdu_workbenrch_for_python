from quart import request

redfish_version = "v1_7_0"

def get_redfish_result(id, message, severity="Ok"):
    return {
        '@Message.ExtendedInfo': [
            {
                "@odata.type": f"#Message.{redfish_version}.Message",
                "MessageId": id,
                "Message": message,
                "Severity": severity,
            }
        ]
    }

def get_redfish_error_result(message, code):
    return {
        "error": {
            "code": code,
            "message": message,
            "@Message.ExtendedInfo": [
                {
                    "@odata.type": f"#Message.{redfish_version}.Message",
                    "MessageId": code,
                    "Message": message,
                }
            ]
        }
    }

def get_redfish_thermal_result(data, id, name):
    result = {
        "@odata.id": request.path,
        "@odata.type": f"#Thermal.{redfish_version}.Thermal",
        "@odata.context": f"/redfish/v1/$metadata#Thermal.{redfish_version}.Thermal",
        "Id": id,
        "Name": name,
    }
    result.update(data)
    return result

def get_response_data(result):
    return {
        "code": 0,
        "data": result,
        "message": ""
    }

def validate_system_run():
    from app import system_info
    
    return system_info.get('run')
