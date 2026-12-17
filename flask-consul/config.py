import os
import re


def _env(name, default=''):
    """读取环境变量；未设置或为空串时返回 default。"""
    value = os.environ.get(name)
    return value if value else default


def _env_url(name, default=''):
    """读取一个地址形式的环境变量，并做归一化：去掉首尾空白与末尾的斜杠。

    Consul 的 HTTP API 地址在代码里是以 f'{consul_url}/kv/...' 的方式拼接的。
    如果地址末尾带着斜杠（例如 http://consul:8500/v1/），会拼出 //v1//kv/ 这样的路径，
    Consul 会用 301 重定向到规范路径，而 PUT / DELETE 请求被重定向时会被改成 GET，
    结果是写入「看起来成功」却没有真正保存。所以在读取时就把末尾的斜杠去掉。
    """
    return _env(name, default).strip().rstrip('/')


# ── 必填配置（以下三项没有默认值，未配置时程序启动会失败并给出提示）──────────────
# 出于安全考虑，这里不再内置任何默认的 token / 地址 / 密码，请通过环境变量设置：
#   consul_token   Consul 的 ACL token（需要读写 KV 与注册服务的权限）
#   consul_url     Consul 的 HTTP API 地址，必须以 /v1 结尾，例如 http://consul:8500/v1
#   admin_passwd   登录本平台 admin 用户的密码，不能为空
consul_token = _env('consul_token')
# 归一化后的地址（去空白、去末尾斜杠），后面校验与实际使用的都是这个值
consul_url = _env_url('consul_url')
admin_passwd = _env('admin_passwd')

# ── 可选配置 ──────────────────────────────────────────────────────────────────
# 日志级别：DEBUG / INFO / WARNING / ERROR
log_level = _env('log_level', 'INFO').upper()

# Prometheus HTTP SD：可选的静态 Bearer token（为空则不鉴权），以及快照刷新间隔（秒，最小 5）
sd_token = _env('sd_token')
try:
    sd_refresh_interval = max(int(_env('sd_refresh_interval', '30') or 30), 5)
except ValueError:
    sd_refresh_interval = 30

# CORS 跨域：逗号分隔的来源白名单，例如 https://ops.example.com。为空则不启用跨域。
cors_origins = [origin.strip() for origin in _env('cors_origins').split(',') if origin.strip()]

# 写接口审计日志：记录 POST/PUT/DELETE/PATCH 请求（方法、路径、来源 IP），不记录请求体与 token
audit_log = _env('audit_log', 'true').lower() in ('1', 'true', 'yes', 'on')

# 定时任务锁文件：确保多 worker 时只有一个进程运行 APScheduler
scheduler_lock_file = _env('scheduler_lock_file', '/tmp/tensuns_scheduler.lock')


def _positive_seconds(name, default, minimum=0, maximum=86400):
    """读取以秒为单位的配置，限制在 (0, maximum] 内；0 表示关闭，非法值回退到默认值。

    必须排除 inf / nan 并设置上限：缓存时间如果是 inf，缓存就永不过期——
    - 指标接口返回的数据带有云厂商的时间戳，Prometheus 会丢弃过旧的样本，缓存太久等于接口白跑；
    - Consul 读取缓存依赖「写入后失效」，但别的进程或副本的写入不会让本进程的缓存失效。
    """
    try:
        value = float(_env(name, str(default)) or default)
    except ValueError:
        return default
    if value != value or value in (float('inf'), float('-inf')):  # NaN 或 ±inf
        return default
    if value < minimum:
        return default
    return min(value, maximum)


# Consul KV 读取缓存的过期时间（秒）。
# 任务列表、资源列表等页面每次请求都会读取 Consul 里的同一批键，短时间缓存可以减少重复请求；
# 写入后会立即失效，所以新值最迟在下一次请求时可见。设为 0 关闭缓存。
consul_kv_cache_ttl = _positive_seconds('consul_kv_cache_ttl', 5)

