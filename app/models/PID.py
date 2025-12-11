class PID:
    def __init__(self, option: dict):
        self.kp = option['Kp']
        self.ki = option['Ki']
        self.kd = option['Kd']
        self.dt = option.get('Dt', 1)
        self.target_value = option['target_value']
        self.integral = 0
        self.previous_error = 0
        self.max_value = option.get('max_value', 100)
        self.min_value = option.get('min_value', 0)
    
    def change_option(self, option: dict):
        self.kp = option.get('Kp', self.kp)
        self.ki = option.get('Ki', self.ki)
        self.kd = option.get('Kd', self.kd)
        self.dt = option.get('Dt', self.dt)
        self.target_value = option.get('target_value', self.target_value)
        self.max_value = option.get('max_value', self.max_value)
        self.min_value = option.get('min_value', self.min_value)
    
    def calculate(self, current_value, last_value = 0, flag = 1, target_value=None):
        _target_value = target_value or self.target_value
        error = (_target_value - current_value) * flag

        self.integral += error * self.dt
        derivative = (error - self.previous_error) / self.dt

        self.previous_error = error
        result = self.kp * error + self.ki * self.integral + self.kd * derivative + last_value
        result = max(self.min_value, min(self.max_value, result))
        # print('PID参数:', self.kp, self.ki, self.kd, self.dt, self.target_value, self.max_value, self.min_value)
        # print(f'目标值: {self.target_value}, 当前值: {current_value:.2f}, 误差: {error:.2f}, 积分: {self.integral:.2f}, 微分项: {derivative:.2f}, 输出: {result:.2f}')

        return result
    
    def reset(self):
        self.integral = 0
        self.previous_error = 0