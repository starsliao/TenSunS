# ── 构建阶段：安装依赖并打包前端 ────────────────────────────────────────────────
# Node 26 原生兼容 Vite 8，不再需要旧版的 --openssl-legacy-provider
FROM registry.cn-shenzhen.aliyuncs.com/starsl/node:26-alpine AS builder

ADD . /vue
WORKDIR /vue

# 优先使用 npm ci（严格按 package-lock.json 安装，保证可复现），
# lock 文件与 package.json 不同步时退回 npm install
RUN npm ci --no-audit --no-fund --registry=https://registry.npmmirror.com \
    || npm install --no-audit --no-fund --registry=https://registry.npmmirror.com
RUN npm run build

# ── 运行阶段：nginx 托管静态文件并反向代理 /api ────────────────────────────────
FROM registry.cn-shenzhen.aliyuncs.com/starsl/nginx:1.31-alpine

WORKDIR /www
COPY --from=builder /vue/http-ops.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /vue/dist dist/

EXPOSE 1026
