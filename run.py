from app import create_quart_app
from app.utils import get_global_config

global_config = get_global_config()

app = create_quart_app(global_config)
if __name__ == '__main__':

    http_config = global_config['http']
    app.run(host=http_config['host'], port=http_config['port'], debug=False)
    
