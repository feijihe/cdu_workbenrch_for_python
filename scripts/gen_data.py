import csv
import random
from datetime import datetime, timedelta

def generate_smooth_value(current_val, min_val, max_val, step=0.1):
    """生成连续平滑的数值"""
    new_val = current_val + random.uniform(-step, step)
    return max(min_val, min(new_val, max_val))

def generate_day_data(target_date):
    """
    生成一整天的数据（86400条，每秒1条，整数秒）
    :param target_date: 日期字符串，如 2025-12-20
    """
    # 表头
    headers = [
        "时间戳", "时间",
        "T1", "T2", "T3", "T4",
        "F1", "F2",
        "P1", "P2", "P3", "P4"
    ]

    # 初始化当天起始数据（保证每天数据连续平滑）
    t_values = [random.uniform(40, 50) for _ in range(4)]
    f_values = [random.uniform(120, 130) for _ in range(2)]
    p_values = [random.uniform(80, 100) for _ in range(4)]

    # 当天起始时间 00:00:00
    start_dt = datetime.strptime(f"{target_date} 00:00:00", "%Y-%m-%d %H:%M:%S")
    filename = f"{target_date}.csv"

    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)

        # 生成 86400 条数据（一整天每秒一条）
        for sec in range(86400):
            current_dt = start_dt + timedelta(seconds=sec)
            current_dt = current_dt.replace(microsecond=0)
            current_timestamp = int(current_dt.timestamp()) * 1000
            current_time_str = current_dt.strftime("%Y-%m-%d %H:%M:%S")

            # 平滑生成数据
            t_values = [generate_smooth_value(v, 40, 50, 0.1) for v in t_values]
            f_values = [generate_smooth_value(v, 120, 130, 0.1) for v in f_values]
            p_values = [generate_smooth_value(v, 80, 100, 0.3) for v in p_values]

            # 组装一行
            row = [
                current_timestamp, current_time_str,
                round(t_values[0], 2), round(t_values[1], 2),
                round(t_values[2], 2), round(t_values[3], 2),
                round(f_values[0], 2), round(f_values[1], 2),
                round(p_values[0], 2), round(p_values[1], 2),
                round(p_values[2], 2), round(p_values[3], 2)
            ]

            writer.writerow(row)

    print(f"✅ 生成完成：{filename} (86400条数据)")

def generate_last_10_days():
    """生成最近10天的数据"""
    today = datetime.now()
    print("开始生成最近10天数据...\n")

    # 倒推 10 天
    for i in range(9, -1, -1):
        day = today - timedelta(days=i)
        day_str = day.strftime("%Y-%m-%d")
        generate_day_data(day_str)

    print("\n🎉 最近10天数据全部生成完成！")

if __name__ == "__main__":
    generate_last_10_days()