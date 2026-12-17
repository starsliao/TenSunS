# 使用 elasticsearch_exporter 监控云 Elasticsearch

### 一、在 TenSunS 中接入云 ES

#### 1. 新增云账号并勾选 ES

在 `云资源管理` - `接入云厂商` - `新增云资源` 中选择 `阿里云`、`腾讯云` 或 `华为云`，填写 AK/SK 和区域，资源类型勾选 `ES`，并设置 `ES同步间隔`。

> 目前支持阿里云 Elasticsearch、腾讯云 Elasticsearch Service、华为云 CSS（Cloud Search Service）。

#### 2. 编辑已有云账号

对已经添加过的云账号，点击 `编辑云资源`，选择对应的厂商、账号及区域，勾选 `ES` 并设置同步间隔即可。

#### 2. 接入自建 ES

进入 `云资源管理` - `ES管理` - `自建ES管理`，点击 `新增`，填写：

- 机房/公司、租户/部门、区域/项目、分组/环境
- 名称
- 版本（例如 `7.10.1`）
- 实例（ES 地址，例如 `10.0.1.25:9200`）
- Exporter（该集群对应的 elasticsearch_exporter 地址，例如 `10.0.0.26:9114`）

也支持通过 `导出` 获取模板后批量 `导入`。前 5 个字段组合后需唯一，重复会覆盖已有监控项。

#### 3. 查看云 ES 列表

同步完成后，在 `云资源管理` - `ES管理` - `云ES列表` 查看同步到的 ES 实例，包括实例地址、版本、CPU、内存、磁盘、节点数、类型、到期日等信息。

### 二、部署 elasticsearch_exporter

`elasticsearch_exporter` 一个进程只能监控一个 ES 集群，因此每个云 ES 实例需要单独部署一个 `elasticsearch_exporter`。

新建 `docker-compose.yml`：

```yaml
version: "3.2"
services:
  elasticsearch-exporter-es-1:
    image: quay.io/prometheuscommunity/elasticsearch-exporter:latest
    container_name: elasticsearch-exporter-es-1
    restart: unless-stopped
    command:
      - "--es.uri=http://10.0.1.25:9200"
      - "--es.all"
      - "--es.indices"
    ports:
      - 9114:9114
    network_mode: "host"
```

- `--es.uri` 填写 `云ES列表` 中的 `实例` 地址。
- 如果 ES 开启了认证，使用 `--es.uri=http://user:password@10.0.1.25:9200` 或参考 exporter 文档配置 SSL。
- 每个实例使用不同的容器名和宿主机端口，例如 `9114`、`9115`、`9116`。

### 三、在 TenSunS 中填写 Exporter 地址

在 `云ES列表` 中点击实例右侧的 `自定义实例`，打开 `自定义Exporter地址`，填写该实例对应的 `elasticsearch_exporter` 地址，例如 `10.0.0.26:9114`。

> 该地址会写入 Consul 的 Meta，Prometheus 通过 Consul 自动发现时使用；ES 实例本身的健康检查仍然使用云 ES 的实例地址和端口。

### 四、生成 Prometheus 配置

进入 `云资源管理` - `ES管理` - `Prometheus 配置`，选择需要自动发现的 ES 组，点击 `生成配置`，将生成的 JOB 复制到 Prometheus 配置中。

生成的配置会：

- 通过 Consul 自动发现 ES 实例；
- 使用实例 Meta 中的 `exporter` 地址作为抓取目标；
- 将实例名称写入 `name` 标签，供 Grafana 看板区分集群；
- 自动丢弃已关机（OFF）的实例。

#### HTTP SD 方式（可选，Prometheus 无需直连 Consul）

在 `Prometheus 配置` 页面将服务发现方式切换为 `HTTP SD`，填写 TenSunS 地址后点击 `生成配置`，或直接参考：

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

完整说明见 [Prometheus HTTP SD 服务发现](Prometheus%20HTTP%20SD服务发现.md)。

### 五、告警规则与 Grafana 看板

- `ES管理` - `告警规则` 提供了集群状态异常、未分配分片、JVM 堆内存使用率过高、线程池拒绝任务、Exporter 异常等参考规则。
- `ES管理` - `Grafana 看板` 使用 [Elasticsearch Exporter Quickstart Dashboard](https://grafana.com/grafana/dashboards/14191)，看板 ID：`14191`。
