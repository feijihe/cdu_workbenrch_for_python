class SystemState():
    def __init__(self):
        pass

    @property
    def state(self):
        from app import run_config

        return bool(run_config.config['MB_server_config']['system_run']['value'])

    def set_state(self, state):
        from app import run_config
        
        run_config.config['MB_server_config']['system_run']['value'] = state