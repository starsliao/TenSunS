# Prometheus HTTP SD 服务发现（http_sd_configs）

## 一、概述

TenSunS 在保留 **Consul 服务发现（consul_sd_configs）** 的同时，新增了 **Prometheus HTTP Service Discovery（http_sd_configs）** 支持。

- Prometheus 只需要访问 TenSunS 的 HTTP SD 接口，**不需要 Consul 地址，也不需要 Consul Token**。
- 实现保持轻量：**不依赖数据库**；TenSunS 从已有的 Consul 服务注册表生成内存快照，按 TTL 刷新，Prometheus 请求直接读内存快照。
- Consul 短暂不可用时，TenSunS 会继续返回**最后一次成功快照**，避免 Prometheus 目标抖动。
- 需要 Prometheus **v2.27 及以上**版本（`http_sd_configs` 从该版本开始支持）。
- 两种服务发现方式可以同时使用，互不影响；HTTP SD 的数据与 Consul SD 来自同一份 TenSunS 同步数据，标签和实例保持一致。

> 参考实现：[ylighgh/prometheus-cloud-sd](https://github.com/ylighgh/prometheus-cloud-sd) 的轻量 HTTP SD 设计（内存快照 + HTTP 接口），TenSunS 在此基础上复用了已有的 Consul 服务注册数据。

## 二、接口列表

| 资源 | HTTP SD 接口 | 别名 |
| --- | --- | --- |
| ECS / 自建主机（Node Exporter） | `/api/sd/node` | `/api/sd/ecs` |
| MySQL / 云 RDS（Mysqld Exporter） | `/api/sd/mysql` | `/api/sd/rds` |
| Redis（Redis Exporter） | `/api/sd/redis` | - |
| Elasticsearch（ES Exporter） | `/api/sd/es` | `/api/sd/elasticsearch` |
| Kafka（Kafka Exporter） | `/api/sd/kafka` | - |
| 轻量服务器（Node/Windows Exporter） | `/api/sd/lightserver` | `/api/sd/lighthouse` |
| Blackbox 站点监控 | `/api/sd/blackbox` | - |
| 状态与资源统计 | `/api/sd` | - |

访问地址：

- 标准部署（nginx，Web 端口）：`http://<TenSunS>:1026/api/sd/<资源>`
- 直接访问 Flask（2026 端口）：`http://<TenSunS>:2026/api/sd/<资源>`，也支持短路径 `/sd/<资源>`

> 注意：标准 nginx 配置只代理 `/api/` 前缀，因此推荐使用 `/api/sd/...`。

## 三、返回格式

接口返回 `Content-Type: application/json`，内容是 Prometheus HTTP SD 的目标组数组：

```json
[
  {
    "targets": ["10.0.0.11:9100"],
    "labels": {
      "service": "alicloud_prod_ecs",
      "cservice": "alicloud_prod_ecs",
      "engine": "node",
      "vendor": "阿里云",
      "account": "prod",
      "region": "华东1(杭州)",
      "group": "prod",
      "name": "web-01",
      "iid": "i-xxxx",
      "instance": "10.0.0.11:9100",
      "os": "linux"
    }
  }
]
```

每个实例对应一个目标组，`targets` 为实例地址，`labels` 为实例标签。Prometheus 会自动把 `labels` 附加到目标上，不需要再写 `__meta_consul_*` 的 relabel。

## 四、标签说明

| 标签 | 说明 |
| --- | --- |
| `service` / `cservice` | Consul 服务名，例如 `alicloud_prod_redis`、`selfredis_exporter`，与 Web 页面选择的服务组一致 |
| `engine` | 资源类型：`node`、`mysql`、`redis`、`es`、`kafka`、`lightserver`、`blackbox` |
| `resource_type` | 与 `engine` 相同，兼容 prometheus-cloud-sd 风格的看板 |
| `vendor` | 云厂商或“自建” |
| `account` | 云账号 / 自建账号标识 |
| `region` | 区域 |
| `group` | 分组 |
| `name` | 实例名称 |
| `iid` | 云实例 ID |
| `instance` | 实例地址（`ip:port` 或 Blackbox 的 URL） |
| `os` | 操作系统类型（ECS / 轻量服务器 / 自建主机） |
| `itype` / `ver` / `exp` / `mem` / `cpu` / `disk` 等 | 同步到 Consul Meta 的资源字段 |
| `module` / `company` / `project` / `env` | Blackbox 监控目标字段 |
| `exporter` | ES / Kafka 实例的自定义 Exporter 地址 |

已关机（Tags 中含 `OFF` 或 Meta 中 `stat=off`）的实例默认**不返回**；需要包含时加 `?include_off=1`。

## 五、过滤参数

所有 HTTP SD 接口都支持以下可选查询参数，可组合使用：

| 参数 | 说明 | 示例 |
| --- | --- | --- |
| `services` | 按 Consul 服务名过滤，多个用英文逗号分隔 | `?services=alicloud_prod_redis,selfredis_exporter` |
| `vendor` | 按厂商过滤 | `?vendor=阿里云` |
| `account` | 按账号过滤 | `?account=prod` |
| `region` | 按区域过滤 | `?region=华东1(杭州)` |
| `group` | 按分组过滤 | `?group=prod` |
| `os` | 按操作系统过滤 | `?os=linux` |
| `include_off` | 包含已关机实例 | `?include_off=1` |

示例：

```bash
curl 'http://127.0.0.1:1026/api/sd/redis?services=alicloud_prod_redis,selfredis_exporter'
curl 'http://127.0.0.1:1026/api/sd/node?vendor=阿里云&os=linux'
```

## 六、认证（可选）

默认**无需认证**，与参考项目一样保持轻量，方便 Prometheus 直接读取。

如需开启认证，给 TenSunS 增加环境变量：

```bash
sd_token=请修改为足够长的随机字符串
```

开启后，请求需要携带 Token：

- `Authorization: Bearer <sd_token>`，或
- `?token=<sd_token>`

Prometheus 配置示例：

```yaml
http_sd_configs:
  - url: 'http://tensuns:1026/api/sd/redis'
    refresh_interval: 30s
    authorization:
      type: Bearer
      credentials: "请修改为足够长的随机字符串"
```

> 不要使用 TenSunS Web 登录 Token：登录 Token 只有 8 小时有效期，Prometheus 无法自动续期。

### 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `sd_token` | 空 | 可选，HTTP SD 的 Bearer Token；为空时不校验 |
| `sd_refresh_interval` | `30` | 内存快照刷新间隔（秒），最小 5 秒 |

## 七、Prometheus 配置说明（通用）

`http_sd_configs` 的最小配置：

```yaml
scrape_configs:
  - job_name: redis_exporter
    http_sd_configs:
      - url: 'http://tensuns:1026/api/sd/redis'
        refresh_interval: 30s
```

与 Consul SD 的区别：

- HTTP SD 已经把 `vendor`、`account`、`region`、`group`、`name`、`iid` 等标签直接附加到目标上，**不需要** `__meta_consul_service_metadata_*` 的 relabel。
- 数据库类 Exporter（MySQL / Redis）通常使用多实例模式：先把 `__address__` 写入 `__param_target`，再把 `__address__` 改成 Exporter 地址。
- Node Exporter / 轻量服务器直接抓取 `__address__` 即可。
- ES / Kafka 使用 Meta 中的 `exporter` 标签作为 `__address__`。
- Blackbox 使用 `__address__` 作为 `__param_target`，`module` 标签作为 `__param_module`。
- 已关机实例默认不返回，无需再写 `.*OFF.*` 的 drop 规则。

## 八、各资源配置示例

以下示例中的 `<TenSunS>` 请替换为 TenSunS 的访问地址（标准部署端口为 1026），`<Exporter>` 请替换为对应 Exporter 的地址和端口。

### 8.1 ECS / 自建主机（Node Exporter）

```yaml
  - job_name: node_exporter
    scrape_interval: 15s
    scrape_timeout: 5s
    http_sd_configs:
      - url: 'http://<TenSunS>:1026/api/sd/node'
        refresh_interval: 30s
    relabel_configs:
      - source_labels: [os]
        regex: linux
        action: keep

  - job_name: windows_exporter
    scrape_interval: 15s
    scrape_timeout: 5s
    http_sd_configs:
      - url: 'http://<TenSunS>:1026/api/sd/node'
        refresh_interval: 30s
    relabel_configs:
      - source_labels: [os]
        regex: windows
        action: keep
```

### 8.2 MySQL / 云 RDS（Mysqld Exporter）

```yaml
  - job_name: multi_mysqld_exporter
    scrape_interval: 15s
    scrape_timeout: 5s
    metrics_path: /probe
    http_sd_configs:
      - url: 'http://<TenSunS>:1026/api/sd/mysql'
        refresh_interval: 30s
    relabel_configs:
      - source_labels: [__address__]
        target_label: __param_target
      - source_labels: [__param_target]
        target_label: instance
      - target_label: __address__
        replacement: <Mysqld_Exporter_IP:端口>
```

### 8.3 Redis（Redis Exporter）

```yaml
  - job_name: redis_exporter
    scrape_interval: 15s
    scrape_timeout: 10s
    metrics_path: /scrape
    http_sd_configs:
      - url: 'http://<TenSunS>:1026/api/sd/redis'
        refresh_interval: 30s
    relabel_configs:
      - source_labels: [__address__]
        target_label: __param_target
      - source_labels: [__param_target]
        target_label: instance
      - target_label: __address__
        replacement: <Redis_Exporter_IP:端口>
```

### 8.4 Elasticsearch（ES Exporter）

```yaml
  - job_name: elasticsearch_exporter
    scrape_interval: 15s
    scrape_timeout: 10s
    metrics_path: /metrics
    http_sd_configs:
      - url: 'http://<TenSunS>:1026/api/sd/es'
        refresh_interval: 30s
    relabel_configs:
      - source_labels: [exporter]
        regex: .+
        action: keep
      - source_labels: [exporter]
        target_label: __address__
```

### 8.5 Kafka（Kafka Exporter）

```yaml
  - job_name: kafka_exporter
    scrape_interval: 15s
    scrape_timeout: 10s
    metrics_path: /metrics
    http_sd_configs:
      - url: 'http://<TenSunS>:1026/api/sd/kafka'
        refresh_interval: 30s
    relabel_configs:
      - source_labels: [exporter]
        regex: .+
        action: keep
      - source_labels: [exporter]
        target_label: __address__
```

### 8.6 轻量服务器（Node / Windows Exporter）

```yaml
  - job_name: node_exporter
    scrape_interval: 15s
    scrape_timeout: 5s
    http_sd_configs:
      - url: 'http://<TenSunS>:1026/api/sd/lightserver'
        refresh_interval: 30s
    relabel_configs:
      - source_labels: [os]
        regex: linux
        action: keep

  - job_name: windows_exporter
    scrape_interval: 15s
    scrape_timeout: 5s
    http_sd_configs:
      - url: 'http://<TenSunS>:1026/api/sd/lightserver'
        refresh_interval: 30s
    relabel_configs:
      - source_labels: [os]
        regex: windows
        action: keep
```

### 8.7 Blackbox 站点监控

```yaml
  - job_name: 'blackbox_exporter'
    scrape_interval: 15s
    scrape_timeout: 5s
    metrics_path: /probe
    http_sd_configs:
      - url: 'http://<TenSunS>:1026/api/sd/blackbox'
        refresh_interval: 30s
    relabel_configs:
      - source_labels: [__address__]
        target_label: __param_target
      - source_labels: [module]
        target_label: __param_module
      - source_labels: [__param_target]
        target_label: instance
      - target_label: __address__
        replacement: 127.0.0.1:9115
```

## 九、验证

```bash
# 查看状态与各资源数量
curl http://127.0.0.1:1026/api/sd

# 查看 Redis 目标
curl http://127.0.0.1:1026/api/sd/redis
```

Prometheus Web 页面：

- `Status -> Service Discovery`：能看到对应 Job 的目标。
- `Status -> Targets`：能看到目标及 `vendor`、`account`、`region`、`group`、`name` 等标签。

## 十、与 Consul SD 的关系

- Consul SD 与 HTTP SD 可以**同时使用**，HTTP SD 不会修改现有 Consul SD 配置。
- HTTP SD 的数据来源与 Consul SD 相同：TenSunS 同步到 Consul 的服务注册信息。
- HTTP SD 不需要 Prometheus 访问 Consul，也不需要 Consul Token，适合 Prometheus 与 Consul 网络隔离的场景。
- 不依赖数据库：快照保存在 TenSunS 进程内存中，TenSunS 重启后第一次请求会重新从 Consul 拉取。
- 默认部署为 gunicorn 单 worker；如果调整为多 worker，每个 worker 会各自维护一份内存快照（数据一致，只是各自刷新）。

## 十一、常见问题

| 现象 | 排查 |
| --- | --- |
| `/api/sd/*` 返回 503 | 快照尚未就绪或 Consul 不可用，查看 TenSunS 日志和 `/api/sd` 的 `last_error` |
| 返回 404 | 资源名错误，访问 `/api/sd` 查看可用资源列表 |
| 目标为空 | 检查实例是否已同步、是否被 `OFF` 过滤、`services` 参数是否与服务名一致 |
| nginx 访问 404 | nginx 只代理 `/api/` 前缀，请使用 `/api/sd/...` |
| Prometheus 版本过低 | `http_sd_configs` 需要 Prometheus >= 2.27 |
