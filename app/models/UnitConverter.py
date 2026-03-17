

class UnitConverter:
    ratios: list[float]
    units: list[str]
    def __init__(self, ratios: list[float], units: list[str]):
        self.ratios = ratios
        self.units = units
    
    def convert(self, target_unit: str, current_value: float, current_unit: str) -> float:
        current_index = self.units.index(current_unit)
        target_index = self.units.index(target_unit)
        
        # 计算从当前单位到基准单位的转换
        base_value = current_value
        for i in range(1, current_index + 1):
            base_value *= self.ratios[i]
        
        # 计算从基准单位到目标单位的转换
        target_value = base_value
        for i in range(1, target_index + 1):
            target_value /= self.ratios[i]
        
        return target_value
    
    def to_largest_unit(self, current_value: float, current_unit: str) -> tuple[float, str]:
        # 计算从当前单位到基准单位的转换
        current_index = self.units.index(current_unit)
        base_value = current_value
        # 先将当前值转换为基准单位
        for i in range(1, current_index + 1):
            base_value *= self.ratios[i]
        
        # 计算累积进制
        cumulative_ratios: list[float] = [1]
        for i in range(1, len(self.ratios)):
            cumulative_ratios.append(cumulative_ratios[i-1] * self.ratios[i])
        
        # 从最大的单位开始检查，找到第一个使得转换后的值大于等于1的单位
        best_value = base_value
        best_unit = self.units[0]
        
        for i in range(len(cumulative_ratios) - 1, 0, -1):
            converted_value = base_value / cumulative_ratios[i]
            if converted_value >= 1:
                best_value = converted_value
                best_unit = self.units[i]
                break
        
        return best_value, best_unit
    

if __name__ == '__main__':
    # 测试用例
    unit_converter = UnitConverter([1, 1000, 1000, 1000], [' ', 'K', 'M', 'B'])
    result = unit_converter.convert('K', 2034, ' ')
    print(f'Result: {result}')
    print(f'Expected: 2.034')
    print(f'Test passed: {abs(result - 2.034) < 0.0001}')

    result = unit_converter.convert(' ', 203489, 'K')
    print(f'Result: {result}')
    print(f'Expected: 203489000')
    print(f'Test passed: {abs(result - 203489000) < 0.0001}')
    
    # # 测试 to_largest_unit 方法
    # value, unit = unit_converter.to_largest_unit(384000000, ' ')
    # print(f'\nTest to_largest_unit:')
    # print(f'Result: {value} {unit}')
    # print(f'Expected: 384 M')
    # print(f'Test passed: {abs(value - 384) < 0.0001 and unit == "M"}')
    
    # # 测试其他情况
    # value, unit = unit_converter.to_largest_unit(2034, ' ')
    # print(f'\nTest to_largest_unit (2034):')
    # print(f'Result: {value} {unit}')
    # print(f'Expected: 2.034 K')
    # print(f'Test passed: {abs(value - 2.034) < 0.0001 and unit == "K"}')
    
    # value, unit = unit_converter.to_largest_unit(0.5, ' ')
    # print(f'\nTest to_largest_unit (0.5):')
    # print(f'Result: {value} {unit}')
    # print(f'Expected: 0.5  ')
    # print(f'Test passed: {abs(value - 0.5) < 0.0001 and unit == " "}\n')
    
    # unit_converter = UnitConverter([1, 6.895], ['kPa', 'PSI'])
    # result = unit_converter.convert('kPa', 2, 'PSI')
    # print(f'Result: {result}')
    # print(f'Expected: 13.79')
    # print(f'Test passed: {abs(result - 13.79) < 0.0001}')
