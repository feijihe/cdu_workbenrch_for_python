from quart import Blueprint, request, jsonify
from app.controllers.utils import get_response_data

address_bp = Blueprint("address", __name__)

@address_bp.route('/modbus/address', methods=["get"])
def get_address_type():
    from app import plugin_manager, alarm_config, run_config, pid_params_config, sensors_conection_config
    
    sensor_address_list = []
    for plugin in plugin_manager.plugin_dict.values():
        sensor_address_list.extend(plugin._address_config_list)
    
    for config in alarm_config.config['single'].values():
        for cfg in config:
            sensor_address_list.append({
                "address": cfg['address'],
                "description": cfg.get('description', '')
            })


    return jsonify(get_response_data(sensor_address_list)), 200