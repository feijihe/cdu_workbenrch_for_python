class PID:
    def __init__(self, option: dict):
        self.kp = option['Kp']
        self.ki = option['Ki']  
        self.kd = option['Kd']
        self.dt = option.get('Dt', 1)
        self.taget_value = option['taget_value']
        self.integral = 0
        self.previous_error = 0
        self.max_value = option.get('max_value', 100)
        self.min_value = option.get('min_value', 20)
    
    def change_value(self, option: dict):
        self.kp = option.get('Kp', self.kp)
        self.ki = option.get('Ki', self.ki)
        self.kd = option.get('Kd', self.kd)
        self.dt = option.get('Dt', self.dt)
        self.taget_value = option.get('taget_value', self.taget_value)
        self.max_value = option.get('max_value', self.max_value)
        self.min_value = option.get('min_value', self.min_value)
    
    def calculate(self, current_value, last_value = 0):
        error = abs(self.taget_value - current_value)

        self.integral += error * self.dt
        derivative = (error - self.previous_error) / self.dt

        self.previous_error = error
        result = self.kp * error + self.ki * self.integral + self.kd * derivative + last_value
        if result > self.max_value:
            result = self.max_value
        elif result < self.min_value:
            result = self.min_value

        return result
    
    def reset(self):
        self.integral = 0
        self.previous_error = 0