import asyncio
from typing import Optional

def read_handler(client, read_method: str, address: int, count: int, device_id: Optional[int] = None):
    try:
        if not client.connected:
            if client.connected != client.last_connected:
                client.last_connected = client.connected
            return None

        # 检查读取方法是否有效
        valid_methods = [
            "read_holding_registers",
            "read_coils",
            "read_input_registers",
            "read_discrete_inputs",
        ]
        if read_method not in valid_methods:
            print(
                f"无效的读取方法: {read_method}，使用默认方法: read_holding_registers"
            )
            read_method = "read_holding_registers"

        # 获取对应的读取方法
        read_func = getattr(client, read_method, client.read_holding_registers)
        response = read_func(address=address, count=count, device_id=device_id)

        if response.isError():
            print(f"单个地址读取错误: {response}", client.connected, client.last_connected)
            if client.connected != client.last_connected:
                client.last_connected = client.connected
            client.close()
            print(f'address={address}, count={count}, device_id={device_id}, read_method={read_method}, connected={client.connected}')
            # print(f'读取方法: {read_func.__name__}')
            
            return None

        if read_method == "read_coils" or read_method == "read_discrete_inputs":
            if not response.bits:
                return None
            return response.bits[:count]
        else:
            if not response.registers:
                return None
            return response.registers[:count]

    except RuntimeError as e:  # 捕获特定异常类型
        print(f"运行时错误: {e}")
        raise e

    except Exception as e:
        # import traceback
        client.close()
        print(
            f"Modbus 读取错误: {e}, 客户端类型: {type(client)}, 客户端状态: {client.connected if 'client' in locals() else '未定义'}"
        )
        # traceback.print_exc()
        return None

def write_handler(client, write_method: str, address: int, values, device_id: Optional[int] = None, verify_write=False):
    """写入 Modbus 寄存器或线圈，支持单个/多个地址写入和写入验证

    参数:
        address: 地址或地址列表
        values: 值或值列表
        slave: 从机地址 (1-247)
        write_method: 写入方法，可选值: 'write_registers', 'write_coil', 'write_coils'

    返回:
        bool: 写入是否成功
    """
    try:
        # 验证写入参数
        is_valid, error_msg, write_method = validate_write_parameters(address, values, device_id, write_method)
        if not is_valid:
            return False, error_msg

        # 验证客户端
        is_client_valid, client_error = validate_client(client)
        if not is_client_valid:
            is_connected = client._connect()
            if not is_connected:
                return False, client_error

        # 处理不同的写入方法
        response = None
        if write_method == "write_coil":
            response = client.write_coil(address=address, value=values, device_id=device_id)
        elif write_method == "write_coils":
            if not isinstance(values, list):
                values = [values]
            response = client.write_coils(
                address=address, values=values, device_id=device_id
            )
        else:
            # write_registers 方法
            if isinstance(address, list):
                # 多个不连续地址写入
                responses = []
                for addr, val in zip(address, values):
                    resp = client.write_registers(address=addr, values=[val], device_id=device_id)
                    responses.append(resp)
                # 检查所有响应
                for i, resp in enumerate(responses):
                    if isinstance(resp, Exception):
                        print(f"地址 {address[i]} 写入错误: {resp}")
                        return False
                    if resp.isError():
                        print(f"地址 {address[i]} 写入失败: {resp}")
                        return False
                response = responses[0]  # 随便返回一个用于后续验证
            else:
                # 单个地址写入
                if isinstance(values, list):
                    processed_values = values
                else:
                    processed_values = [values]
                response = client.write_registers(
                    address=address, values=processed_values, device_id=device_id
                )

        # 检查响应
        if response is None:
            print("Modbus写入无响应")
            return False
        if response.isError():
            print(f"Modbus写入错误: {response}")
            return False
        # 验证写入结果
        if verify_write:
            if write_method in ["write_coil", "write_coils"]:
                read_method = "read_coils"
            else:  # write_registers
                read_method = "read_holding_registers"

            if isinstance(address, list):
                # 验证多个地址
                for addr, val in zip(address, values):
                    # 根据写入方法选择对应的读取方法
                    read_val = read_handler(client, read_method, addr, 1, device_id)
                    if read_val is None or read_val != val:
                        print(
                            f"地址 {addr} 写入验证失败，期望值: {val}，实际值: {read_val}"
                        )
                        return False
            else:
                # 验证单个地址
                read_count = len(values) if isinstance(values, list) else 1

                read_val = read_handler(client, read_method, address, read_count, device_id)
                if read_val is None:
                    print(f"地址 {address} 读取验证失败")
                    return False
                # 根据写入方法调整验证逻辑
                if write_method == "write_coil":
                    if read_val != [values]:
                        print(
                            f"地址 {address} 写入验证失败，期望值: {values}，实际值: {read_val}"
                        )
                        return False
                elif write_method == "write_coils":
                    if read_val != values:
                        print(
                            f"地址 {address} 写入验证失败，期望值: {values}，实际值: {read_val}"
                        )
                        return False
                else:
                    if read_val != values:
                        print(
                            f"地址 {address} 写入验证失败，期望值: {values}，实际值: {read_val}"
                        )
                        return False

        # print(f"Modbus写入成功: 地址={address}, 值={values}, 从机={device_id}")
        return True

    except RuntimeError as e:
        print(f"Modbus写入运行时错误: {str(e)}")
        raise e
    except asyncio.TimeoutError:
        print(f"Modbus写入超时: 地址={address}, 从机={device_id}")
        return False
    except Exception as e:
        print(f"Modbus写入错误: {str(e)}")
        import traceback

        traceback.print_exc()
        return False

def validate_write_parameters(address, values, device_id: Optional[int] = 1, write_method="write_registers"):
    """验证Modbus写入操作的参数

    参数:
        address: 地址或地址列表
        values: 值或值列表
        slave: 从机地址 (1-247)
        write_method: 写入方法

    返回:
        tuple: (是否有效, 错误信息或None, 规范化的写入方法)
    """
    if device_id is None:
        device_id = 1
    # 验证地址
    if isinstance(address, list):
        if not address or not all(
            isinstance(addr, int) and addr >= 0 for addr in address
        ):
            return False, f"无效的Modbus地址列表: {address}", write_method
        # if len(address) != len(values):
        #     return False, f"地址数量与值数量不匹配: {len(address)} != {len(values)}", write_method
    else:
        if not isinstance(address, int) or address < 0:
            return False, f"无效的Modbus地址: {address}", write_method

    # 验证从机地址
    if not isinstance(device_id, int) or not (1 <= device_id <= 247):
        return False, f"无效的从机地址: {device_id}", write_method

    # 验证写入方法
    valid_methods = ["write_registers", "write_coil", "write_coils"]
    if write_method not in valid_methods:
        print(f"无效的写入方法: {write_method}，使用默认方法: write_registers")
        write_method = "write_registers"

    # 针对不同写入方法的特定参数验证
    if write_method == "write_coil":
        # 写入单个线圈只支持单个地址和布尔值
        if isinstance(address, list) or not isinstance(values, bool):
            return False, "write_coil 方法只支持单个地址和布尔值", write_method
    elif write_method == "write_coils":
        # 写入多个线圈
        if isinstance(address, list):
            return False, "write_coils 方法不支持多个地址，使用单个起始地址和值列表", write_method
        # if not isinstance(values, list) or not all(
        #     isinstance(v, bool) for v in values
        # ):
        #     return False, "write_coils 方法的值必须是布尔值列表", write_method
    else:
        # write_registers 方法
        if isinstance(address, list):
            # 多个不连续地址写入的值验证
            for addr, val in zip(address, values):
                if not isinstance(val, int) or val < 0 or val > 65535:
                    return False, f"无效的寄存器值: {val}，地址: {addr}", write_method
        else:
            # 单个地址写入的值验证
            if isinstance(values, list):
                if not all(
                    isinstance(v, int) and 0 <= v <= 65535 for v in values
                ):
                    return False, f"无效的寄存器值列表: {values}", write_method
            else:
                if not isinstance(values, int) or values < 0 or values > 65535:
                    return False, f"无效的寄存器值: {values}", write_method

    return True, None, write_method

def validate_client(client):
    """验证Modbus客户端状态

    返回:
        tuple: (是否有效, 错误信息或None, 客户端实例)
    """
    # 检查客户端状态
    if not client.connected:
        return False, "Modbus 客户端未连接"
    
    return True, None