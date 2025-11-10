FROM python:3.12-slim

WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    procps \
    && rm -rf /var/lib/apt/lists/*

# 创建日志目录并设置权限
RUN mkdir -p /app/logs && chmod 777 /app/logs

# 设置环境变量以确保Python正确处理异步和线程
ENV PYTHONUNBUFFERED=1
ENV PYTHONASYNCIODEBUG=0

# 复制依赖文件并安装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目文件
COPY . .

# 暴露端口
EXPOSE 5000

# 启动命令 - 添加worker和线程配置
# hypercorn run:app --bind 0.0.0.0:5050 --workers 1 --log-level info
CMD ["hypercorn", "run:app", "--bind", "0.0.0.0:5000", "--workers", "1", "--log-level", "info"]