# Prometheus 指标接口（/api/cloud_mysql_metrics、/api/cloud_redis_metrics）的结果缓存时间（秒）。
# 这些接口每次被访问都会实时调用云厂商的监控 API，多个 Prometheus 或多副本重复抓取时会
# 反复请求云 API（容易触发限流）。指标自带时间戳，Prometheus 会拒绝过旧的样本，所以不宜设得太长。
# 设为 0 关闭缓存。上限 300 秒：指标里的时间戳来自云厂商，Prometheus 会丢弃过旧的样本。
metrics_cache_ttl = _positive_seconds('metrics_cache_ttl', 30, maximum=300)


def _bounded_int(name, default, minimum, maximum):
    """读取一个整数配置并限制在 [minimum, maximum] 内；非法值回退到默认值。"""
    try:
        value = int(_env(name, str(default)) or default)
    except ValueError:
        return default
    return min(max(value, minimum), maximum)


# 同步云资源时，逐个查询实例详情（如阿里云 ES 的 DescribeInstance、华为云 Kafka 的
# ListInstanceTopics）的并发数。并发可以明显加快同步速度，但过大容易触发云厂商 API 的限流；
# 实际并发数不会超过待查询的实例数。取值范围 1~32，设为 1 即串行。
cloud_api_concurrency = _bounded_int('cloud_api_concurrency', 8, 1, 32)


def check_required_config():
    """校验必填配置，返回错误信息列表；为空表示配置正确。"""
    errors = []
    if not consul_token:
        errors.append('未配置 consul_token（Consul 的 ACL token）')
    elif _is_placeholder(consul_token):
        errors.append('consul_token 还是安装脚本里的占位符，请改成真实的 Consul token')
    if not consul_url:
        errors.append('未配置 consul_url（Consul 的 HTTP API 地址）')
    elif not consul_url.lower().startswith(('http://', 'https://')):
        errors.append('consul_url 必须以 http:// 或 https:// 开头')
    elif not consul_url.rstrip('/').endswith('/v1'):
        errors.append('consul_url 必须以 /v1 结尾，例如 http://consul:8500/v1')
    elif _is_placeholder_url(consul_url):
        errors.append('consul_url 还是安装脚本里的占位符（x.x.x.x），请改成 Consul 的真实地址')
    if not admin_passwd:
        errors.append('未配置 admin_passwd（admin 用户的登录密码）')
    elif _is_placeholder(admin_passwd):
        errors.append('admin_passwd 还是安装脚本里的占位符，请设置一个自己的密码')
    return errors


def _is_placeholder(value):
    """判断是否是安装脚本模板里的占位符（如 xxxxxxxx、xxxxx-xxxxx-xxxxx），避免带着占位符「成功」启动。

    只把「除分隔符外全是 x、且 x 的个数不少于 8 个」的值当作占位符——
    安装脚本里的占位符都满足这个特征；而真实密码即使含有 x，也不会是 8 个以上的纯 x，
    这样不会把像 Xx123 这样的真实密码误判成占位符。
    """
    letters = re.sub(r'[^a-z]', '', value.lower())
    return len(letters) >= 8 and set(letters) == {'x'}


def _is_placeholder_url(url):
    """判断地址的主机名是否还是占位符（x.x.x.x / 10.x.x.x 之类，至少有一段是 x）。"""
    from urllib.parse import urlparse
    host = urlparse(url).hostname or ''
    if not host:
        return False
    segments = host.split('.')
    return 'x' in segments and all(seg == 'x' or seg.isdigit() for seg in segments)


# 本模块是所有模块的第一站（units/consul_kv 等 import 时就会连接 Consul），
# 所以在这里立即校验：配置缺失时给出清晰提示，而不是在后面报难懂的连接错误。
_config_errors = check_required_config()
if _config_errors:
    raise RuntimeError(
        'TenSunS 启动失败，必填配置缺失或格式错误：\n  - '
        + '\n  - '.join(_config_errors)
        + '\n请通过环境变量设置后再启动（docker-compose 的 environment 或 k8s 的 env）。'
    )


