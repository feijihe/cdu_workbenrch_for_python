import os
import csv
from datetime import datetime

# 定义日志目录
LOGS_DIR = 'logs/datas'

def convert_to_timestamp(date_str):
    """将yyyy-MM-DD HH:mm:ss格式的字符串转换为13位时间戳"""
    try:
        dt = datetime.strptime(date_str, '%Y-%m-%d %H:%M:%S')
        return int(dt.timestamp() * 1000)
    except Exception as e:
        print(f"转换时间失败: {date_str}, 错误: {e}")
        return None

def process_csv_file(file_path):
    """处理单个CSV文件，添加timestamp列"""
    print(f"处理文件: {file_path}")
    
    # 读取文件内容
    with open(file_path, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        rows = list(reader)
    
    if not rows:
        print(f"文件为空: {file_path}")
        return
    
    # 处理表头
    header = rows[0]
    if 'timestamp' not in header:
        header.insert(0, 'timestamp')
    
    # 处理数据行
    for _, row in enumerate(rows[1:], 1):
        if row:
            # 第一列是日期时间字符串
            date_str = row[0]
            timestamp = convert_to_timestamp(date_str)
            if timestamp is not None:
                row.insert(0, str(timestamp))
    
    # 写回文件
    with open(file_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerows(rows)
    
    print(f"处理完成: {file_path}")

def main():
    """主函数"""
    # 检查目录是否存在
    if not os.path.exists(LOGS_DIR):
        print(f"目录不存在: {LOGS_DIR}")
        return
    
    # 遍历目录下的所有CSV文件
    for filename in os.listdir(LOGS_DIR):
        if filename.endswith('.csv'):
            file_path = os.path.join(LOGS_DIR, filename)
            process_csv_file(file_path)
    
    print("所有文件处理完成！")

if __name__ == "__main__":
    main()