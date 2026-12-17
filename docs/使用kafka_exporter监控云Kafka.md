# 使用 kafka_exporter 监控云 Kafka

### 一、在 TenSunS 中接入云 Kafka

#### 1. 新增云账号并勾选 KAFKA

在 `云资源管理` - `接入云厂商` - `新增云资源` 中选择 `腾讯云`、`阿里云` 或 `华为云`，填写 AK/SK 和区域，资源类型勾选 `KAFKA`，并设置 `KAFKA同步间隔`。

> 目前支持腾讯云 CKafka、阿里云消息队列 Kafka、华为云 Kafka。
>
> 腾讯云 AK/SK 需要具备 `ckafka:DescribeInstancesDetail`（查询 CKafka 实例详情）权限，建议授予只读权限。
>
> 阿里云、华为云请使用对应云厂商的只读 AK/SK，并确保拥有 Kafka 实例列表查询权限。
>
> 腾讯云的分组同步使用 DCDB 的 `DescribeProjects` 接口获取项目列表，AK/SK 也需要具备相应的只读权限。

#### 2. 编辑已有腾讯云账号

对已经添加过的腾讯云账号，点击 `编辑云资源`，选择对应的厂商、账号及区域，勾选 `KAFKA` 并设置同步间隔即可。

#### 2. 接入自建 Kafka

进入 `云资源管理` - `KAFKA管理` - `自建KAFKA管理`，点击 `新增`，填写：

- 机房/公司、租户/部门、区域/项目、分组/环境
- 名称
- 版本（例如 `2.4.1`）
- 实例（Kafka bootstrap server，例如 `10.0.1.25:9092`）
- Exporter（该集群对应的 kafka_exporter 地址，例如 `10.0.0.26:9308`）

也支持通过 `导出` 获取模板后批量 `导入`。前 5 个字段组合后需唯一，重复会覆盖已有监控项。

#### 3. 查看云 KAFKA 列表

同步完成后，在 `云资源管理` - `KAFKA管理` - `云KAFKA列表` 查看同步到的 CKafka 实例，包括实例地址、版本、带宽、磁盘、Topic 数、到期日等信息。

### 二、部署 kafka_exporter

`kafka_exporter` 一个进程只能监控一个 Kafka 集群，因此每个 CKafka 实例需要单独部署一个 `kafka_exporter`。

新建 `docker-compose.yml`：

```yaml
version: "3.2"
services:
  kafka-exporter-ckafka-1:
    image: danielqsj/kafka-exporter:latest
    container_name: kafka-exporter-ckafka-1
    restart: unless-stopped
    command:
      - "--kafka.server=10.0.1.25:9092"
      - "--kafka.version=2.4.1"
    ports:
      - 9308:9308
    network_mode: "host"
```

- `--kafka.server` 填写 `云KAFKA列表` 中的 `实例` 地址（CKafka 的 Vip 和端口）。
- `--kafka.version` 填写 `云KAFKA列表` 中的版本，例如 `2.4.1`、`2.8.1`。
- 每个实例使用不同的容器名和宿主机端口，例如 `9308`、`9309`、`9310`。

### 三、在 TenSunS 中填写 Exporter 地址

在 `云KAFKA列表` 中点击实例右侧的 `自定义实例`，打开 `自定义Exporter地址`，填写该实例对应的 `kafka_exporter` 地址，例如 `10.0.0.26:9308`。

> 该地址会写入 Consul 的 Meta，Prometheus 通过 Consul 自动发现时使用；Kafka 实例本身的健康检查仍然使用 CKafka 的实例地址和端口。

### 四、生成 Prometheus 配置

进入 `云资源管理` - `KAFKA管理` - `Prometheus 配置`，选择需要自动发现的 KAFKA 组，点击 `生成配置`，将生成的 JOB 复制到 Prometheus 配置中。

生成的配置会：

- 通过 Consul 自动发现 KAFKA 实例；
- 使用实例 Meta 中的 `exporter` 地址作为抓取目标；
- 将实例名称写入 `name` 标签，供 Grafana 看板区分集群；
- 自动丢弃已关机（OFF）的实例。

#### HTTP SD 方式（可选，Prometheus 无需直连 Consul）

在 `Prometheus 配置` 页面将服务发现方式切换为 `HTTP SD`，填写 TenSunS 地址后点击 `生成配置`，或直接参考：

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

完整说明见 [Prometheus HTTP SD 服务发现](Prometheus%20HTTP%20SD服务发现.md)。

### 五、告警规则与 Grafana 看板

- `KAFKA管理` - `告警规则` 提供了 Broker 异常、消费组无成员、消息积压、分区副本异常、Exporter 异常等参考规则。
- `KAFKA管理` - `Grafana 看板` 使用中文看板 [KAFKA Dashboard CN](https://grafana.com/grafana/dashboards/21078)，看板 ID：`21078`。
