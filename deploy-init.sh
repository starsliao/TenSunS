#!/usr/bin/env bash
# TenSunS 部署前的初始化：检查 .env，并生成 Consul 的配置文件。
#
# 用法（在仓库根目录）：
#   cp .env.example .env      # 第一次部署前
#   vim .env                  # 填写 CONSUL_TOKEN 与 ADMIN_PASSWD
#   ./deploy-init.sh          # 本脚本
#   docker compose up -d --build
#
# 本脚本只做两件事：校验 .env、生成 consul/config/consul.hcl。
# 它不会启动或停止任何容器，也不会修改 .env。

set -euo pipefail

cd "$(dirname "$0")"

CONFIG_DIR="consul/config"
CONFIG_FILE="$CONFIG_DIR/consul.hcl"
TEMPLATE="consul/consul.hcl.template"

# 从 .env 里读取一个变量：取第一个「NAME=值」那一行等号后面的内容，去掉两头的空白与成对的引号。
# 值后面不能写 # 注释（# 会被当作值的一部分）——这样包含 # 的密码不会被截断。
read_env() {
  local line
  line=$(grep -E "^$1=" .env | head -1 || true)
  if [ -z "$line" ]; then
    echo ""
    return
  fi
  printf '%s\n' "$line" | sed -E \
    -e 's/^[^=]*=//' \
    -e 's/^[[:space:]]+//' -e 's/[[:space:]]+$//' \
    -e 's/^"(.*)"$/\1/' \
    -e "s/^'(.*)'$/\1/"
}

failed=0
fail() { echo "  ✗ $*" >&2; failed=1; }

# ── 1. 检查 .env ──────────────────────────────────────────────────────────────
if [ ! -f .env ]; then
  echo "没有找到 .env。请先执行：  cp .env.example .env   然后填写里面的 CONSUL_TOKEN 与 ADMIN_PASSWD" >&2
  exit 1
fi
if [ ! -f "$TEMPLATE" ]; then
  echo "没有找到 Consul 配置模板 $TEMPLATE（本脚本需要与它放在同一个仓库里）。" >&2
  exit 1
fi

CONSUL_TOKEN_VALUE="$(read_env CONSUL_TOKEN)"
ADMIN_PASSWD_VALUE="$(read_env ADMIN_PASSWD)"

echo "检查 .env ..."
if [ -z "$CONSUL_TOKEN_VALUE" ]; then
  fail "CONSUL_TOKEN 没有填写"
elif [ "$CONSUL_TOKEN_VALUE" = "change-me-to-a-random-string" ]; then
  fail "CONSUL_TOKEN 还是 .env.example 里的占位符，请换成一个随机字符串（生成方法见 .env.example 末尾）"
elif [ "${#CONSUL_TOKEN_VALUE}" -lt 16 ]; then
  fail "CONSUL_TOKEN 太短（现在 ${#CONSUL_TOKEN_VALUE} 个字符，至少 16 个）"
fi

if [ -z "$ADMIN_PASSWD_VALUE" ]; then
  fail "ADMIN_PASSWD 没有填写"
elif [ "$ADMIN_PASSWD_VALUE" = "change-me-too" ] || [ "$ADMIN_PASSWD_VALUE" = "xxxxxxxx" ]; then
  fail "ADMIN_PASSWD 还是占位符，请换成你自己的密码"
fi

# ADMIN_PASSWD 通过 compose 传给后端，什么字符都可以。
# CONSUL_TOKEN 会被写进 Consul 的 HCL 配置文件（双引号字符串），其中的双引号、&、反斜杠需要转义；
# 与其实现转义，不如直接拒绝——随机字符串里不会出现它们。
if printf '%s' "$CONSUL_TOKEN_VALUE" | grep -qE '["&\\]'; then
  fail "CONSUL_TOKEN 里不能包含双引号、& 或反斜杠"
fi

if [ "$failed" -ne 0 ]; then
  echo >&2
  echo "请修改 .env 后重新运行本脚本。" >&2
  exit 1
fi
echo "  ✓ CONSUL_TOKEN、ADMIN_PASSWD 已填写"

# ── 2. 生成 Consul 的配置文件 ────────────────────────────────────────────────
mkdir -p "$CONFIG_DIR"

token_in_file=""
if [ -f "$CONFIG_FILE" ]; then
  token_in_file=$(sed -nE 's/^[[:space:]]*initial_management[[:space:]]*=[[:space:]]*"(.*)"[[:space:]]*$/\1/p' "$CONFIG_FILE" | head -1)
fi

if [ "$token_in_file" = "$CONSUL_TOKEN_VALUE" ]; then
  echo "Consul 配置已是最新（$CONFIG_FILE），无需重新生成"
else
  if [ -f "$CONFIG_FILE" ]; then
    # 已有配置里含有令牌；它可能是访问现有 Consul 数据的唯一凭据，覆盖前先备份
    backup="${CONFIG_FILE}.$(date +%Y%m%d_%H%M%S).bak"
    cp -p "$CONFIG_FILE" "$backup"
    chmod 600 "$backup"
    echo "  ! $CONFIG_FILE 已存在，但里面的令牌与 .env 不一致。"
    echo "    原文件已备份为 $backup，现在用 .env 里的令牌重新生成。"
    echo "    注意：如果 Consul 里已经有数据，请确认 .env 里的令牌就是当初创建数据时用的那一个，"
    echo "          否则那些数据将无法访问（Consul 按令牌授权）。"
    echo "          如果不想改动，把备份文件改回 $CONFIG_FILE 即可。"
  fi
  # 用 awk 的 gsub 做替换：令牌里即使含有 / 或 & 也不会出问题（sed 的替换会受这两个字符影响）
  awk -v token="$CONSUL_TOKEN_VALUE" '{ gsub(/@@CONSUL_TOKEN@@/, token); print }' "$TEMPLATE" > "$CONFIG_FILE"
  echo "  ✓ 已生成 $CONFIG_FILE"
fi

# 配置目录的权限与 install-old/docker-compose/all_install.sh 保持一致（777）。
# Consul 开启了令牌持久化（enable_token_persistence），运行时要往这个目录写文件；
# 原安装脚本一直是这样设置的，这里不做改动。
chmod 777 "$CONFIG_DIR"
chmod 644 "$CONFIG_FILE"

echo
echo "初始化完成。下一步："
echo "  docker compose up -d --build"
echo "启动后访问 http://<主机IP>:1026 ，用户名 admin，密码是 .env 里的 ADMIN_PASSWD。"
