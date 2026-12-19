# install-old：v1.2.1 及更早版本的安装脚本

**这里的脚本从 v1.3.0 起停止维护，仅适用于 v1.2.1 及更早的版本。**

v1.3.0 把前后端整体升级到了新的技术栈（Vue 3、Flask 3、Python 3.14），镜像需要从源码重新构建，
安装方式也变了：请使用仓库根目录的 `docker-compose.yml`，步骤见 [README 的「部署说明」](../README.md#部署说明)。

## 这里的脚本与现状

| 脚本 | 说明 | 现状 |
|---|---|---|
| `docker-compose/all_install.sh` | 一键安装 TenSunS + Consul | 拉取的是已发布的镜像，拿到的是 v1.2.1 |
| `docker-compose/tensuns_install_only.sh` | 只安装 TenSunS（已有 Consul 时用） | 同上 |
| `docker-compose/consul_install_only.sh` | 只安装 Consul | Consul 的镜像与版本没有变化，仍可使用 |
| `k8s/install.sh` | 生成 K8S 的安装 yaml | 拉取的是已发布的镜像，拿到的是 v1.2.1 |

从网上文章里看到的 `curl ... \| sudo bash` 一键安装命令，用的就是这里的第一或第三个脚本。

## 为什么还留着

还在使用 v1.2.1 的用户需要这些脚本来查看或重装旧版本。脚本的内容没有改动，只是目录改了名。

## 从旧版本升级到 v1.3.0

见 [README 的「v1.3.0 升级须知」](../README.md#部署说明)。有两点要注意：Consul 的管理令牌要保持一致，
Consul 数据目录的挂载方式新旧不同。
