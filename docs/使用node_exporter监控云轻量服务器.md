# 使用 node_exporter 监控云轻量服务器

### 一、在 TenSunS 中接入云轻量服务器

#### 1. 新增云账号并勾选轻量服务器

在 `云资源管理` - `接入云厂商` - `新增云资源` 中选择 `阿里云`、`腾讯云` 或 `华为云`，填写 AK/SK 和区域，资源类型勾选 `轻量服务器`，并设置 `轻量服务器同步间隔`。

> 目前支持阿里云简单应用服务器、腾讯云轻量应用服务器、华为云 HECS/Flexus。

#### 2. 编辑已有云账号

对已经添加过的云账号，点击 `编辑云资源`，选择对应的厂商、账号及区域，勾选 `轻量服务器` 并设置同步间隔即可。

#### 3. 查看云轻量服务器列表

同步完成后，在 `云资源管理` - `轻量服务器管理` - `云轻量服务器列表` 查看同步到的轻量服务器，包括实例地址、公网 IP、操作系统、CPU、内存、到期日等信息。

### 二、安装 node_exporter / windows_exporter

轻量服务器与 ECS 一样，需要在主机上安装对应的 Exporter：

- Linux：安装 `node_exporter`，默认端口 `9100`。
- Windows：安装 `windows_exporter`，默认端口 `9182`。

TenSunS 会根据云厂商返回的操作系统类型自动选择默认端口，也可以在 `云轻量服务器列表` 的 `自定义实例` 中修改 IP 和端口。

### 三、生成 Prometheus 配置

进入 `云资源管理` - `轻量服务器管理` - `Prometheus 配置`，选择需要自动发现的轻量服务器组，并选择操作系统类型，点击 `生成配置`，将生成的 JOB 复制到 Prometheus 配置中。

生成的配置会通过 Consul 自动发现轻量服务器，并按系统类型生成 `node_exporter` / `windows_exporter` 的 JOB。

#### HTTP SD 方式（可选，Prometheus 无需直连 Consul）

在 `Prometheus 配置` 页面将服务发现方式切换为 `HTTP SD`，填写 TenSunS 地址后点击 `生成配置`，或直接参考：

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

完整说明见 [Prometheus HTTP SD 服务发现](Prometheus%20HTTP%20SD服务发现.md)。

### 四、告警规则与 Grafana 看板

- `轻量服务器管理` - `告警规则` 提供 CPU、内存、磁盘、网络等参考规则。
- `轻量服务器管理` - `Grafana 看板` 使用 Node Exporter Dashboard，看板 ID：`8919`。
