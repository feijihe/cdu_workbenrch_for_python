from typing import List, Union, Dict, Any, Callable
import threading
from collections import deque

class OperationLogger:
    """操作日志记录器"""
    
    def __init__(self, max_size: int = 1000):
        self.operations = deque(maxlen=max_size)
        self.lock = threading.Lock()
    
    def log_operation(self, operation: Dict[str, Any]):
        """记录操作"""
        with self.lock:
            operation['id'] = len(self.operations) + 1
            self.operations.append(operation)
    
    def get_recent_operations(self, count: int = 50) -> List[Dict[str, Any]]:
        """获取最近的操作"""
        with self.lock:
            return list(self.operations)[-count:]
    
    def get_operations_by_type(self, operation_type: str) -> List[Dict[str, Any]]:
        """按类型获取操作"""
        with self.lock:
            return [op for op in self.operations if op.get('operation') == operation_type]
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        with self.lock:
            if not self.operations:
                return {}
            
            total_ops = len(self.operations)
            read_ops = sum(1 for op in self.operations if op.get('operation') == 'READ')
            write_ops = sum(1 for op in self.operations if op.get('operation') == 'WRITE')
            
            return {
                'total_operations': total_ops,
                'read_operations': read_ops,
                'write_operations': write_ops,
                'read_percentage': (read_ops / total_ops * 100) if total_ops > 0 else 0,
                'write_percentage': (write_ops / total_ops * 100) if total_ops > 0 else 0
            }
