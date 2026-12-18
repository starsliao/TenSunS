# 必须使用 glibc 基础镜像（slim），不能用 alpine：
# 华为云 SDK 核心强制依赖 pymongo，而 pymongo 没有 musl wheel，在 alpine 上只能源码编译。
# BASE_IMAGE 可在构建时覆盖，例如换成自己仓库里的同版本镜像：
#   docker build --build-arg BASE_IMAGE=python:3.14-slim -t flask-consul .
ARG BASE_IMAGE=registry.cn-shenzhen.aliyuncs.com/starsl/python:3.14-slim

# ── 构建阶段：安装依赖 ──────────────────────────────────────────────────────────
FROM ${BASE_IMAGE} AS builder

# 固定 pip / setuptools 版本，避免基础镜像自带的版本过旧导致解析失败
ARG PIP_VERSION=26.3.1
ARG SETUPTOOLS_VERSION=84.2.1
# Python 包的下载源。默认用腾讯云的镜像；在腾讯云服务器上可以换成内网地址
# https://mirrors.tencentyun.com/pypi/simple（不经过公网）。改的地方是仓库根目录的 .env，
# 见 PIP_INDEX 这一项。单独用 docker build 时用 --build-arg PIP_INDEX=... 覆盖。
ARG PIP_INDEX=https://mirrors.cloud.tencent.com/pypi/simple

COPY requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir --index-url ${PIP_INDEX} \
        "pip==${PIP_VERSION}" "setuptools==${SETUPTOOLS_VERSION}" \
    && python -m pip install --no-cache-dir --index-url ${PIP_INDEX} \
        -r /tmp/requirements.txt

# ── 运行阶段：只带应用代码与已安装的依赖 ────────────────────────────────────────
FROM ${BASE_IMAGE}

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /flask
COPY --from=builder /usr/local/lib/python3.14/site-packages /usr/local/lib/python3.14/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY . /flask

# 时区（APScheduler 与日志使用本地时间）；镜像内无 cron 等其它服务，无需额外清理
RUN sed -i 's@deb.debian.org@mirrors.aliyun.com@g' /etc/apt/sources.list.d/debian.sources 2>/dev/null || true \
    && apt-get update \
    && apt-get install -y --no-install-recommends tzdata curl \
    && ln -snf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
    && echo "Asia/Shanghai" > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

# 以非 root 用户运行；定时任务的锁文件目录需要可写
RUN groupadd -r tensuns && useradd -r -g tensuns -d /flask -s /sbin/nologin tensuns \
    && mkdir -p /run/tensuns && chown -R tensuns:tensuns /flask /run/tensuns
USER tensuns

# 定时任务锁文件放在可写的 /run/tensuns 下
ENV scheduler_lock_file=/run/tensuns/scheduler.lock

EXPOSE 2026

# 单 worker + 多线程：APScheduler 运行在进程内，wsgi.py 用文件锁保证多 worker 时任务也只执行一份
CMD ["gunicorn", "-w", "1", "--threads", "8", "-b", "0.0.0.0:2026", "--timeout", "60", "--access-logfile", "-", "wsgi:app"]
