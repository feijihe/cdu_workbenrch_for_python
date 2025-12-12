from .Light import Light

class Buzzer(Light):
    def __init__(self, address=771, state=0) -> None:
        super().__init__(address, state)