import datetime
import csv
import os

def query_data(start: int, end: int, step: str, keys: list[str]):
    """
    查询指定时间范围内的数据
    """
    logs_dir = 'logs/datas'
    result = []
    step_s = int(parse_step(step) / 1000)
    key_index = {}
    if 'timestamp' not in keys:
        keys.insert(0, 'timestamp')
    # 计算日期范围
    date_range = calculate_date_range(start, end)
    for index, date in enumerate(date_range):
        filpath = f'{logs_dir}/{date}.csv'
        try:
            if os.path.exists(filpath):
                with open(filpath, 'r', encoding='utf-8') as f:
                    reader = csv.reader(f)
                    header = next(reader)
                    if not key_index:
                        for i, key in enumerate(header):
                            print('key', key)
                            key_index[key] = i
                    data_list = list(reader)
                    if not data_list:
                        continue
                    if len(date_range) == 1: # 只有一天
                        _, start_index = binary_search(data_list, start, lambda x: int(x[0]))
                        end_index, _ = binary_search(data_list, end, lambda x: int(x[0]))
                        data = data_list[start_index:end_index+1:step_s]
                        result.extend([{key: row[key_index[key]] for key in keys} for row in data])
                    else:
                        if index == 0:
                            _, start_index = binary_search(data_list, start, lambda x: int(x[0]))
                            data = data_list[start_index::step_s]
                            result.extend([{key: row[key_index[key]] for key in keys} for row in data])
                        elif index == len(date_range) - 1:
                            end_index, _ = binary_search(data_list, end, lambda x: int(x[0]))
                            data = data_list[:end_index+1:step_s]
                            result.extend([{key: row[key_index[key]] for key in keys} for row in data])
                        else:
                            result.extend(data_list)
        except Exception as e:
            print(f'读取文件 {filpath} 错误: {str(e)}')
    return result

def parse_step(step: str):
    """
    解析步长字符串
    :param step: 步长字符串，如 "1s"、"1m"、"1h"
    :return: 步长时间戳，如 1000、60000、3600000
    """
    if step.endswith("s"):
        return int(step[:-1]) * 1000
    elif step.endswith("m"):
        return int(step[:-1]) * 60000
    elif step.endswith("h"):
        return int(step[:-1]) * 3600000
    else:
        raise ValueError("Invalid step format")




def timestamp_to_date(timestamp):
    """
    将 13 位时间戳转换为年月日格式
    :param timestamp: 13 位时间戳
    :return: 年月日格式的日期字符串，如 "2024-01-01"
    """
    # 将 13 位时间戳转换为秒级时间戳
    timestamp_seconds = int(timestamp) / 1000
    dt = datetime.datetime.fromtimestamp(timestamp_seconds)
    return dt.strftime("%Y-%m-%d")

def calculate_date_range(start: int, end: int):
    """
    计算日期范围
    :param start: 开始时间戳，13 位时间戳
    :param end: 结束时间戳，13 位时间戳
    :return: 日期范围列表，每个元素为年月日格式的日期字符串
    """
    
    start_time = timestamp_to_date(start)
    one_day_milliseconds = 24 * 60 * 60 * 1000 # 一天的毫秒数
    date_count = (end - start) // one_day_milliseconds # 计算天数

    result = [start_time]

    i = 1
    while(i <= date_count):
        date = timestamp_to_date(start + one_day_milliseconds * i)
        result.append(date)
        i += 1

    return result

def binary_search(arr, target, get_item):
    left, right = 0, len(arr) - 1
    while left <= right:
        mid = (left + right) // 2
        item = get_item(arr[mid])
        if item == target:
            return mid, mid
        elif item > target:
            right = mid - 1
        else:
            left = mid + 1
    return right, left