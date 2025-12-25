from typing import Literal, Optional, TypedDict
from app.utils import get_formatted_datetime, schedule_cron_job
from datetime import datetime


AlarmType = Literal['real_time', 'history']

class OptionsType(TypedDict):
    type: str
    severity: Literal['Low', 'Medium', 'High']
    description: str
    value: str
    status: Literal['Active', 'Acknowledged']

class AlarmLog:
    def __init__(self, log_file_path: str = 'log/alarm_log.txt'):
        self.alarm_log = {
            "real_time": [],
            'history': [],
        }
        self.log_file_path = log_file_path

        # 每天0点保存一次报警日志
        schedule_cron_job(self.save_log_2_file, "0 0 * * *")

    def add_alarm(self, alarm_type: AlarmType, options: OptionsType):
        """添加报警"""
        self.alarm_log[alarm_type].append({
            'time': get_formatted_datetime()[1:-7],
            'type': options.get('type', 'LeakageLiquid'),
            'severity': options.get('severity', 'Low'),
            'description': options.get('description', ''),
            'value': options.get('value', ''),
            'status': options.get('status', 'Active'),
        })

    def add_real_time_alarm(self, options: OptionsType):
        self.add_alarm('real_time', options)
    
    def add_history_alarm(self, options: OptionsType):
        self.add_alarm('history', options)
    
    def clear_alarm_by_type(self, type: AlarmType):
        """根据类型清除当前报警"""
        self.alarm_log[type] = []
    
    def clear_alarm_history(self):
        self.clear_alarm_by_type('history')
        self.clear_alarm_by_type('real_time')

    def save_log_2_file(self, file_path: Optional[str] = None):
        """将报警日志保存到文件"""
        if file_path is None:
            file_path = datetime.now().strftime("%Y-%m-%d") + "_alarm_log.txt"
        with open(f'logs/{file_path}', 'w') as f:
            for alarm_type, alarms in self.alarm_log.items():
                f.write(f"{alarm_type}:\n")
                for alarm in alarms:
                    f.write(f"{alarm}\n")
                f.write("\n")
