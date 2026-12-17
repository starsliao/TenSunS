"""Prometheus 指标接口：把云厂商的监控数据转换成 Prometheus 文本格式。

每个接口每次被访问都会实时调用云厂商的监控 API。多个 Prometheus、或者 TenSunS 多副本部署时，
同一段数据会被重复请求，既慢又容易触发云 API 的限流，所以这里对结果做了短时间缓存
（过期时间由环境变量 metrics_cache_ttl 控制，默认 30 秒，设为 0 关闭）。

缓存时间不宜设得太长：指标自带云厂商返回的时间戳，Prometheus 会拒绝过旧的样本。
"""
from flask import Blueprint, Response
from flask_restful import Resource, Api
from config import metrics_cache_ttl
from units import token_auth, consul_kv
from units.prom import mysql_huawei, mysql_ali, mysql_tencent, redis_huawei, redis_ali, redis_tencent
from units.ttl_cache import TTLCache

blueprint = Blueprint('cloud_metrics', __name__)
api = Api(blueprint)

# 下游（云监控 API）偶发失败时继续提供上一份数据，比让 Prometheus 的抓取失败更稳妥
_metrics_cache = TTLCache(default_ttl=metrics_cache_ttl, stale_while_error=True)

EXPORTERS = {
    'mysql': {'huaweicloud': mysql_huawei, 'alicloud': mysql_ali, 'tencent_cloud': mysql_tencent},
    'redis': {'huaweicloud': redis_huawei, 'alicloud': redis_ali, 'tencent_cloud': redis_tencent},
}


def render_metrics(kind, vendor, account, region):
    """返回 Prometheus 文本格式的指标；不支持的云厂商返回 404。

    （迁移前遇到不支持的云厂商会因为变量未定义而抛异常、返回 500，这里改为明确的 404。）
    """
    module = EXPORTERS[kind].get(vendor)
    if module is None:
        return Response(f'unsupported vendor: {vendor}\n', status=404, mimetype='text/plain')
    key = (kind, vendor, account, region)
    # 缓存最终输出的文本，而不是指标列表，避免调用方修改到缓存里的对象
    text = _metrics_cache.get(key, lambda: '\n'.join(module.exporter(vendor, account, region)))
    return Response(text.encode('utf-8'), mimetype='text/plain')


class RdsExporter(Resource):
    def get(self, vendor, account, region):
        return render_metrics('mysql', vendor, account, region)


class RedisExporter(Resource):
    def get(self, vendor, account, region):
        return render_metrics('redis', vendor, account, region)


api.add_resource(RdsExporter, '/api/cloud_mysql_metrics/<vendor>/<account>/<region>')
api.add_resource(RedisExporter, '/api/cloud_redis_metrics/<vendor>/<account>/<region>')
