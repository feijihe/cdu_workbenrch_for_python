from typing import Literal, Any

# 时区常量类型
TimeZoneConstant = Literal[-12, -11, -10, -9, -8, -7, -6, -5, -4, -3, -2, -1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]

# 定义配置类型，可以是列表或字典
ConfigType = list[Any] | dict[str | int, Any]