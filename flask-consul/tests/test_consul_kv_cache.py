"""Consul KV 读取缓存的单元测试：命中、写后失效、返回值互不影响、错误不缓存。"""
import base64
import json
import os
import sys
import time
import types
import unittest
from unittest import mock

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import load_module  # noqa: E402

import requests  # noqa: E402

CONSUL = 'http://consul:8500/v1'


class FakeConsul:
    """用一个内存里的 dict 模拟 Consul 的 KV HTTP 接口，并统计请求次数。"""

    def __init__(self, data=None):
        self.data = dict(data or {})
        self.requests = []

    def get(self, url, **kwargs):
        self.requests.append(url)
        assert url.startswith(CONSUL + '/kv/'), url
        rest = url[len(CONSUL) + 4:]
        path, _, query = rest.partition('?')
        # 404：键完全不存在
        if not any(k == path or k.startswith(path + '/') for k in self.data):
            return self._resp(404, '')
        if 'keys' in query:
            # 与真实 Consul 一致：返回该前缀的下一级键名（相对路径）
            prefix_len = len(path) + 1
            keys = sorted({k[prefix_len:].split('/', 1)[0]
                           for k in self.data if k.startswith(path + '/')})
            return self._resp(200, json.dumps(keys))
        if 'recurse' in query:
            items = [{'Key': k, 'Value': base64.b64encode(json.dumps(v).encode()).decode()}
                     for k, v in self.data.items() if k == path or k.startswith(path + '/')]
            return self._resp(200, json.dumps(items))
        return self._resp(200, json.dumps(self.data[path]))

    def put(self, url, data=None, **kwargs):
        self.requests.append(url)
        path = url[len(CONSUL) + 4:]
        self.data[path] = json.loads(data)
        return self._resp(200, 'true')

    def delete(self, url, **kwargs):
        self.requests.append(url)
        rest = url[len(CONSUL) + 4:]
        path, _, query = rest.partition('?')
        if 'recurse' in query:
            for k in [k for k in self.data if k == path or k.startswith(path + '/')]:
                del self.data[k]
        else:
            self.data.pop(path, None)
        return self._resp(200, 'true')

    @staticmethod
    def _resp(status, text):
        return types.SimpleNamespace(status_code=status, text=text, encoding=None,
                                     json=lambda: json.loads(text) if text else None)


def load_kv(consul, ttl=5):
    """用打桩的 Consul 会话加载 units.consul_kv。"""
    config = types.SimpleNamespace(consul_token='t', consul_url=CONSUL, consul_kv_cache_ttl=ttl)
    kv, restore = load_module('units.consul_kv', config=config)
    # 用属性转发而不是直接绑定方法，这样测试里替换 consul.get 也能生效
    kv.get_session = lambda: types.SimpleNamespace(
        get=lambda url, **kw: consul.get(url, **kw),
        put=lambda url, **kw: consul.put(url, **kw),
        delete=lambda url, **kw: consul.delete(url, **kw),
    )
    return kv, restore


JOBS = {
    'ConsulManager/jobs/alicloud/prod/ecs/cn-hangzhou': {'id': 'a', 'minutes': 10},
    'ConsulManager/jobs/alicloud/prod/group': {'id': 'b', 'minutes': 60},
    'ConsulManager/record/jobs/x': {'count': 1},
}


class ConsulKVCacheTest(unittest.TestCase):
    def setUp(self):
        self.consul = FakeConsul(dict(JOBS))
        self.kv, restore = load_kv(self.consul, ttl=5)
        self.addCleanup(restore)

    def reads(self):
        return [r for r in self.consul.requests if '/kv/' in r and r not in ()]

    def test_repeated_reads_hit_cache(self):
        """5 秒内重复读取同一个键，只请求 Consul 一次。"""
        for _ in range(5):
            self.assertEqual(self.kv.get_keys_list('ConsulManager/jobs'),
                             ['alicloud'])
        self.assertEqual(len(self.consul.requests), 1, f'实际请求: {self.consul.requests}')
        for _ in range(5):
            self.assertEqual(self.kv.get_value('ConsulManager/record/jobs/x'), {'count': 1})
        self.assertEqual(len(self.consul.requests), 2)

    def test_results_are_independent_copies(self):
        """调用方修改返回值不会污染缓存（原代码有 upjob_dict['minutes'] = x 这类用法）。"""
        first = self.kv.get_kv_dict('ConsulManager/jobs')
        first['ConsulManager/jobs/alicloud/prod/group']['minutes'] = 999
        del first['ConsulManager/jobs/alicloud/prod/ecs/cn-hangzhou']
        second = self.kv.get_kv_dict('ConsulManager/jobs')
        self.assertEqual(second['ConsulManager/jobs/alicloud/prod/group']['minutes'], 60)
        self.assertIn('ConsulManager/jobs/alicloud/prod/ecs/cn-hangzhou', second)
        val = self.kv.get_value('ConsulManager/record/jobs/x')
        val['count'] = 'changed'
        self.assertEqual(self.kv.get_value('ConsulManager/record/jobs/x')['count'], 1)

    def test_put_invalidates_parent_queries(self):
        """写入子键后，用父路径做的 recurse / keys 查询也要立即看到新值。"""
        self.kv.get_kv_dict('ConsulManager/jobs')
        self.kv.get_keys_list('ConsulManager/jobs')
        self.assertEqual(len(self.consul.requests), 2)
        self.kv.put_kv('ConsulManager/jobs/tencent/x/ecs', {'id': 'c', 'minutes': 20})
        keys = self.kv.get_keys_list('ConsulManager/jobs')
        self.assertEqual(sorted(keys), ['alicloud', 'tencent'], '新增账号后任务列表应立即可见')
        jobs = self.kv.get_kv_dict('ConsulManager/jobs')
        self.assertIn('ConsulManager/jobs/tencent/x/ecs', jobs)
        self.assertIn(f'{CONSUL}/kv/ConsulManager/jobs?keys', self.consul.requests[2:], '失效后应重新请求 Consul')

    def test_delete_invalidates(self):
        self.kv.get_keys_list('ConsulManager/jobs')
        self.kv.del_key('ConsulManager/jobs/alicloud/prod/group')
        jobs = self.kv.get_kv_dict('ConsulManager/jobs')
        self.assertNotIn('ConsulManager/jobs/alicloud/prod/group', jobs)
        self.assertEqual(self.kv.get_keys_list('ConsulManager/jobs'), ['alicloud'], 'ecs 还在，alicloud 这一级仍存在')
        self.kv.del_key('ConsulManager/jobs/alicloud/prod/ecs/cn-hangzhou')
        self.kv.get_keys_list('ConsulManager/jobs')
        self.kv.del_key_all('ConsulManager/jobs/')
        self.assertEqual(self.kv.get_keys_list('ConsulManager/jobs'), [], '全部删除后应为空')

    def test_unrelated_writes_do_not_flush(self):
        """写入别的路径不应清掉任务列表的缓存。"""
        self.kv.get_keys_list('ConsulManager/jobs')
        self.kv.put_kv('ConsulManager/exp/config', {'switch': True})
        self.kv.get_keys_list('ConsulManager/jobs')
        self.assertEqual(len(self.consul.requests), 2, '任务列表的缓存应保留')

    def test_missing_key_cached_briefly_then_visible(self):
        """不存在的键按空处理，短暂缓存；键被创建后很快能读到。"""
        self.assertEqual(self.kv.get_value('ConsulManager/nope'), {})
        self.assertEqual(self.kv.get_value('ConsulManager/nope'), {})
        self.assertEqual(len(self.consul.requests), 1)
        self.kv.put_kv('ConsulManager/nope', {'a': 1})
        self.assertEqual(self.kv.get_value('ConsulManager/nope'), {'a': 1})

    def test_consul_errors_are_not_cached(self):
        """Consul 返回 5xx / 连接失败时按空处理，但不缓存，下次会重试。"""
        good = self.consul.get

        def flaky(url, **kwargs):
            if getattr(flaky, 'down', False):
                raise requests.ConnectionError('consul down')
            return good(url, **kwargs)

        self.consul.get = flaky
        flaky.down = True
        self.assertEqual(self.kv.get_keys_list('ConsulManager/jobs'), [])
        self.assertEqual(self.kv.get_value('ConsulManager/record/jobs/x'), {})
        flaky.down = False
        self.assertEqual(self.kv.get_keys_list('ConsulManager/jobs'), ['alicloud'], '恢复后应立即读到数据')

    def test_cache_can_be_disabled(self):
        kv, _r = load_kv(self.consul, ttl=0)
        self.addCleanup(_r)
        kv.get_keys_list('ConsulManager/jobs')
        kv.get_keys_list('ConsulManager/jobs')
        self.assertEqual(len(self.consul.requests), 2, 'ttl=0 时每次都直接请求 Consul')

    def test_expires_after_ttl(self):
        kv, _r = load_kv(self.consul, ttl=0.05)
        self.addCleanup(_r)
        kv.get_keys_list('ConsulManager/jobs')
        kv.put_kv('ConsulManager/jobs/tencent/y/group', {'id': 'd'})
        kv._invalidate('ConsulManager/jobs')      # 只清缓存、不重放写操作，模拟外部变更
        kv._kv_cache.invalidate()                 # 确保从空缓存开始计时
        kv.get_keys_list('ConsulManager/jobs')
        self.consul.data['ConsulManager/jobs/aws/z/group'] = {'id': 'e'}   # 外部直接改 Consul
        self.assertEqual(kv.get_keys_list('ConsulManager/jobs'), ['alicloud', 'tencent'], 'ttl 内读到缓存')
        time.sleep(0.08)
        self.assertEqual(kv.get_keys_list('ConsulManager/jobs'), ['alicloud', 'aws', 'tencent'], '过期后读到新值')


if __name__ == '__main__':
    unittest.main()
