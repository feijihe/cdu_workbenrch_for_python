from pymodbus.datastore.store import BaseModbusDataBlock
from datetime import datetime
from typing import List, Union
# from .OperationLogger import OperationLogger
from pymodbus.constants import ExcCodes

from app.models.Emiter import emiter

class AdvancedMonitoredDataBlock(BaseModbusDataBlock):
    """高级监听数据块"""
    def __init__(self, values: List[int], name: str = "Unknown", app =None):
        super().__init__()
        self.values = values
        self.name = name
        self.app = app
        self.alerts = []
        
        self.rules = {
            'range_check': (0, 65535),
            'protected_addresses': [],  # 保护这些地址不被写入
            'value_ranges': {'holding_registers': (0, 1000)},  # 保持寄存器的值范围限制
            'special_rules': { }  # {5: [0, 1, 100]} 地址 5 只允许写入0, 1, 100
        }
    
    def getValues(self, address: int, count: int = 1) -> List[int]:
        """读取值时触发监听"""
        # 确保地址在有效范围内
        if address < 0 or address >= len(self.values):
            return []
        
        result = self.values[address:address + count]
        # 监听处理 - 传递原始地址
        self._on_read_operation(address, count, result)

        # 触发读取事件
        if self.app != None and hasattr(self.app, 'trigger_event'):
            self.app.trigger_event('read', self.name, address, result)
            self.app.trigger_event('read_specific', self.name, address, result)

        return result
    
    def setValues(self, address: int, values: List[int], is_listen: bool = True) -> Union[None, ExcCodes]:
        """写入值时触发监听"""
        if is_listen:
            for interceptor in self.app._interceptors['write']:
                is_allowed = interceptor(self.name, address, values)

            if not is_allowed:
                return ExcCodes.ILLEGAL_VALUE

        # 检查是否有规则应用
        for rule, rule_values in self.rules.items():
            if rule == 'protected_addresses' and address in rule_values:
                return ExcCodes.ILLEGAL_ADDRESS
            
            if rule == 'special_rules' and address in rule_values:
                print('special_rules', rule_values[address], values)
                if values[0] not in rule_values[address]:
                    return ExcCodes.ILLEGAL_VALUE
            
            if rule == 'value_ranges' and self.name == 'holding_registers':
                min_value, max_value = rule_values['holding_registers']
                if any(v < min_value or v > max_value for v in values):
                    return ExcCodes.ILLEGAL_VALUE
            
            if rule == 'range_check':
                min_value, max_value = rule_values
                if any(v < min_value or v > max_value for v in values):
                    return ExcCodes.ILLEGAL_VALUE

        # 监听处理
        if is_listen:
            if self.app != None and hasattr(self.app, 'trigger_event'):
                self.app.trigger_event('write', self.name, address, values)
                self.app.trigger_event('write_specific', self.name, address, values)
            self._on_write_operation(address, values)
        
        # 更新数据
        for i, value in enumerate(values):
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
    
    def _on_write_operation(self, address: int, values: List[int]):
        pass
        # timestamp = datetime.now().strftime('%H:%M:%S')
        # print(f"[{timestamp}] ✏️ 写入 {self.name} - 地址: {address}, 值: {values}")

    def update_intercept_rules(self, rules: dict):
        """更新拦截规则"""
        self.rules.update(rules)
