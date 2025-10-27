import json
import os

EVENT_NAME = 'change'

class FileStore:
    def __init__(self, config_path: str, default_path: str):
        self.config_path = config_path
        self.default_path = default_path
        self.config_change_callback = {}

        if not os.path.exists(self.config_path):
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            self.config = self.get_default_config()
            self.save_config()
        else:
            self.config = self.load_config()
    
    def load_config(self):
        with open(self.config_path, "r") as f:
            config = json.load(f) 
        return config
    
    def save_config(self) -> bool:
        try:
            with open(self.config_path, "w") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
            self.config = self.load_config()
            if self.config_change_callback[EVENT_NAME]:
                self.config_change_callback[EVENT_NAME](self.config)
            return True
        except Exception as e:
            print(e)
            return False

    def change(self):
        def decorator(func):
            self.config_change_callback[EVENT_NAME] = func
        return decorator

    def get_default_config(self):
        if os.path.exists(self.default_path):
            with open(self.default_path, "r") as f:
                config = json.load(f)
            return config
        return {}
