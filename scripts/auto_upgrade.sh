#!/bin/bash

# 设置错误处理：遇到错误立即退出
set -e

MOUNT_POINT="$1"
LOG="/var/log/auto_upgrade.log"
# 定义日志函数
log_info() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] INFO: $1" >> $LOG
}

log_error() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: $1" >> $LOG
}

log_info "挂载点: $MOUNT_POINT"
PROJECT_NAME="cdu_workbenrch_for_python"

# 定义文件路径
TARGET_PROJECT_PATH="$MOUNT_POINT/$PROJECT_NAME/"

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# 当前项目路径为脚本目录的上级目录
CURRENT_PROJECT_PATH="$SCRIPT_DIR/../"
VERSION_FILE="app/__init__.py" 

# 检查当前项目路径是否存在
if [ ! -d "$CURRENT_PROJECT_PATH" ]; then
    log_error "当前项目路径不存在: $CURRENT_PROJECT_PATH"
    exit 1
fi

# 检查版本文件是否存在
if [ ! -f "$CURRENT_PROJECT_PATH/$VERSION_FILE" ]; then
    log_error "当前版本文件不存在: $CURRENT_PROJECT_PATH/$VERSION_FILE"
    exit 1
fi

# 使用grep命令查找版本信息
# 使用更兼容的方式提取版本号，避免复杂的转义
CURRENT_VERSION=$(grep -o "__version__ = ['\"][0-9.]*['\"]" "$CURRENT_PROJECT_PATH/$VERSION_FILE" | cut -d "'" -f 2)
TARGET_VERSION=$(grep -o "__version__ = ['\"][0-9.]*['\"]" "$TARGET_PROJECT_PATH/$VERSION_FILE" 2>/dev/null | cut -d "'" -f 2)

if [ -n "$CURRENT_VERSION" ]; then
    log_info "当前项目版本: $CURRENT_VERSION"
else
    log_error "未找到当前项目版本信息"
    exit 1
fi

if [ -n "$TARGET_VERSION" ]; then
    log_info "目标项目版本: $TARGET_VERSION"
else
    log_info "未找到目标项目版本信息，将进行首次部署"
    TARGET_VERSION="0.0.0"  # 设置默认目标版本为0.0.0
fi

# 版本比较函数
version_gt() {
    test "$(printf '%s\n' "$@" | sort -V | head -n1)" != "$1"
}

# # 版本比较逻辑
# if version_gt "$TARGET_VERSION" "$CURRENT_VERSION"; then
#     log_info "检测到新版本: $TARGET_VERSION (当前版本: $CURRENT_VERSION)"
#     UPDATE_TYPE="升级"
#     UPDATE_ACTION="应用新版本"
# elif version_gt "$CURRENT_VERSION" "$TARGET_VERSION"; then
#     log_info "检测到旧版本: $TARGET_VERSION (当前版本: $CURRENT_VERSION)"
#     UPDATE_TYPE="回退"
#     UPDATE_ACTION="执行回退操作"
# else
#     log_info "版本未变化 ($CURRENT_VERSION)，无需操作"
#     exit 0
# fi

if version_gt "$CURRENT_VERSION" "$TARGET_VERSION"; then
    log_info "未检测到信版本: $TARGET_VERSION (当前版本: $CURRENT_VERSION)"
    exit 0
# 检测到版本差异，询问是否执行操作
echo "检测到版本差异，是否${UPDATE_TYPE}"

log_info "开始${UPDATE_ACTION}"

# 确保目标路径存在
    # 检查目标目录是否可写
if [ ! -w "$CURRENT_PROJECT_PATH" ]; then
    log_error "当前目录不可写: $CURRENT_PROJECT_PATH"
    exit 1
fi

# 使用rsync同步目录，确保正确复制内容并处理增量更新，不保留文件权限
if rsync -av --no-p --delete --exclude='*.pyc' --exclude='.venv' --exclude='__pycache__' --exclude='.git' --exclude='docs' --exclude='*.md' --exclude='scripts' --exclude='logs' "$TARGET_PROJECT_PATH/" "$CURRENT_PROJECT_PATH/"; then
    log_info "${UPDATE_ACTION}完成"
    
    # 重启应用
    log_info "重启应用服务"
    if systemctl --user restart cdu; then
        log_info "应用重启成功"
    else
        log_error "应用重启失败"
        exit 1
    fi
else
    log_error "${UPDATE_ACTION}失败"
    exit 1
fi
