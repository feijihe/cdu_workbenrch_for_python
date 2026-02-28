#!/bin/bash
# cdu-deploy-simple.sh

set -e

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1"
}

# 加载镜像
log "加载镜像..."
podman load -i ~/code/cdu-workbench.tar

# 清理旧容器
podman stop cdu 2>/dev/null || true
podman rm cdu 2>/dev/null || true

# 启动容器
log "启动容器..."
podman run -d \
  -p 5000:5000 -p 1161:1161 -p 5020:5020 \
  --device /dev/com4:/dev/com4 \
  -v ~/code/cdu_workbenrch_for_python/app/configuration/:/app/app/configuration \
  --name cdu cdu-workbench:1.0.12

# 设置开机自启动
log "设置开机自启动..."
mkdir -p ~/.config/systemd/user
podman stop cdu
podman generate systemd --name cdu --new > ~/.config/systemd/user/cdu.service
systemctl --user daemon-reload
systemctl --user enable cdu.service
systemctl --user start cdu.service

log "部署完成!"
