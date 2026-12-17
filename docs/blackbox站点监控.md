### Consul字段设计说明

- 所有数据存在一个名为`blackbox_exporter`的Services项中，每个监控目标为一个子Service。
- 每个Service使用Meta的kv保存监控目标的属性：`module`，`company`，`project`，`env`，`name`，`instance`，分别表示：监控类型，公司部门，项目，环境，名称，实例url。
- **新增监控时，监控类型字段(`module`)和Blackbox配置中的`module`必须保持一致。**
- **前5个字段合并即为consul的serviceID，作为唯一监控项标识**

---

### 配置Prometheus与Blackbox

#### 原理：基于Consul实现Prometheus的自动发现功能配置
- 把Consul每个service的Meta的KV关联到Prometheus每个指标的标签。
- 根据每个指标的标签来对监控目标分类，分组，方便管理维护。
##### 1. 配置Blackbox_Exporter
- 在Web页面点击`Blackbox 站点监控/Blackbox 配置`，点击`复制配置`。
- 编辑blackbox_exporter的`blackbox.yml`，清空已有的配置，把复制的内容粘贴进去，重启blackbox_exporter。
##### 2. 配置Prometheus
- 在Web页面点击`Blackbox 站点监控/Prometheus 配置`，点击`复制配置`。
- 编辑Prometheus的`prometheus.yml`，把复制的内容追加到最后，reload或重启Prometheus。
##### 2.1 配置Prometheus（HTTP SD 方式，可选）
如果 Prometheus 不方便访问 Consul，可以在 `Blackbox 站点监控/Prometheus 配置` 页面将服务发现方式切换为 `HTTP SD`，填写 TenSunS 地址后点击 `生成配置`。也可以直接参考：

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

完整说明见 [Prometheus HTTP SD 服务发现](Prometheus%20HTTP%20SD服务发现.md)。

##### 3. 配置Prometheus告警规则
- 在Web页面点击`Blackbox 站点监控/告警规则`，点击`复制配置`。
- 编辑Prometheus的`rules.yml`，把复制的内容追加到最后，reload或重启Prometheus。
##### 4. 查看Prometheus
- 在Prometheus的Web页面中，点击Status-Targets，能看到新增的Job即表示数据同步到Prometheus。
##### 5. 导入Blackbox Exporter Dashboard
- 支持Grafana 8，基于blackbox_exporter 0.19.0设计
- 采用图表+曲线图方式展示TCP，ICMP，HTTPS的服务状态，各阶段请求延时，HTTPS证书信息等
- 优化展示效果，支持监控目标的分组、分类级联展示，多服务同时对比展示。
- **导入ID：9965**
- 详细URL：[https://grafana.com/grafana/dashboards/9965](https://grafana.com/grafana/dashboards/9965)

---

#### 批量导入脚本【现已支持直接在Web页面上批量导入监控站点！】

在项目仓库根目录的`tools`目录下：编辑`blackbox-instance.list`，写入监控目标的信息：监控类型，公司/部门，项目，环境，名称，实例url，每行一个，空格分隔。

**注意：前5个字段组合起来必须唯一，作为一个监控项的ID。即Consul的ServiceID**

再修改导入脚本`blackbox-input.py`中的consul_token和consul_url，保存后执行`blackbox-input.py`，即可导入所有监控目标到Consul，并符合Prometheus的自动发现配置。
