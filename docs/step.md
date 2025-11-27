1. 加载镜像
   ```bash
   podman load -i ~/code/cdu-workbench.tar
   ```
3. 运行镜像
    ```bash
    podman run -d \
      -p 5000:5000 -p 1161:1161 -p 5020:5020 \
      --device /dev/com4:/dev/com4 \
      -v ~/code/cdu_workbenrch_for_python/app/:/app/app \
      -v ~/code/cdu_workbenrch_for_python/logs/:/app/logs \
      -v ~/code/cdu_workbenrch_for_python/static_resources/:/app/static_resources \
      --name cdu cdu-workbench:1.0.11
    ```

4. 开机自启动
    停止容器
    ```bash
    podman stop cdu
    ```
    创建路径
    ```bash
    mkdir -p ~/.config/systemd/user
    ```
    生成服务文件
    ```bash
    podman generate systemd --name cdu --new > ~/.config/systemd/user/cdu.service
    ```

    重新加载Systemd配置
    ```bash
    systemctl --user daemon-reload
    ```

    设置开机自启动
    ```bash
    systemctl --user enable cdu.service
    ```

    启动服务
    ```bash
    systemctl --user start cdu.service
    ```