"""Prometheus 指标接口的测试：结果缓存、下游失败时回退旧值、不支持的云厂商返回 404。"""
import os
import sys
import time
import types
import unittest
from unittest import mock

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests  # noqa: E402
from helpers import load_module  # noqa: E402


def load_metrics(ttl):
    """加载 views/prom/cloud_metrics.py，并把它依赖的模块全部打桩。

    :param ttl: metrics_cache_ttl 的取值
    :return: (被测模块, 云端对象, 恢复函数)
             云端对象 cloud 可用来观察和操纵云 API 的行为：
               cloud.calls           云 API 的调用记录（模块名列表）
               cloud.fail_next(name) 让指定模块的下一次调用失败（模拟云 API 偶发故障）
    """
    cloud = types.SimpleNamespace(calls=[], pending={})
    stubs = {}
    # units.prom 是没有 __init__.py 的命名空间包；导入真实的它会牵出各云厂商 SDK，
    # 这里用一个普通模块对象代替它，并挂上 6 个云厂商模块的桩。
    prom_pkg = types.ModuleType('units.prom')
    prom_pkg.__path__ = []
    # 模块名是项目里的缩写，不是「类型_云厂商」的全拼：
    # huaweicloud -> huawei，alicloud -> ali，tencent_cloud -> tencent
    short = {'huaweicloud': 'huawei', 'alicloud': 'ali', 'tencent_cloud': 'tencent'}
    for kind in ('mysql', 'redis'):
        for vendor, alias in short.items():
            name = f'{kind}_{alias}'
            stub = types.ModuleType(f'units.prom.{name}')
            stub.exporter = lambda v, a, r, _n=name: cloud_exporter(_n, cloud)
            setattr(prom_pkg, name, stub)
            stubs[f'units.prom.{name}'] = stub
    cloud.fail_next = lambda name: cloud.pending.update({name: cloud.pending.get(name, 0) + 1})

    # 不鉴权：真实的 token_auth 在导入时会读取 Consul 里的密钥
    fake_auth = types.ModuleType('units.token_auth')
    fake_auth.auth = types.SimpleNamespace(login_required=lambda fn: fn)
    stubs['units.token_auth'] = fake_auth
    stubs['units.prom'] = prom_pkg
    config = types.SimpleNamespace(metrics_cache_ttl=ttl, vendors={}, regions={})

    module, restore = load_module(
        'views.prom.cloud_metrics', config=config, extra_stubs=stubs)
    return module, cloud, restore


def cloud_exporter(name, cloud):
    """模拟云厂商的监控 API：返回一段指标；如果被安排了失败则抛出连接异常。"""
    cloud.calls.append(name)
    if cloud.pending.get(name, 0) > 0:
        cloud.pending[name] -= 1
        raise requests.ConnectionError(f'{name} cloud api down')
    # 指标里的时间戳跟着调用次数变，便于区分「新数据」和「缓存的旧数据」
    return [f'# TYPE {name}_cpu gauge', f'{name}_cpu{{iid="i-1"}} 12.5 {1700000000000 + len(cloud.calls)}']


