import os
from datetime import datetime

def save_data_2_csv(data, file_path):
    if file_path is None:
        file_path = datetime.now().strftime("%Y-%m-%d") + "_alarm_log.txt"
    
    # with open(f'logs/{file_path}', 'w') as f: