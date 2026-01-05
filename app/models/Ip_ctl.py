import socket
import subprocess
import platform
import re
from typing import Optional


class IpControl:
    def __init__(self) -> None:
        pass

    def get_local_ip(self) -> str:
        """
        获取本机的主要IP地址（不依赖外网连接）

        Returns:
            str: IP地址，如果无法获取则返回 '127.0.0.1'
        """
        try:
            # 方法1：尝试获取非回环地址的网络接口IP
            hostname = socket.gethostname()
            addresses = socket.getaddrinfo(hostname, None, socket.AF_INET)
            for addrinfo in addresses:
                ip = addrinfo[4][0]
                # 排除回环地址
                if ip != "127.0.0.1":
                    return f"{ip}"

            # 方法2：如果方法1失败，使用系统命令获取
            if platform.system() == "Windows":
                result = subprocess.run(["ipconfig"], capture_output=True, text=True)
                output = result.stdout

                # 查找IPv4地址（排除127.0.0.1）
                for match in re.finditer(r"IPv4 Address.*?: ([0-9.]+)", output):
                    ip = match.group(1)
                    if ip != "127.0.0.1":
                        return ip
            else:
                # Linux/Unix系统
                result = subprocess.run(["ip", "addr"], capture_output=True, text=True)
                output = result.stdout

                # 查找IPv4地址（排除127.0.0.1）
                for match in re.finditer(r"inet ([0-9.]+)", output):
                    ip = match.group(1)
                    if ip != "127.0.0.1":
                        return ip

            # 如果都失败，返回回环地址
            return "127.0.0.1"
        except Exception as e:
            print(f"获取本地IP时出错: {e}")
            return "127.0.0.1"

    def get_all_interfaces(self) -> dict[str, str | None]:
        """
        获取系统中所有网络接口的名称和状态

        Returns:
            dict: {接口名称: IP地址}，如果接口未激活则IP为None
        """
        interfaces: dict[str, str | None] = {}
        try:
            if platform.system() == "Windows":
                # Windows系统处理
                result = subprocess.run(
                    ["ipconfig"], capture_output=True, text=True, check=True
                )
                output = result.stdout

                current_interface = None
                adapter_types = [
                    "Ethernet adapter",
                    "无线局域网适配器",
                    "Wireless LAN adapter",
                ]

                for line in output.split("\n"):
                    line = line.strip()
                    # 检查是否是新的适配器部分
                    for adapter_type in adapter_types:
                        if line.startswith(adapter_type):
                            # 提取完整的接口名称（包括类型和名称）
                            name_match = re.search(r"^(.+?) adapter (.+?):", line)
                            if name_match:
                                # adapter_full_type = name_match.group(1)
                                adapter_name: str = name_match.group(2).strip()
                                # 使用完整的适配器名称，如"以太网 2"、"WLAN"等
                                current_interface = adapter_name
                                interfaces[current_interface] = None
                            break

                    # 查找IPv4地址
                    if current_interface and "IPv4 Address" in line:
                        ip_match = re.search(r"IPv4 Address.*?: ([0-9.]+)", line)
                        if ip_match:
                            interfaces[current_interface] = ip_match.group(1)
            else:
                # Linux/Unix系统处理
                result = subprocess.run(["ip", "link"], capture_output=True, text=True)
                output = result.stdout

                # 获取所有接口名称
                for match in re.finditer(r"[0-9]+: ([^:]+):", output):
                    interface_name = match.group(1)
                    interfaces[interface_name] = None

                # 获取激活接口的IP地址
                result = subprocess.run(["ip", "addr"], capture_output=True, text=True)
                output = result.stdout

                current_interface = None
                for line in output.split("\n"):
                    if line.startswith(" "):
                        if current_interface and "inet " in line:
                            ip_match = re.search(r"inet ([0-9.]+)", line)
                            if ip_match:
                                interfaces[current_interface] = ip_match.group(1)
                    else:
                        name_match = re.search(r"[0-9]+: ([^:]+):", line)
                        if name_match:
                            current_interface = name_match.group(1)
        except Exception as e:
            print(f"获取网络接口信息时出错: {e}")

        return interfaces

    def get_interface_ip(self, interface_name: str):
        """
        获取指定网络接口的IP地址（使用纯Python实现，不依赖netifaces）

        Args:
            interface_name (str): 网络接口名称，如'eth0'、'以太网 2'、'WLAN'

        Returns:
            str: IP地址，如果接口未激活返回None

        Raises:
            ValueError: 如果接口不存在
        """
        try:
            # 先获取所有接口信息
            interfaces = self.get_all_interfaces()

            # 检查接口是否存在
            if interface_name not in interfaces:
                # 尝试模糊匹配，处理可能的空格和大小写问题
                found = False
                for name in interfaces:
                    # 更精确的模糊匹配，优先匹配完全相等的名称
                    if (
                        interface_name.lower() == name.lower()
                        or interface_name.lower() in name.lower()
                    ):
                        interface_name = name
                        found = True
                        break
                if not found:
                    # 显示可用的接口列表以帮助用户选择
                    available_interfaces = ", ".join(interfaces.keys())
                    raise ValueError(
                        f"设备上不存在名为 '{interface_name}' 的网络接口。可用的网络接口有: {available_interfaces}"
                    )

            # 返回接口的IP地址（None表示未激活）
            return interfaces[interface_name]
        except ValueError:
            raise
        except Exception as e:
            print(f"获取接口IP时出错: {e}")
            return None
        except ValueError:  # pyright: ignore[reportUnusedExcept]
            # 重新抛出ValueError以便调用者能够识别接口不存在的情况
            raise
        except Exception as e:  # pyright: ignore[reportUnusedExcept]
            # 处理其他可能的异常
            print(f"获取网络接口 '{interface_name}' 的IP地址时出错: {e}")
            return None

    def set_interface_ip(
        self,
        interface_name: str,
        ip_address: str,
        netmask: Optional[str] = "24",
        gateway: Optional[str] = None,
    ) -> bool:
        """
        设置指定网络接口的IP地址（使用纯Python实现，不依赖netifaces）

        Args:
            interface_name (str): 网络接口名称，如'eth0'、'以太网 2'、'WLAN'
            ip_address (str): 要设置的IP地址，如'192.168.1.100'
            netmask (str): 子网掩码前缀，默认'24'（对应255.255.255.0）
            gateway (str): 网关地址，默认None（如果提供则设置网关，否则使用nogateway）

        Raises:
            ValueError: 如果接口不存在或IP地址格式无效
            Exception: 如果设置IP地址失败

        Returns:
            bool: 如果IP地址设置成功返回True，否则抛出异常
        """
        try:
            # 先获取所有接口信息
            interfaces = self.get_all_interfaces()

            # 检查接口是否存在
            if interface_name not in interfaces:
                # 尝试模糊匹配，处理可能的空格和大小写问题
                found = False
                for name in interfaces:
                    # 更精确的模糊匹配，优先匹配完全相等的名称
                    if (
                        interface_name.lower() == name.lower()
                        or interface_name.lower() in name.lower()
                    ):
                        interface_name = name
                        found = True
                        break
                if not found:
                    # 显示可用的接口列表以帮助用户选择
                    available_interfaces = ", ".join(interfaces.keys())
                    raise ValueError(
                        f"设备上不存在名为 '{interface_name}' 的网络接口。可用的网络接口有: {available_interfaces}"
                    )

            # 检查IP地址格式是否有效
            if not self.is_valid_ip(ip_address):
                raise ValueError(f"IP地址 '{ip_address}' 格式无效")

            if platform.system() == "Windows":
                # Windows系统处理
                # 构建并执行设置IP地址的命令
                command = f'netsh interface ip set address name="{interface_name}" static {ip_address} 255.255.255.0'
                result = subprocess.run(
                    command, shell=True, capture_output=True, text=True
                )

                # 验证命令执行是否成功（检查返回码）
                if result.returncode != 0:
                    error_message = result.stderr.strip() or "未知错误"
                    raise Exception(f"设置IP地址失败: {error_message}")
            else:
                # Linux/Unix系统处理 - 修改/etc/dhcpcd.conf文件
                dhcpcd_conf_path = "/etc/dhcpcd.conf"

                # 读取当前配置文件
                with open(dhcpcd_conf_path, "r") as f:
                    content = f.read()

                # 构建新的接口配置
                new_config = f"interface {interface_name}\n"
                new_config += f"static ip_address={ip_address}/{netmask}\n"
                if gateway:
                    new_config += f"static routers={gateway}\n"
                    if not self.is_valid_ip(gateway):
                        raise ValueError(f"网关地址 '{gateway}' 格式无效")
                # 添加nogateway配置
                new_config += f"nogateway  # 关键！禁止为此接口添加默认路由\n\n"

                # 检查是否已有该接口的配置
                interface_exists = f"interface {interface_name}" in content

                if interface_exists:
                    # 已有配置，只替换ip_address部分
                    new_ip_line = f"static ip_address={ip_address}/{netmask}"

                    # 找到接口配置块的起始位置
                    interface_pos = content.find(f"interface {interface_name}")

                    # 查找配置块的结束位置（下一个interface或注释或文件结束）
                    next_interface_pos = content.find(
                        "interface ", interface_pos + len(f"interface {interface_name}")
                    )
                    next_comment_pos = content.find("#", interface_pos)

                    if next_interface_pos != -1 and next_comment_pos != -1:
                        block_end = min(next_interface_pos, next_comment_pos)
                    elif next_interface_pos != -1:
                        block_end = next_interface_pos
                    elif next_comment_pos != -1:
                        block_end = next_comment_pos
                    else:
                        block_end = len(content)

                    # 提取接口配置块
                    interface_block = content[interface_pos:block_end]

                    # 替换ip_address行
                    if "static ip_address=" in interface_block:
                        # 如果已有ip_address行，替换它
                        updated_block = re.sub(
                            r"(static ip_address=)(.*?)(\s|$)",
                            f"static ip_address={ip_address}/{netmask}",
                            interface_block,
                        )
                    else:
                        # 如果没有ip_address行，添加到interface行后
                        interface_line_end = interface_block.find("\n")
                        if interface_line_end == -1:
                            interface_line_end = len(interface_block)
                        updated_block = (
                            interface_block[:interface_line_end]
                            + "\n"
                            + new_ip_line
                            + interface_block[interface_line_end:]
                        )

                    # 更新内容
                    content = (
                        content[:interface_pos] + updated_block + content[block_end:]
                    )
                else:
                    # 添加新配置到文件末尾
                    content += new_config

                # 使用sudo命令写入修改后的配置，因为需要root权限
                cmd = f"echo '{content}' | sudo tee {dhcpcd_conf_path} > /dev/null"
                result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
                if result.returncode != 0:
                    error_message = result.stderr.strip() or "未知错误"
                    raise Exception(f"写入配置文件失败: {error_message}")

                # 清理接口的旧IP地址
                flush_result = subprocess.run(
                    ["sudo", "ip", "addr", "flush", "dev", interface_name],
                    capture_output=True,
                    text=True,
                )
                if flush_result.returncode != 0:
                    error_message = flush_result.stderr.strip() or "未知错误"
                    print(f"清理旧IP地址时警告: {error_message}")
                    # 不抛出异常，继续执行重启服务

                # 重启dhcpcd服务以应用更改
                result = subprocess.run(
                    ["sudo", "systemctl", "restart", "dhcpcd"],
                    capture_output=True,
                    text=True,
                )
                if result.returncode != 0:
                    error_message = result.stderr.strip() or "未知错误"
                    raise Exception(f"重启dhcpcd服务失败: {error_message}")

            # 验证IP地址是否真的被设置成功
            # # 先短暂延迟，确保系统有时间应用新的IP设置
            # import time

            # time.sleep(10)  # 稍长延迟，确保服务重启完成

            # # 重新获取该接口的IP地址进行验证
            # new_ip = self.get_interface_ip(interface_name)
            # if new_ip == ip_address:
            #     print(f"成功将 {interface_name} 的IP地址设置为 {ip_address}")
            #     return True
            # else:
            #     # 尽管命令执行成功，但IP没有被正确设置
            #     raise Exception(
            #         f"IP地址设置命令执行成功，但接口IP实际为 {new_ip}，与目标IP {ip_address} 不符"
            #     )

            # 如果所有操作都成功完成，返回True
            return True
        except ValueError:
            raise
        except Exception as e:
            print(f"设置网络接口 '{interface_name}' 的IP地址时出错: {e}")
            raise

    def is_valid_ip(self, ip_address: str) -> bool:
        """
        验证IP地址是否有效

        Args:
            ip_address (str): 要验证的IP地址

        Returns:
            bool: 如果IP地址有效则返回True，否则返回False
        """
        # 用正则的方式验证IP地址格式
        ip_pattern = r"^((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$"
        return bool(re.match(ip_pattern, ip_address))


if __name__ == "__main__":
    # 创建IpControl实例
    ip_control = IpControl()
    print(ip_control.get_all_interfaces())
    print(ip_control.get_interface_ip("eth1"))
    print(ip_control.get_interface_ip("eth0"))

    # 测试设置指定接口IP
    try:
        _ = ip_control.set_interface_ip("eth0", "192.168.1.100")
    except ValueError as e:
        pass
    finally:
        print(ip_control.get_interface_ip("eth0"))