class CloudMetricsCacheTest(unittest.TestCase):
    def setUp(self):
        # 直接调用资源类的方法，绕开 Flask 的测试客户端（它会把异常转成 500 响应）
        self.restores = []

    def load(self, ttl):
        module, cloud, restore = load_metrics(ttl)
        self.addCleanup(restore)
        return module, cloud

    def scrape(self, module, path):
        """像 Prometheus 一样抓取一次指标接口，返回 (状态码, 响应文本)。"""
        # 路径形如 /api/cloud_redis_metrics/<vendor>/<account>/<region>
        _, _, endpoint, vendor, account, region = path.split('/')
        resource = module.RdsExporter() if endpoint == 'cloud_mysql_metrics' else module.RedisExporter()
        return resource.get(vendor, account, region)

    def test_repeated_scrapes_hit_cache(self):
        """缓存有效期内，Prometheus 多次抓取同一个接口只调用一次云 API。"""
        module, cloud = self.load(ttl=30)
        for _ in range(5):
            res = self.scrape(module, '/api/cloud_mysql_metrics/alicloud/prod/cn-hangzhou')
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.mimetype, 'text/plain')
        self.assertEqual(cloud.calls, ['mysql_ali'], f'云 API 应只调用一次，实际: {cloud.calls}')
        self.assertIn('# TYPE mysql_ali_cpu gauge', res.get_data(as_text=True))

    def test_different_targets_are_cached_separately(self):
        """不同云厂商 / 账号 / 区域 / 指标类型各自缓存，互不串数据。"""
        module, cloud = self.load(ttl=30)
        self.scrape(module, '/api/cloud_mysql_metrics/alicloud/prod/cn-hangzhou')
        self.scrape(module, '/api/cloud_mysql_metrics/tencent_cloud/prod/ap-shanghai')
        self.scrape(module, '/api/cloud_redis_metrics/alicloud/prod/cn-hangzhou')
        self.scrape(module, '/api/cloud_mysql_metrics/alicloud/other/cn-hangzhou')
        self.assertEqual(sorted(cloud.calls), ['mysql_ali', 'mysql_ali', 'mysql_tencent', 'redis_ali'])
        body = self.scrape(module, '/api/cloud_redis_metrics/alicloud/prod/cn-hangzhou').get_data(as_text=True)
        self.assertIn('redis_ali_cpu', body)
        self.assertNotIn('mysql_ali_cpu', body)

    def test_upstream_failure_serves_stale_data(self):
        """云 API 偶发失败时，继续返回上一份成功的指标，而不是让抓取失败。"""
        module, cloud = self.load(ttl=0.01)
        url = '/api/cloud_redis_metrics/alicloud/prod/cn-hangzhou'
        first = self.scrape(module, url)
        self.assertEqual(first.status_code, 200)
        time.sleep(0.03)            # 缓存过期，下一次抓取会重新调用云 API
        cloud.fail_next('redis_ali')  # 而这一次云 API 出故障
        again = self.scrape(module, url)
        self.assertEqual(again.status_code, 200, '下游失败时应返回旧数据')
        self.assertEqual(again.get_data(), first.get_data(), '应与上一份成功的数据完全相同')
        self.assertEqual(len(cloud.calls), 2, '失败的那次确实调用了云 API')
        time.sleep(0.03)            # 再过期一次，这次云 API 恢复
        recovered = self.scrape(module, url)
        self.assertEqual(recovered.status_code, 200)
        self.assertNotEqual(recovered.get_data(), first.get_data(), '恢复后应返回新数据')

    def test_failure_without_cached_data_raises(self):
        """从未成功过且云 API 失败：异常向上传递（对 Prometheus 表现为 5xx），不返回空指标。"""
        module, cloud = self.load(ttl=30)
        cloud.fail_next('mysql_huawei')
        with self.assertRaises(requests.ConnectionError):
            self.scrape(module, '/api/cloud_mysql_metrics/huaweicloud/prod/cn-north-4')
        # 失败的结果没有被缓存：下一次调用会重新请求云 API 并成功
        res = self.scrape(module, '/api/cloud_mysql_metrics/huaweicloud/prod/cn-north-4')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(cloud.calls, ['mysql_huawei', 'mysql_huawei'])

    def test_unsupported_vendor_returns_404(self):
        """不支持的云厂商返回 404，不会调用任何云 API。"""
        module, cloud = self.load(ttl=30)
        res = self.scrape(module, '/api/cloud_mysql_metrics/awscloud/prod/us-east-1')
        self.assertEqual(res.status_code, 404)
        self.assertEqual(cloud.calls, [])

    def test_cache_disabled(self):
        """metrics_cache_ttl=0 时关闭缓存，每次抓取都实时调用云 API。"""
        module, cloud = self.load(ttl=0)
        for _ in range(3):
            self.scrape(module, '/api/cloud_redis_metrics/tencent_cloud/prod/ap-guangzhou')
        self.assertEqual(cloud.calls, ['redis_tencent'] * 3)


if __name__ == '__main__':
    unittest.main()
