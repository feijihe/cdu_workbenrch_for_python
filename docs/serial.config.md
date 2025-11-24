1. 串口权限
   ```sh
   sudo chmod 666 /dev/com4
   ```

2. 永久修改
    ```bash
    # 创建udev规则文件
    sudo nano /etc/udev/rules.d/99-serial-ports.rules
    ```
    添加以下内容
    ```
    # 设置所有ttyAMA*设备为可读写
    KERNEL=="ttyAMA[0-9]*", MODE="0666"

    # 针对具体的com4符号链接
    SUBSYSTEM=="tty", KERNEL=="ttyAMA3", SYMLINK+="com4", MODE="0666"
    ```

    保存后执行：
    ```bash
    # 重新加载udev规则
    sudo udevadm control --reload-rules
    sudo udevadm trigger

    # 立即应用规则（可能需要重新插拔设备或重启）
    sudo udevadm trigger --subsystem-match=tty

    # 检查权限是否生效
    ls -la /dev/ttyAMA3
    ls -la /dev/com4
    ```