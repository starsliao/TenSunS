#!/bin/bash
# 只安装 TenSunS（后端 flask-consul + 前端 nginx-consul），连接到已有的 Consul。
tsspath="/opt/tensuns"
mkdir -p $tsspath

cat <<EOF > $tsspath/docker-compose.yaml
services:
  flask-consul:
    image: swr.cn-south-1.myhuaweicloud.com/starsl.cn/flask-consul:latest
    container_name: flask-consul
    hostname: flask-consul
    restart: always
    volumes:
      - /usr/share/zoneinfo/PRC:/etc/localtime
    environment:
      # ↓↓↓ 下面 3 项必须修改，否则容器启动后会立即退出 ↓↓↓
      consul_token: xxxxx-xxxxx-xxxxx
      consul_url: http://x.x.x.x:8500/v1
      admin_passwd: xxxxxxxx
      log_level: INFO
      # 下面都是可选项，按需取消注释：
      # Prometheus 通过 HTTP SD（/api/sd/...）自动发现监控目标时访问接口所用的 token；留空则不鉴权
      # sd_token: please-change-me
      # Consul 读取缓存的过期时间（秒），设为 0 关闭
      # consul_kv_cache_ttl: 5
      # 云监控指标接口的结果缓存时间（秒），设为 0 关闭
      # metrics_cache_ttl: 30
      # 同步云资源时逐个查询实例详情的并发数（1~32）
      # cloud_api_concurrency: 8
      # 允许跨域访问的来源白名单（逗号分隔）；留空则不启用跨域
      # cors_origins: https://ops.example.com
      # 是否记录写接口的审计日志
      # audit_log: "true"
    networks:
      - TenSunS

  nginx-consul:
    image: swr.cn-south-1.myhuaweicloud.com/starsl.cn/nginx-consul:latest
    container_name: nginx-consul
    hostname: nginx-consul
    restart: always
    ports:
      - "1026:1026"
    volumes:
      - /usr/share/zoneinfo/PRC:/etc/localtime
    depends_on:
      - flask-consul
    networks:
      - TenSunS

networks:
  TenSunS:
    name: TenSunS
    driver: bridge
    ipam:
      driver: default
EOF

echo -e "\n编辑：$tsspath/docker-compose.yaml，修改 3 个必填的环境变量："
echo -e "\033[31;1mconsul_token\033[0m：Consul 的 ACL token（安装 Consul 时生成的 UUID）"
echo -e "\033[31;1mconsul_url\033[0m：Consul 的 HTTP API 地址（以 http 开头，/v1 要保留），例如 http://consul:8500/v1"
echo -e "\033[31;1madmin_passwd\033[0m：登录后羿运维平台 admin 用户的密码"
echo -e "这 3 项没有改的话，容器会因为校验不通过而启动失败。"
echo -e "\n启动：cd $tsspath && docker compose up -d"
echo -e "（较旧的 Docker 版本使用 docker-compose up -d）"
echo -e "查看日志：docker logs -f flask-consul"
echo -e "\n请使用浏览器访问 http://{你的IP}:1026 并登录使用"
echo -e "\033[31;1mhttp://`ip route get 1.2.3.4 | awk '{print $NF}'|head -1`:1026\033[0m\n"
