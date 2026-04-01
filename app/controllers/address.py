from quart import Blueprint, jsonify
from app.controllers.utils import get_response_data

address_bp = Blueprint("address", __name__)

@address_bp.route('/modbus/address', methods=["get"])
def get_address_type():
    from app import plugin_manager
    from app.models.ModbusConfigStore import mb_config_store
    
    sensor_address_list = []
    for plugin in plugin_manager.plugin_dict.values():
        sensor_address_list.extend(plugin._address_config_list)
    
    sensor_address_list.extend(plugin_manager._computed_address_config_list)

    for item in mb_config_store.address_config.values():
        for address_item in item.values():
            sensor_address_list.append({
                "address": address_item['address'],
                "data_type": address_item['data_type'],
                "description": address_item.get('description', ''),
                "decimal_places": address_item.get('decimal_places', 0)
            })

    return jsonify(get_response_data(sensor_address_list)), 200