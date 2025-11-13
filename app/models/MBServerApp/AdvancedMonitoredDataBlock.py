from pymodbus.datastore.store import BaseModbusDataBlock
from datetime import datetime
from typing import List, Union
# from .OperationLogger import OperationLogger
from pymodbus.constants import ExcCodes

from app.models.Emiter import emiter

class AdvancedMonitoredDataBlock(BaseModbusDataBlock):
    """高级监听数据块"""
    
    def __init__(self, values: List[int], name: str = "Unknown", app=None):
        super().__init__()
        self.values = values
        self.name = name
        self.app = app
        self.operation_count = 0
        self.alerts = []
        
        # 配置警报规则
        self.alert_rules = {
            'high_value_threshold': 5000,
            'negative_value_alert': True,
            'range_check': (0, 65535),
            'monitor_addresses': [0, 1, 2]  # 监控特定地址
        }
    
    def getValues(self, address: int, count: int = 1) -> List[int]:
        """读取值时触发监听"""
        self.operation_count += 1
        # 确保地址在有效范围内
        if address < 0 or address >= len(self.values):
            return []
        
        result = self.values[address:address + count]
        
        # 记录操作 - 使用原始地址
        operation = {
            'timestamp': datetime.now().isoformat(),
            'operation': 'READ',
            'data_type': self.name,
            'address': address,
            'count': count,
            'values': result,
            'success': True
        }
        # self.logger.log_operation(operation)
        
        # 监听处理 - 传递原始地址
        self._on_read_operation(address, count, result)

        # 触发读取事件
        if self.app != None and hasattr(self.app, 'trigger_event'):
            self.app.trigger_event('read', self.name, address, result)
            self.app.trigger_event('read_specific', self.name, address, result)
                
        # 转换数据为整数列表，以符合Modbus ushot（无符号短整型）数据类型要求
        # 对于浮点数，我们将其乘以适当的倍数以保留精度
        int_result = []
        for value in result:
            # 检查是否为浮点数
            if isinstance(value, float):
                # 将浮点数转换为整数，乘以100以保留两位小数
                int_result.append(int(value * 100))
            else:
                # 确保非浮点数也转换为整数
                int_result.append(int(value))
                
        return int_result
    
    def setValues(self, address: int, values: List[int], is_listen: bool = True) -> Union[None, ExcCodes]:
        """写入值时触发监听"""
        self.operation_count += 1
        
        # 确保地址在有效范围内
        if address < 0 or address >= len(self.values):
            return ExcCodes.ILLEGAL_ADDRESS
        
        # 检查目标地址是否存储的是浮点数
        # 如果是浮点数，需要将写入的整数值转换回浮点数
        processed_values = []
        for i, value in enumerate(values):
            target_address = address + i
            if target_address < len(self.values) and isinstance(self.values[target_address], float):
                # 如果目标地址存储的是浮点数，将整数值除以100转换回浮点数
                processed_values.append(float(value) / 100)
            else:
                # 否则保持原样
                processed_values.append(value)
        
        # 记录操作
        # operation = {
        #     'timestamp': datetime.now().isoformat(),
        #     'operation': 'WRITE',
        #     'data_type': self.name,
        #     'address': address,
        #     'values': values,
        #     'success': True
        # }
        # self.logger.log_operation(operation)
        # 触发写入事件
        if self.app != None and hasattr(self.app, 'trigger_event'):
            self.app.trigger_event('write', self.name, address, values)
            self.app.trigger_event('write_specific', self.name, address, values)
        # 监听处理
        if is_listen:
            self._on_write_operation(address, processed_values)
        
        # 更新数据
        for i, value in enumerate(processed_values):
            if address + i < len(self.values):
                self.values[address + i] = value
        
        return None
    
    def validate(self, address: int, count: int = 1) -> bool:
        """验证地址范围"""
        return 0 <= address < len(self.values) and address + count <= len(self.values)
    
    def _on_read_operation(self, address: int, count: int, values: List[int]):
        """读取操作监听处理"""
        pass
        # timestamp = datetime.now().strftime('%H:%M:%S')
        # print(f"[{timestamp}] 📖 读取 {self.name} - 地址: {address}, 数量: {count}, 值: {values}")
        
        # 自定义处理
        # self._custom_read_handler(address, count, values)
        
        # 检查警报条件
        # self._check_read_alerts(address, values)
    
    def _on_write_operation(self, address: int, values: List[int]):
        """写入操作监听处理"""
        index = address // 100 * 100
        emiter.emit('plugin_control_by_index', index, address, values)
        pass
        # timestamp = datetime.now().strftime('%H:%M:%S')
        # print(f"[{timestamp}] ✏️ 写入 {self.name} - 地址: {address}, 值: {values}")
        
        # 自定义处理
        # self._custom_write_handler(address, values)
        
        # 检查警报条件
        # self._check_write_alerts(address, values)
    
    # def _custom_read_handler(self, address: int, count: int, values: List[int]):
    #     """自定义读取处理逻辑"""
    #     # 特殊地址处理
    #     if address in self.alert_rules['monitor_addresses']:
    #         print(f"    🔍 监控地址 {address} 被读取")
        
    #     # 数据模式分析
    #     if len(values) > 1:
    #         if all(v == values[0] for v in values):
    #             print(f"    📊 数据模式：所有值相同 ({values[0]})")
    #         elif values == sorted(values):
    #             print(f"    📈 数据模式：递增序列")
    #         elif values == sorted(values, reverse=True):
    #             print(f"    📉 数据模式：递减序列")
    
    # def _custom_write_handler(self, address: int, values: List[int]):
    #     """自定义写入处理逻辑"""
    #     # 特殊地址处理
    #     if address in self.alert_rules['monitor_addresses']:
    #         print(f"    🔍 监控地址 {address} 被写入")
        
    #     # 数据变化分析
    #     if address < len(self.values):
    #         old_value = self.values[address]
    #         new_value = values[0] if values else 0
    #         change = new_value - old_value
    #         if abs(change) > 1000:
    #             print(f"    📊 数据变化：{old_value} → {new_value} (变化: {change:+d})")
    
    # def _check_read_alerts(self, address: int, values: List[int]):
    #     """检查读取警报"""
    #     for i, value in enumerate(values):
    #         if value > self.alert_rules['high_value_threshold']:
    #             alert = f"高值读取警报：地址 {address + i} 值 {value} 超过阈值"
    #             self._trigger_alert(alert)
    
    # def _check_write_alerts(self, address: int, values: List[int]):
    #     """检查写入警报"""
    #     for i, value in enumerate(values):
    #         # 负值警报
    #         if self.alert_rules['negative_value_alert'] and value < 0:
    #             alert = f"负值写入警报：地址 {address + i} 值 {value}"
    #             self._trigger_alert(alert)
            
    #         # 范围检查
    #         min_val, max_val = self.alert_rules['range_check']
    #         if not (min_val <= value <= max_val):
    #             alert = f"范围越界警报：地址 {address + i} 值 {value} 超出范围 [{min_val}, {max_val}]"
    #             self._trigger_alert(alert)
            
    #         # 高值警报
    #         if value > self.alert_rules['high_value_threshold']:
    #             alert = f"高值写入警报：地址 {address + i} 值 {value} 超过阈值"
    #             self._trigger_alert(alert)
    
    # def _trigger_alert(self, message: str):
    #     """触发警报"""
    #     timestamp = datetime.now().strftime('%H:%M:%S')
    #     print(f"    🚨 [{timestamp}] {message}")
    #     self.alerts.append({
    #         'timestamp': datetime.now().isoformat(),
    #         'message': message,
    #         'data_type': self.name
    #     })
    
    # def get_alerts(self) -> List[Dict[str, Any]]:
    #     """获取警报列表"""
    #     return self.alerts
    
    # def clear_alerts(self):
    #     """清空警报"""
    #     self.alerts.clear()

