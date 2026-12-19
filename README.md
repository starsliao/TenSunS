<div align="center">

[![StarsL.cn](https://img.shields.io/badge/website-StarsL.cn-orange)](https://starsl.cn)
[![Commits](https://img.shields.io/github/commit-activity/m/starsliao/TenSunS?color=ffff00)](https://github.com/starsliao/TenSunS/commits/main)
[![open issues](http://isitmaintained.com/badge/open/starsliao/TenSunS.svg)](https://github.com/starsliao/TenSunS/issues)
[![Python](https://img.shields.io/badge/python-3.14-3776ab)](https://www.python.org/)
[![Node.js](https://img.shields.io/badge/node.js-%3E=v22.12-229954)](https://nodejs.org/)
[![GitHub license](https://img.shields.io/badge/license-WTFPL-blueviolet)](https://github.com/starsliao/TenSunS/blob/main/LICENSE)
[![OSCS Status](https://www.oscs1024.com/platform/badge/starsliao/TenSunS.svg?size=small)](https://www.murphysec.com/dr/Zoyt5g0huRavAtItj2)
</div>

![tensuns-arch](https://raw.githubusercontent.com/starsliao/TenSunS/main/screenshot/tensuns-arch.png)

- **v1.0.0开始支持自定义登录页，登录后你可以在`系统设置`中自定义登录页：[欢迎Show出你的登录页](https://github.com/starsliao/TenSunS/issues/75)。**
- **如果你觉得本项目还不错，[烦请在这里留下脚印](https://github.com/starsliao/TenSunS/issues/74)，简单登记下，也可以分享您的使用经验与实践，感谢支持！**
## 🏷目录
* [🚀概述](#概述)
* [🌈功能描述](#功能描述)
* [💾部署说明](#部署说明)
* [📌更新记录](#更新记录)
* [🎨截图预览](#截图预览点击查看完整截图)
* [🥇最佳实践](#最佳实践)
* [💖特别鸣谢](#特别鸣谢)

## 🦄概述
>**后羿 - TenSunS**(原ConsulManager)是一个使用Flask+Vue3开发，基于Consul的WEB运维平台，弥补了Consul官方UI对Services管理的不足；并且基于Consul的服务发现与键值存储：实现了Prometheus自动发现多云厂商各资源信息；基于Blackbox对站点监控的可视化维护；以及对自建与云上资源的优雅管理与展示。

## 🌈功能描述
### 🎡1. Consul管理(比官方更优雅的Consul Web UI)
- 支持Consul Services的增删改查，可以批量删除Service。
- 直观的查看每个Services实例的信息，及整体Services的健康状态。
- 可以便捷的对Services实例的Tags、Meta、健康检查配置管理与查询。

### 💎2. 自建与云资源监控管理(ECS/RDS/Redis/Kafka/ES/轻量服务器)
>**基于Consul实现Prometheus监控目标的自动发现，同时支持Prometheus HTTP Service Discovery（http_sd_configs）。**

- ✔**支持Prometheus HTTP SD（http_sd_configs）：Prometheus无需直连Consul，只需访问TenSunS的HTTP SD接口（`/api/sd/...`），可与Consul SD同时使用。详见 [Prometheus HTTP SD服务发现](docs/Prometheus%20HTTP%20SD服务发现.md)。**
- ✔**当前已支持对接阿里云、腾讯云、华为云、AWS。**

  - ⭐支持多云ECS/RDS/Redis，以及阿里云/腾讯云/华为云的Kafka、ES、轻量服务器的**资源、分组、标签**自动同步到Consul并接入到Prometheus自动发现！(并提供云资源信息查询与自定义页面)
  - ⭐支持多云ECS信息自动同步到**JumpServer**。
  - ⭐支持多云**账户余额**与云资源**到期日**设置阈值告警通知。
  - ⭐支持作为Exporter接入Prometheus：Prometheus增加TenSunS的JOB后可抓取云厂商的部分MySQL/Redis指标。(弥补原生Exporter无法获取部分云MySQL/Redis指标的问题)
- ✔**支持自建主机/MySQL/Redis**接入WEB管理，支持增删改查、批量导入导出，自动同步到Consul并接入到Prometheus监控！
- ✔**支持阿里云/腾讯云/华为云的Kafka、ES接入WEB管理**，自动同步实例到Consul，并提供Prometheus配置、告警规则与Grafana看板。
- ✔**支持自建Kafka、自建ES接入WEB管理**，支持增删改查、批量导入导出，自动同步到Consul并接入Prometheus监控！
- ✔**支持阿里云/腾讯云/华为云的轻量服务器接入WEB管理**，自动同步实例到Consul，并提供Prometheus配置、告警规则与Grafana看板。
- ✔提供了按需生成Prometheus配置与ECS/MySQL/Redis告警规则的功能。
- ✔设计了多个支持同步的各字段展示的Node_Exporter、Mysqld_Exporter、Redis_Exporter Grafana看板。

### 🚀3. 站点与接口监控管理
>**基于Consul + Prometheus + Blackbox_Exporter实现站点的自动发现与监控。**

- 使用Web页面即可对监控目标增删改查，支持站点的分级分组查询管理。
- 支持对监控目标的批量删除与批量导入，数据实时同步到Consul。
- 提供了Blackbox的配置、Prometheus的配置以及Prometheus站点监控的告警规则。
- 设计了一个支持各分级分组字段展示的Blackbox_Exporter Grafana看板。

### 💫4. 高危漏洞采集与实时告警
- 增加了高危风险漏洞采集与实时告警通知功能。
- 功能开启即可采集最新30个漏洞列表。
- 每小时采集一次，发现新漏洞立即推送到群机器人。
- 支持企微、钉钉、飞书群机器人通知。

---

## 💾部署说明

#### ⚠️v1.3.0 起：从旧版本升级前必读
v1.3.0 把前后端整体升级到了新的技术栈（Vue 3、Flask 3、Python 3.14），**镜像需要重新构建，不能用旧镜像直接升级**。升级前请注意：

1. **必填配置不再有默认值。** 旧版本不配置也能启动（`admin_passwd` 默认是 `123456`，`consul_token` 是一个内置的固定值）；v1.3.0 起 `consul_token`、`consul_url`、`admin_passwd` 三项**必须显式配置**，缺少或仍是占位符时后端容器会启动失败并退出，`docker logs flask-consul` 里会说明缺哪一项。
2. **升级后需要重新登录一次**：登录凭证的格式变了（有效期仍是 8 小时），升级前已登录的浏览器会被送回登录页，用原来的账号密码登录即可。Consul 里的数据（云账号、同步任务、各类配置）格式没有变化，沿用原来的数据卷，升级后自动可用。
3. **只提供 x86_64（amd64）**：v1.3.0 不再提供 ARM64 的镜像与安装方式，ARM 机器上暂时请继续使用 v1.2.1。
4. **两种安装方式的版本可能不一致**，升级前先确认你用的是哪一种：
   - **从源码构建**（下面第一种方式，仓库根目录的 `docker-compose.yml`）：构建出来的就是当前代码的版本。
   - **拉取已发布的镜像**（下面第二、三种方式，即 `install/` 目录的脚本）：拉到的是维护者已发布的镜像，是否已有 v1.3.0 以 [Releases](https://github.com/starsliao/TenSunS/releases) 页面为准。

#### 🔨方式一：从源码构建并部署（仓库根目录的 docker-compose.yml）
适用于已经拿到这份代码、想直接在本机或服务器上跑起来的情况：用仓库里的 Dockerfile 构建前后端镜像，并带一个单节点 Consul。
```bash
git clone https://github.com/starsliao/TenSunS.git && cd TenSunS
cp .env.example .env          # 然后编辑 .env，填写 CONSUL_TOKEN 与 ADMIN_PASSWD
./deploy-init.sh              # 检查 .env，并生成 Consul 的配置文件
docker compose up -d --build  # 构建镜像并启动；访问 http://<IP>:1026
```
- 更新代码后重新部署：`git pull && docker compose up -d --build`
- 两个必填项的含义、随机密钥的生成方法、可选配置，都写在 [`.env.example`](.env.example) 里。
- 连接已有的 Consul、更换端口或镜像，见 [`docker-compose.yml`](docker-compose.yml) 里的注释。
- ⚠️这套服务与下面 `install/` 目录的安装脚本使用相同的容器名，两者**不要同时运行**。
#### ♨方式二：使用已发布的镜像（docker-compose 一键安装脚本）
拉取维护者已构建好的镜像启动，不需要在本机构建。**版本更新**只需在 `docker-compose.yaml` 所在目录执行 `docker-compose pull && docker-compose up -d`。
- [`install/docker-compose/all_install.sh`](https://github.com/starsliao/TenSunS/blob/main/install/docker-compose/all_install.sh)（**推荐**）:
  1. **前提**服务器需要先安装好**docker和docker-compose** (新版docker自带compose指令可以提供docker-compose的功能)
  2. **一键安装**：`curl -s https://starsl.cn/static/img/all_install.sh|sudo bash`
  3. 执行完成后注意检查输出是否有**异常信息**,如果有**iptables**相关的异常可能是docker引起的,可以重启docker(`systemctl restart docker`)后重试。
  4. 运行该脚本后会使用docker-compose启动TenSunS和Consul,安装路径是:/opt/tensuns
  5. 脚本运行完成后会有使用提示及自动生成登录密码,**打开浏览器立刻登录TenSunS,开始体验吧!**
  6. 编辑`docker-compose.yaml`的变量`admin_passwd`的值可以修改登录的密码,修改完成后必须执行`docker-compose up -d`使修改密码生效。

- [`install/docker-compose/consul_install_only.sh`](https://github.com/starsliao/TenSunS/blob/main/install/docker-compose/consul_install_only.sh) 独立的Consul安装脚本
- [`install/docker-compose/tensuns_install_only.sh`](https://github.com/starsliao/TenSunS/blob/main/install/docker-compose/tensuns_install_only.sh) 独立的TenSunS安装脚本（已经有Consul的用户可以使用这个脚本）
#### ♨方式三：基于K8S安装
- [`install/k8s/install.sh`](https://github.com/starsliao/TenSunS/blob/main/install/k8s/install.sh)：
  1. 运行后需要设置admin用户的密码。
  2. 脚本执行完成后**只会生成TenSunS的安装yaml文件和Consul的安装yaml文件**，不会做其它操作，需要执行`kubectl apply`命令来完成安装。
     >TenSunS是无状态的，有一个初始化容器检查consul连接是否成功，所以建议先安装Consul。Consul是StatefulSet，需要先配置好存储（volumeClaimTemplates），默认是华为云自动创建存储的配置例子，请自行参考修改。
  3. 完成安装后即可使用任意K8S节点IP+31026端口访问，调用的service是tensuns。
##### 注意
- 所有安装方式Consul的管理token会自动生成，可以在Consul的配置文件或TenSunS的docker-compose.yaml中查看。
- 已经部署Consul的用户可以在TenSunS的docker-compose.yaml或者K8S yaml文件的环境变量部分找到:`consul_token`,`consul_url`,并配置上你的Consul信息;环境变量`admin_passwd`是TenSunS登录admin账号的密码。
- 以上三个环境变量`consul_token`,`consul_url`,`admin_passwd`为**必填**：未设置、或仍是安装脚本里的占位符（`xxxxx-xxxxx-xxxxx`、`x.x.x.x`、`xxxxxxxx`）时，后端容器启动会直接退出并在日志里说明缺少哪一项（`docker logs flask-consul`可查看），不会再使用内置的默认值。
- 另有若干可选项（缓存时间、云API并发数、跨域白名单、审计日志、HTTP SD 的 token 等），含义见 `install/docker-compose/tensuns_install_only.sh` 生成的配置文件中的注释。
- **从源码构建的方式配置项略有不同**：必填的两项写在根目录的 `.env` 里（`CONSUL_TOKEN`、`ADMIN_PASSWD`），Consul 的地址不用配置（compose 里自带一个单节点 Consul）。各项含义见 [`.env.example`](.env.example)。
- **安装使用中遇到问题，以及问题排查，请参考：[FAQ](https://github.com/starsliao/TenSunS/blob/main/docs/FAQ.md)**
##### 🎉活动
- **登录后你可以在`系统设置`中来`自定义登录页`：[欢迎Show出你的登录页](https://github.com/starsliao/TenSunS/issues/75)。**
- **如果你觉得本项目还不错，[烦请在这里留下脚印](https://github.com/starsliao/TenSunS/issues/74)，简单登记下，也可以分享您的使用经验与实践，感谢支持！**

## 📌更新记录
完整的历史版本请看 [Releases](https://github.com/starsliao/TenSunS/releases)，或登录后在 Dashboard 页面查看。

### v1.3.0（2026/12/19）
- 🚩技术栈升级：前端迁移到 **Vue 3 + Vite + Element Plus**，后端升级到 **Flask 3 + Python 3.14**，改用 gunicorn 提供服务。
- 🚩新增 **Prometheus HTTP SD**（http_sd_configs）：Prometheus 无需直连 Consul，访问 TenSunS 的 `/api/sd/...` 接口即可自动发现监控目标。[使用说明](docs/Prometheus%20HTTP%20SD服务发现.md)
- 🚩新增从源码构建并部署的方式（仓库根目录的 `docker-compose.yml`）。
- 安全加固：必填配置不再有默认值；新增写接口审计日志、HTTP SD 接口令牌、跨域白名单；替换了存在漏洞的 xlsx 前端组件。
- 性能优化：Consul 读取与云监控指标接口增加缓存；阿里云 ES、华为云 Kafka 同步时逐个查询的请求改为并发。
- 自建主机 / MySQL / Redis / Kafka / ES 的管理页面合并为公共组件。
- 增加 AWS 部分区域（🙇Thank you [@danbus](https://github.com/danbus)）
- ⚠️从旧版本升级前请先看上面「部署说明」开头的 **v1.3.0 升级须知**。

### v1.2.1（2025/09/09）
- 支持腾讯云采集ECS标签；增加阿里云部分区域。

### v1.2.0（2025/01/13）
- 阿里云 RDS 改用新接口获取基础信息（🙇Thank you [@ZZYhho](https://github.com/ZZYhho)）；修复腾讯云部分版本 Redis、阿里云漏洞库同步失败的问题；增加阿里云/华为云部分区域。

## 🎨截图预览（[点击查看完整截图](https://github.com/starsliao/TenSunS/tree/main/screenshot#%E6%88%AA%E5%9B%BE)）

<details><summary>💥点击展开</summary>
  
### Consul Web Manager 界面
![](https://raw.githubusercontent.com/starsliao/TenSunS/main/screenshot/consul3.PNG)
### 多云ECS同步Consul界面
![](https://raw.githubusercontent.com/starsliao/TenSunS/main/screenshot/ecs1.PNG)
### 多云ECS同步JumpServer界面
![图片](https://user-images.githubusercontent.com/3349611/180870935-56e536d2-0b71-4803-b5f8-0839a241c79a.png)
### Node Exporter Dashboard 截图
![](https://raw.githubusercontent.com/starsliao/TenSunS/main/vue-consul/public/node1.png)
![](https://raw.githubusercontent.com/starsliao/TenSunS/main/vue-consul/public/node2.png)
### Blackbox Manager 界面
![](https://raw.githubusercontent.com/starsliao/TenSunS/main/screenshot/blackbox1.PNG)
### Blackbox Exporter Dashboard 截图
![](https://raw.githubusercontent.com/starsliao/TenSunS/main/vue-consul/public/blackbox.png)
### 高危漏洞采集与通知 界面
![](https://raw.githubusercontent.com/starsliao/TenSunS/main/screenshot/bug.png)
##### 钉钉告警通知
![图片](https://user-images.githubusercontent.com/3349611/173263960-4d69fff9-82fe-42a1-ba18-4c78775cf35e.png)

</details>

---
## 🥇最佳实践
- #### [TenSunS：实践与FAQ](https://github.com/starsliao/TenSunS/tree/main/docs)
- #### [应用场景1：如何优雅的基于Consul自动同步ECS主机监控](https://github.com/starsliao/TenSunS/blob/main/docs/ECS%E4%B8%BB%E6%9C%BA%E7%9B%91%E6%8E%A7.md)
- #### [应用场景2：如何优雅的使用Consul管理Blackbox站点监控](https://github.com/starsliao/TenSunS/blob/main/docs/blackbox%E7%AB%99%E7%82%B9%E7%9B%91%E6%8E%A7.md)
- #### [应用场景3：如何把云主机自动同步到JumpServer](https://github.com/starsliao/TenSunS/blob/main/docs/%E5%A6%82%E4%BD%95%E6%8A%8A%E4%B8%BB%E6%9C%BA%E8%87%AA%E5%8A%A8%E5%90%8C%E6%AD%A5%E5%88%B0JumpServer.md)
- #### [应用场景4：使用1个mysqld_exporter监控所有的MySQL实例](https://github.com/starsliao/TenSunS/blob/main/docs/%E5%A6%82%E4%BD%95%E4%BC%98%E9%9B%85%E7%9A%84%E4%BD%BF%E7%94%A8%E4%B8%80%E4%B8%AAmysqld_exporter%E7%9B%91%E6%8E%A7%E6%89%80%E6%9C%89%E7%9A%84MySQL%E5%AE%9E%E4%BE%8B.md)
- #### [应用场景5：使用1个redis_exporter监控所有的Redis实例](https://github.com/starsliao/TenSunS/blob/main/docs/%E4%BD%BF%E7%94%A8%E4%B8%80%E4%B8%AAredis_exporter%E7%9B%91%E6%8E%A7%E6%89%80%E6%9C%89%E7%9A%84Redis%E5%AE%9E%E4%BE%8B.md)
- #### [应用场景6：使用kafka_exporter监控云Kafka](https://github.com/starsliao/TenSunS/blob/main/docs/%E4%BD%BF%E7%94%A8kafka_exporter%E7%9B%91%E6%8E%A7%E4%BA%91Kafka.md)
- #### [应用场景7：使用elasticsearch_exporter监控云ES](https://github.com/starsliao/TenSunS/blob/main/docs/%E4%BD%BF%E7%94%A8elasticsearch_exporter%E7%9B%91%E6%8E%A7%E4%BA%91ES.md)
- #### [应用场景8：使用node_exporter监控云轻量服务器](https://github.com/starsliao/TenSunS/blob/main/docs/%E4%BD%BF%E7%94%A8node_exporter%E7%9B%91%E6%8E%A7%E4%BA%91%E8%BD%BB%E9%87%8F%E6%9C%8D%E5%8A%A1%E5%99%A8.md)
- #### [应用场景9：Prometheus HTTP SD 服务发现（http_sd_configs）](https://github.com/starsliao/TenSunS/blob/main/docs/Prometheus%20HTTP%20SD%E6%9C%8D%E5%8A%A1%E5%8F%91%E7%8E%B0.md)
- #### [本地开发与调试](https://github.com/starsliao/TenSunS/blob/main/docs/%E5%BC%80%E5%8F%91%E6%A8%A1%E5%BC%8F%E8%B0%83%E8%AF%95%E8%AF%B4%E6%98%8E.md)


## 💖特别鸣谢
### 赞赏与关注公众号【**云原生DevOps**】加入交流群（请备注：后羿），获取更多...

**如果看不到图片请点击该链接：[https://starsl.cn/static/img/thanks.png](https://starsl.cn/static/img/thanks.png)**
![](https://starsl.cn/static/img/thanks.png)

---

### 💰赞赏
##### 🥇榜一大哥：**@浩哥**
##### 🥈榜二大哥：**@南城阿宇** **@weibw** **@星星**
##### 🥉榜三大哥：**@新的奇迹** **@李宫俊** **@锋** **@小明SQLBOY** **@Swancavalier** **@烂泥**

---

### ✅提交代码
**[@Yvan](https://github.com/406226161) [@ZZYhho](https://github.com/ZZYhho)** [@dbdocker](https://github.com/dbdocker) [@anatsking](https://github.com/anatsking) [@ylighgh](https://github.com/ylighgh)

---

### 🎃提交bug与建议
@会飞的鱼 [@奈](https://github.com/Wp516781950) @Swancavalier [@Show_Lo](https://github.com/ShowXian) @郑不错 @init @weibw  @Martin [@dong9205](https://github.com/dong9205) @MiracleWong [@dissipator](https://github.com/dissipator) @烂泥 [@SkipperSky](https://github.com/klllmxx)

---

### 🏆开源推荐
[🌉Go-Ldap-Admin: 基于Go+Vue实现的openLDAP后台管理项目](https://github.com/eryajf/go-ldap-admin)

---

## 💖感谢伟大的[Flask](https://github.com/pallets/flask)、[VUE](https://github.com/vuejs/vue)、[vue-admin-template](https://github.com/PanJiaChen/vue-admin-template)