vendors = {'alicloud': '阿里云','tencent_cloud': '腾讯云','huaweicloud': '华为云', 'awscloud': 'AWS云'}
# https://aws.amazon.com/cn/about-aws/global-infrastructure/regional-product-services
regions = {
    "awscloud": {
        "none": "无",
        "us-east-1": "美国东部（弗吉尼亚州北部）",
        "us-east-2": "美国东部（俄亥俄州）",
        "us-west-1": "美国西部（北加利福尼亚）",
        "us-west-2": "美国西部（俄勒冈州）",
        "af-south-1": "非洲（开普敦）",
        "ap-east-1": "亚太地区（香港）",
        "ap-south-1": "亚太地区（孟买）",
        "ap-south-2": "亚太地区（海得拉巴）",
        "ap-southeast-1": "亚太地区（新加坡）",
        "ap-southeast-2": "亚太地区（悉尼）",
        "ap-southeast-3": "亚太地区（雅加达）",
        "ap-southeast-4": "亚太地区（墨尔本）",
        "ap-northeast-1": "亚太地区（东京）",
        "ap-northeast-2": "亚太地区（首尔）",
        "ap-northeast-3": "亚太地区（大阪）",
        "ca-central-1": "加拿大（中央）",
        "ca-west-1": "加拿大（卡尔加里）",
        "eu-central-1": "欧洲（法兰克福）",
        "eu-central-2": "欧洲（苏黎世）",
        "eu-west-1": "欧洲（爱尔兰）",
        "eu-west-2": "欧洲（伦敦）",
        "eu-west-3": "欧洲（巴黎）",
        "eu-south-1": "欧洲（米兰）",
        "eu-south-2": "欧洲（马德里）",
        "eu-north-1": "欧洲（斯德哥尔摩）",
        "me-south-1": "中东（巴林）",
        "me-central-1": "中东（阿联酋）",
        "sa-east-1": "南美洲（圣保罗）",
        "il-central-1": "以色列（特拉维夫）",
    },
    "huaweicloud": {
        "none": "无",
        "cn-north-219": "华北-北京金融二",
        "cn-east-3": "华东-上海一",
        "cn-east-2": "华东-上海二",
        "cn-south-1": "华南-广州",
        "cn-north-1": "华北-北京一",
        "cn-north-4": "华北-北京四",
        "cn-southwest-2": "西南-贵阳一",
        "ap-southeast-1": "中国-香港",
        "ap-southeast-3": "新加坡",
    },
    "alicloud": {
        "none": "无",
        "cn-qingdao": "华北1(青岛)",
        "cn-beijing": "华北2(北京)",
        "cn-zhangjiakou": "华北3(张家口)",
        "cn-huhehaote": "华北5(呼和浩特)",
        "cn-wulanchabu": "华北6(乌兰察布)",
        "cn-hangzhou": "华东1(杭州)",
        "cn-shanghai": "华东2(上海)",
        "cn-shenzhen": "华南1(深圳)",
        "cn-heyuan": "华南2(河源)",
        "cn-guangzhou": "华南3(广州)",
        "cn-chengdu": "西南1(成都)",
        "cn-hongkong": "中国(香港)",
        "cn-nanjing": "华东5(南京-本地地域)",
        "us-east-1": "美国东部1(弗吉尼亚)",
        "us-west-1": "美国(硅谷)",
        "eu-west-1": "英国(伦敦)",
        "eu-central-1": "德国(法兰克福)",
        "ap-southeast-1": "新加坡",
        "ap-northeast-1": "日本(东京)",
        "ap-south-1": "印度(孟买)",
        "ap-southeast-5": "印度尼西亚(雅加达)",
        "ap-southeast-7": "泰国(曼谷)",
        "na-south-1": "墨西哥"
    },
    "tencent_cloud": {
        "none": "无",
        "ap-nanjing": "华东地区(南京)",
        "ap-shanghai": "华东地区(上海)",
        "ap-guangzhou": "华南地区(广州)",
        "ap-beijing": "华北地区(北京)",
        "ap-tianjin": "华北地区(天津)",
        "ap-chengdu": "西南地区(成都)",
        "ap-chongqing": "西南地区(重庆)",
        "ap-hongkong": "港澳台地区(中国香港)",
        "ap-tokyo": "亚太东北(东京)",
        "ap-seoul": "亚太东北(首尔)",
        "ap-singapore": "亚太东南(新加坡)",
        "ap-mumbai": "亚太南部(孟买)",
        "na-ashburn": "美国东部(弗吉尼亚)",
        "na-siliconvalley": "美国西部(硅谷)",
        "eu-frankfurt": "欧洲地区(法兰克福)",
    },
}
