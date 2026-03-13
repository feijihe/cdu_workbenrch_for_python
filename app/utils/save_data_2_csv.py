import os
from datetime import datetime

def save_data_2_csv(data: dict[str, float], path: str, file_path: str | None=None):
    from app.models.TimeZoneClock import clock
    if file_path is None:
        file_path = datetime.now().strftime("%Y-%m-%d") + "_data_log.csv"
    # 确保logs/datas目录存在
    # logs_dir = 'logs/datas'
    logs_dir = path
    os.makedirs(logs_dir, exist_ok=True)
    
    # 构建完整的文件路径
    full_file_path = os.path.join(logs_dir, file_path)
    
    # 获取当前时间
    # current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    current_time = clock.get_formatted_time()
    
    if os.path.exists(full_file_path):
        # 文件存在，追加数据行
        data_values = [str(value) for value in data.values()]
        data_line = f"{current_time},{','.join(data_values)}\n"
        with open(full_file_path, 'a') as f:
            f.write(data_line)
    else:
        # 文件不存在，创建文件并写入标题和第一行数据
        # 构建标题行
        header = "time," + ",".join(data.keys())
        # 构建数据行
        data_values = [str(value) for value in data.values()]
        data_line = f"{current_time},{','.join(data_values)}"
        # 写入文件
        with open(full_file_path, 'w') as f:
            f.write(header + "\n")
            f.write(data_line + "\n")
    