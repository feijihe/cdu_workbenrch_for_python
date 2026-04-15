
class DebugMode:
    def __init__(self, oepn: bool = False):
        self.open = oepn
        pass

    def change(self, open: bool):
        if open == self.open:
            return
        self._open_handle() if open else self._close_handle()
    
    def _open_handle(self):
        """
        开启调试模式, 关闭蜂鸣器
        """
        from app import buzzer
        self.open = True
        if buzzer:
            buzzer.close()

    def _close_handle(self):
        """
        关闭调试模式
        """
        self.open = False
