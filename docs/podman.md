查看运行容器

```bash
podman ps
```

进入容器

```bash
podman exec -it <容器名称> /bin/bash
```

查看容器

```bash
podman ps -a
```

查看镜像

```bash
podman images
```

构建镜像

```bash
podman build -t <镜像名称>:<版本> .
```

启动容器

```bash
podman start <容器名称>
```

停止容器

```bash
podman stop <容器名称>
```

在容器中运行镜像

```bash
podman run -d -p 5000:5000 --name <容器名称> <镜像名称:版本>
```

删除镜像

```bash
podman rmi <镜像id>
```

删除容器

```bash
podman rm <容器id>
```


安装podman

```bash
sudo apt install podman

# 安装成功后检查版本
podman --version
```

镜像保存为文件
```bash
podman save -o <文件名>.tar localhost/<镜像名称:版本>
```

加载镜像
```bash
podman load -i <文件名>.tar
```

## 开机自启动

生成服务文件
```bash
podman generate systemd --name <容器名> --new > ~/.config/systemd/user/<容器名>.service
```

_生成服务文件之前需要先停止容器， `podman stop <容器名>`_
_如果没有~/.config/systemd/user路径需要先创建，`mkdir -p ~/.config/systemd/user`_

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

配置镜像
```bash
sudo nano ~/.config/containers/registries.conf
```
输入以下内容
```conf
unqualified-search-registries = ["docker.io"]

[[registry]]
location = "docker.io"
[[registry.mirror]]
location = "docker.xuanyuan.run"
```

登录镜像仓库
```bash
podman login -u <用户名> -p <密码> docker.xuanyuan.run
```
