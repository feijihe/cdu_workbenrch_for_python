def evaluate_expression(expression: str) -> float:
    """
    计算四则运算表达式的结果
    支持加减乘除和括号
    
    Args:
        expression (str): 数学表达式字符串，如 '(5 + 7) / 2'
    
    Returns:
        float: 计算结果
    """
    # 移除空格
    expr = expression.replace(' ', '')
    
    def parse_expression(tokens: list[str]):
        """解析表达式"""
        return parse_add_sub(tokens)
    
    def parse_add_sub(tokens: list[str]):
        """解析加减法"""
        left = parse_mul_div(tokens)
        
        while tokens and tokens[0] in ('+', '-'):
            op = tokens.pop(0)
            right = parse_mul_div(tokens)
            if op == '+':
                left += right
            else:
                left -= right
        return left
    
    def parse_power(tokens: list[str]):
        """解析幂运算"""
        left = parse_factor(tokens)
        
        while tokens and tokens[0] == '**':
            tokens.pop(0)  # 移除**运算符
            right = parse_factor(tokens)
            left = left ** right
        return left
    
    def parse_mul_div(tokens: list[str]) -> float:
        """解析乘除法"""
        left = parse_power(tokens)
        
        while tokens and tokens[0] in ('*', '/'):
            op = tokens.pop(0)
            right = parse_power(tokens)
            if op == '*':
                left *= right
            else:
                if right == 0:
                    raise ZeroDivisionError("除数不能为零")
                left /= right
        return left
    
    def parse_factor(tokens: list[str]) -> float:
        """解析因子（数字或括号表达式）"""
        if not tokens:
            raise ValueError("表达式不完整")
        
        token = tokens.pop(0)
        
        if token == '(':
            # 解析括号内的表达式
            result = parse_expression(tokens)
            if not tokens or tokens.pop(0) != ')':
                raise ValueError("缺少右括号")
            return result
        elif token == ')':
            raise ValueError("意外的右括号")
        elif token.replace('.', '').isdigit() or (token[0] == '-' and token[1:].replace('.', '').isdigit()):
            # 数字
            return float(token)
        else:
            raise ValueError(f"无效的token: {token}")
    
    def tokenize(expr: str) -> list[str]:
        """将表达式字符串转换为token列表"""
        tokens: list[str] = []
        i = 0
        while i < len(expr):
            # 检查是否为负数的情况
            if expr[i] == '-' and (i == 0 or expr[i-1] in '()+-*/'):
                # 这可能是一个负数的开始
                j = i + 1
                if j < len(expr) and (expr[j].isdigit() or expr[j] == '.'):
                    # 找到数字部分
                    while j < len(expr) and (expr[j].isdigit() or expr[j] == '.'):
                        j += 1
                    tokens.append(expr[i:j])  # 将'-'和后面的数字作为一个token
                    i = j
                    continue
            
            # 检查是否为**运算符
            if i < len(expr) - 1 and expr[i] == '*' and expr[i+1] == '*':
                tokens.append('**')
                i += 2
            elif expr[i] in '()+-*/':
                tokens.append(expr[i])
                i += 1
            elif expr[i].isdigit() or expr[i] == '.':
                # 解析数字
                j = i
                while j < len(expr) and (expr[j].isdigit() or expr[j] == '.'):
                    j += 1
                tokens.append(expr[i:j])
                i = j
            elif expr[i] == ' ':
                # 跳过空格
                i += 1
            else:
                raise ValueError(f"无效字符: {expr[i]}")
        return tokens
    
    try:
        tokens = tokenize(expr)
        result = parse_expression(tokens)
        
        # 检查是否所有token都被处理
        if tokens:
            raise ValueError("表达式格式错误")
            
        return result
    except Exception as e:
        raise ValueError(f"计算错误: {e}; expression = {expression}")

# 测试函数
def test_evaluate_expression():
    """测试函数"""
    test_cases = [
        ('(5 + 7) / 2', 6.0),
        ('10 - 3 * 2', 4.0),
        ('(2 + 3) * (4 - 1)', 15.0),
        ('8 / 4 + 2 * 3', 8.0),
        ('1 + 2 * 3 - 4 / 2', 5.0),
        ('3.5 * 2', 7.0),
        ('(-3 + 5) / 2', 1.0),
        ('10 ** 2', 100.0),
        ('9 ** 0.5', 3.0),
        ('3 * ((4 ** 0.5) * 2)', 12.0)
    ]
    
    for expr, expected in test_cases:
        try:
            result = evaluate_expression(expr)
            status = "✓" if abs(result - expected) < 1e-10 else "✗"
            print(f"{status} {expr} = {result} (期望: {expected})")
        except Exception as e:
            print(f"✗ {expr} 错误: {e}")

# 使用示例
if __name__ == "__main__":
    test_evaluate_expression()
