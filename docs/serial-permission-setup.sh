#!/bin/bash
# serial-permission-setup.sh
# 精简版 - 只配置 com* 对应的 ttyAMA* 设备

set -e

echo "=== 串口权限配置 (com* -> ttyAMA*) ==="

# 检查root权限
if [ "$EUID" -ne 0 ]; then
    echo "请使用sudo运行: sudo ./serial-permission-setup.sh"
    exit 1
fi

# 检查是否有 com* 设备
if ! ls /dev/com* 1> /dev/null 2>&1; then
    echo "未找到 /dev/com* 设备"
    exit 1
fi

# 检查 ttyAMA* 设备权限
NEEDS_FIX=false
echo "检查 ttyAMA* 设备权限:"
for device in /dev/ttyAMA*; do
    if [ -e "$device" ]; then
        perm=$(stat -c "%a" "$device" 2>/dev/null || echo "000")
        if [ "$perm" = "666" ]; then
            echo "✅ $device: 权限正确 (0666)"
        else
            echo "❌ $device: 权限不正确 ($perm)"
            NEEDS_FIX=true
        fi
    fi
done

# 如果权限正确，退出
if [ "$NEEDS_FIX" = false ]; then
    echo "所有 ttyAMA* 设备权限正确，无需操作"
    exit 0
fi

# 创建udev规则 - 只针对 ttyAMA*
echo "创建udev规则..."
cat > /etc/udev/rules.d/99-com-ports.rules << 'EOF'
# com* 串口设备权限规则 - 只针对 ttyAMA*
KERNEL=="ttyAMA[0-9]*", MODE="0666"
EOF

# 重新加载规则
udevadm control --reload-rules
udevadm trigger --subsystem-match=tty

echo "等待设备更新..."
sleep 2

# 立即应用权限
for device in /dev/ttyAMA*; do
    if [ -e "$device" ]; then
        chmod 666 "$device"
    fi
done

# 验证结果
echo "最终权限状态:"
for device in /dev/ttyAMA*; do
    if [ -e "$device" ]; then
        perm=$(stat -c "%a" "$device" 2>/dev/null || echo "000")
        if [ "$perm" = "666" ]; then
            echo "✅ $device: 权限正确"
        else
            echo "❌ $device: 权限设置失败"
        fi
    fi
done

echo "配置完成"
