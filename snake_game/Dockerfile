FROM python:3.12-slim

WORKDIR /app

# 只安装贪吃蛇实际用到的两个轻量依赖（如果国内下载慢，可在末尾加 -i https://pypi.tuna.tsinghua.edu.cn/simple）
RUN pip install --no-cache-dir "fastapi>=0.110" "uvicorn>=0.29"

# 只拷贝运行所需的代码和前端静态资源
COPY server.py ./
COPY static ./static

# 关键配置：容器内必须监听 0.0.0.0 外部才能访问；数据库放到 /data 目录方便持久化挂载
ENV SNAKE_HOST=0.0.0.0 \
    SNAKE_PORT=8000 \
    SNAKE_DB_PATH=/data/scores.db

EXPOSE 8000

CMD ["python", "server.py"]