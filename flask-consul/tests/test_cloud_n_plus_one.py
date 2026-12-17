"""验证云 API 的 N+1 调用改为有限并发之后，行为与迁移前完全一致。

做法：用同一份模拟的云 API 响应，分别运行「迁移前（串行）」和「现在（并发）」两个版本，
比较它们最终交给 sync_xxx.w2consul() 的数据是否逐项相同，以及云 API 的调用次数是否一致。

本机没有云凭据，也连不上云 API：所有请求都在 SDK 的网络出口被打桩，不会有任何请求发出去。
"""
import base64
import importlib
import json
import os
import subprocess
import sys
import threading
import time
import types
import unittest
from unittest import mock

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import CLOUD_SDK_PACKAGES, load_module, sdk_stubs  # noqa: E402

MIGRATION_BASE = '211413c'   # 迁移前的基线提交


def load_cloud_module(relative_path, *, consul_data, sync_module, extra_stubs=None, ttl=5):
    """加载 units/cloud 下的一个云厂商模块，并把 Consul、sync 模块打桩。

    :param consul_data: {KV 路径: 值}，作为 Consul 里的数据
    :param sync_module: sync_xxx 模块的桩（记录 w2consul 收到的数据）
    """
    calls = {'get_value': [], 'put_kv': []}
    fake_kv = types.ModuleType('units.consul_kv')

    def get_value(path):
        calls['get_value'].append(path)
        value = consul_data.get(path)
        return json.loads(json.dumps(value)) if value is not None else {}

    fake_kv.get_value = get_value
    fake_kv.put_kv = lambda path, value: calls['put_kv'].append((path, json.loads(json.dumps(value))))
    fake_kv.get_aksk = lambda cloud, account: ('test-ak', 'test-sk')
    fake_config = types.SimpleNamespace(
        consul_token='t', consul_url='http://consul:8500/v1', consul_kv_cache_ttl=ttl,
        vendors={'alicloud': '阿里云', 'huaweicloud': '华为云', 'tencent_cloud': '腾讯云', 'awscloud': 'AWS云'},
        regions={'alicloud': {'cn-hangzhou': '华东1(杭州)'}, 'huaweicloud': {'cn-north-4': '华北-北京四'}},
        cloud_api_concurrency=8)
    # 被测模块在顶层 import 了整套云厂商 SDK；测试里不会真正调用它们，统一替换成桩，
    # 这样测试不依赖 SDK 是否安装，也不会有任何请求发到云端
    stubs, restore_sdks = sdk_stubs(CLOUD_SDK_PACKAGES)
    self_restore = restore_sdks
    stubs.update(extra_stubs or {})
    for name in ('sync_ecs', 'sync_rds', 'sync_redis', 'sync_kafka', 'sync_es', 'sync_lightserver'):
        stub = types.ModuleType(f'units.cloud.{name}')
        stub.w2consul = (lambda v, a, r, d, _s=sync_module: _s.w2consul(v, a, r, d)) if name == sync_module.__name__.split('.')[-1] else (lambda *a, **k: (0, 0))
        stubs[f'units.cloud.{name}'] = stub
    stubs['units.cloud.notify'] = types.ModuleType('units.cloud.notify')
    module, restore = load_module(
        f'units.cloud.{relative_path}', config=fake_config, consul=fake_kv, extra_stubs=stubs)

    def restore_all():
        restore()
        self_restore()

    return module, calls, restore_all


def load_old_cloud_module(relative_path, **kw):
    """从迁移前的提交里取出同一个模块的源码并加载（其余依赖同样打桩）。"""
    source = subprocess.run(
        ['git', '-C', BASE_DIR, 'show', f'{MIGRATION_BASE}:flask-consul/units/cloud/{relative_path}.py'],
        capture_output=True, check=True).stdout.decode('utf-8')
    sync_module = kw['sync_module']
    name = f'units.cloud._old_{relative_path}'
    old = types.ModuleType(name)
    old.__file__ = os.path.join(BASE_DIR, 'units', 'cloud', relative_path + '.py')
    exec(compile(source, old.__file__, 'exec'), old.__dict__)
    # 旧模块通过 `from units.cloud import sync_xxx` 拿到的是包对象上的属性；
    # 这些在 load_cloud_module 里已经替换成桩，这里只需让它重新绑定一次
    return old


class FakeCloud:
    """模拟云厂商的 API：记录每次调用，按实例返回预设结果，可让指定实例失败或变慢。"""

    def __init__(self, responses, failures=(), slow=(), delay=0.0):
        self.responses = responses      # {实例 id: 详情}
        self.failures = set(failures)   # 这些实例的详情查询抛出异常
        self.slow = set(slow)           # 这些实例的详情查询延迟返回
        self.delay = delay
        self.lock = threading.Lock()
        self.detail_calls = []          # (实例 id, 时间戳)
        self.active = 0
        self.max_active = 0


def record_detail(cloud, iid, lookup=True):
    """记录一次逐实例的 API 调用（用于统计调用次数与并发峰值）。

    :param lookup: 是否从 cloud.responses 取这个实例的数据并返回；为 False 时只做记录。
    """
    with cloud.lock:
        cloud.active += 1
        cloud.max_active = max(cloud.max_active, cloud.active)
        cloud.detail_calls.append((iid, time.monotonic()))
    try:
        if iid in cloud.slow:
            time.sleep(cloud.delay)
        if iid in cloud.failures:
            raise RuntimeError(f'simulated failure for {iid}')
        return json.loads(json.dumps(cloud.responses[iid])) if lookup else None
    finally:
        with cloud.lock:
            cloud.active -= 1


class Obj:
    """把字典递归转成可以用属性访问的对象，模拟 SDK 返回的模型对象。"""

    def __init__(self, data):
        for key, value in (data or {}).items():
            setattr(self, key, Obj(value) if isinstance(value, dict) else value)


def make_logger(errors):
    """记录被测模块打出的错误日志。模块把异常吞掉后只写日志，测试需要能看到。"""

    def error(*args, **kwargs):
        # 只保留错误消息本身（第一行），不含堆栈：新旧版本的堆栈指向不同的文件与行号，没有可比性
        errors.append(' '.join(str(a) for a in args).splitlines()[0] if args else '')

    return types.SimpleNamespace(
        info=lambda *a, **k: None, error=error, warning=error, debug=lambda *a, **k: None)


def b64(value):
    return base64.b64encode(json.dumps(value).encode()).decode()


ES_INSTANCES = [
    {'instance_id': 'es-cn-aaa', 'description': 'from-list-aaa', 'status': 'active', 'node_amount': 3},
    {'instance_id': 'es-cn-bbb', 'description': None, 'status': 'activating', 'node_amount': 1},
    {'instance_id': 'es-cn-ccc', 'description': 'from-list-ccc', 'status': 'active', 'node_amount': 2},
    # 列表里没有 instance_id 的条目应被跳过
    {'description': 'no-id'},
    {'instance_id': 'es-cn-ddd', 'description': 'from-list-ddd', 'status': 'active', 'node_amount': 5},
]
ES_DETAILS = {
    'es-cn-aaa': {'description': 'from-detail-aaa', 'es_version': '7.10.0', 'status': 'active',
                  'payment_type': 'postpaid', 'domain': 'es-cn-aaa.elasticsearch.aliyuncs.com', 'port': 9200,
                  # spec_info 的真实格式形如 "4C16G"（被测代码用正则 (\d+)\s*C、(\d+)\s*G 提取）
                  'node_spec': {'spec': 'elasticsearch.sn2ne.xlarge', 'disk': 100,
                                'spec_info': '4C16G'},
                  'network_config': {'vpc_id': 'vpc-aaa', 'vswitch_id': 'vsw-aaa'}, 'zone_count': 2,
                  'instance_category': 'x-pack', 'kibana_domain': 'kibana-aaa.aliyuncs.com'},
    # 这个实例的详情里端口和到期时间都是空的，应回退到默认值（9200 / 按量）
    'es-cn-bbb': {'description': 'from-detail-bbb', 'es_version': '7.10.0', 'status': 'activating',
                  'payment_type': None, 'end_time': None, 'domain': 'es-cn-bbb.elasticsearch.aliyuncs.com',
                  'port': None, 'node_spec': None, 'network_config': None, 'zone_count': None,
                  'instance_category': 'community', 'kibana_domain': None},
    # 这个实例的详情查询会失败，应退回使用列表接口的数据
    'es-cn-ccc': None,
    'es-cn-ddd': {'description': 'from-detail-ddd', 'es_version': '8.5.1', 'status': 'active',
                  'payment_type': 'subscription', 'end_time': 1800000000000,
                  'domain': 'es-cn-ddd.elasticsearch.aliyuncs.com', 'port': 9200,
                  'node_spec': {'spec': 'elasticsearch.g7.xlarge', 'disk': 500, 'spec_info': None},
                  'network_config': {'vpc_id': 'vpc-ddd', 'vswitch_id': 'vsw-ddd'}, 'zone_count': 1,
                  'instance_category': 'advanced', 'kibana_domain': ''},
}


class EsNPlusOneTest(unittest.TestCase):
    """阿里云 ES：DescribeInstance 由逐个串行改为按页有限并发。"""

    def run_version(self, module, cloud):
        """在一个打桩好的环境里运行 es(account, region)，返回 sync_es.w2consul 收到的数据。"""
        received = {}

        def w2consul(vendor, account, region, es_dict):
            received['dict'] = json.loads(json.dumps(es_dict))
            return (1, 2)

        sync_es = types.ModuleType('sync_es')
        sync_es.w2consul = w2consul
        consul_data = {'ConsulManager/assets/alicloud/group/prod': {'rg-1': '生产环境'}}
        mod, calls, restore = load_cloud_module(
            'alicloud', consul_data=consul_data, sync_module=sync_es)
        self.addCleanup(restore)
        target = mod if module == 'new' else load_old_cloud_module('alicloud', sync_module=sync_es)

        class Body:
            def __init__(self, result):
                self.result = result
                self.headers = types.SimpleNamespace(x_total_count=len(result))

        class Client:
            def __init__(self, config):
                pass

            def list_instance_with_options(self, request, runtime, options):
                return types.SimpleNamespace(body=Body([Obj(item) for item in ES_INSTANCES]))

            def describe_instance_with_options(self, iid, params, runtime):
                detail = record_detail(cloud, iid)
                if detail is None:
                    raise RuntimeError('detail unavailable')
                return types.SimpleNamespace(body=types.SimpleNamespace(result=Obj(detail)))

        fake_models = types.SimpleNamespace(Config=lambda **kw: types.SimpleNamespace(**kw))
        fake_client = types.ModuleType('Elasticsearch20170613Client')
        stubs = {
            'alibabacloud_elasticsearch20170613.client': types.SimpleNamespace(Client=Client),
            'alibabacloud_tea_openapi.models': fake_models,
        }
        # 新旧模块都是 `from ... import Client as X` 的写法，直接替换它们全局里的名字即可
        target.Elasticsearch20170613Client = Client
        target.open_api_models = fake_models
        target.util_models = types.SimpleNamespace(RuntimeOptions=lambda: None)
        target.elasticsearch_20170613_models = types.SimpleNamespace(
            ListInstanceRequest=lambda **kw: types.SimpleNamespace(**kw))
        target.TeaException = type('TeaException', (Exception,), {})
        target.consul_kv = mod.consul_kv
        for name in ('sync_es', 'sync_ecs', 'sync_rds', 'sync_redis', 'sync_kafka', 'sync_lightserver'):
            setattr(target, name, getattr(mod, name))
        errors = []
        target.logger = make_logger(errors)
        target.es('prod', 'cn-hangzhou')
        received['errors'] = errors
        received['calls'] = calls
        return received

    def test_output_identical_to_serial_version(self):
        """并发版与迁移前的串行版，交给 Consul 的数据逐项相同。"""
        failures = ['es-cn-ccc']
        old_run = self.run_version('old', FakeCloud(ES_DETAILS, failures=failures))
        new_run = self.run_version('new', FakeCloud(ES_DETAILS, failures=failures))
        old_out, new_out = old_run['dict'], new_run['dict']
        self.assertEqual(new_run['errors'], old_run['errors'], '两个版本打出的错误日志应一致')
        self.assertEqual(len(new_run['errors']), 1, '应有且只有一条错误日志（es-cn-ccc 的详情查询失败）')
        self.assertIn('es-cn-ccc', new_run['errors'][0])
        self.assertEqual(new_out, old_out)

        # 同时核对几个关键取值，确保测试不是「两边都错所以相等」
        self.assertEqual(sorted(new_out), ['es-cn-aaa', 'es-cn-bbb', 'es-cn-ccc', 'es-cn-ddd'], '没有 id 的条目应被跳过')
        self.assertEqual(new_out['es-cn-aaa']['name'], 'from-detail-aaa', '详情应覆盖列表数据')
        self.assertEqual(new_out['es-cn-aaa']['cpu'], '4核')
        self.assertEqual(new_out['es-cn-aaa']['mem'], '16GB')
        self.assertEqual(new_out['es-cn-aaa']['vpc'], 'vpc-aaa')
        self.assertEqual(new_out['es-cn-aaa']['deploy'], '多可用区')
        self.assertEqual(new_out['es-cn-ccc']['name'], 'from-list-ccc', '详情查询失败时退回列表数据')
        self.assertEqual(new_out['es-cn-bbb']['name'], 'from-detail-bbb')
        self.assertEqual(new_out['es-cn-bbb']['port'], '9200', '详情里端口为空时用默认端口')
        self.assertEqual(new_out['es-cn-bbb']['exp'], '按量', '到期时间为空时按量付费')
        self.assertEqual(new_out['es-cn-bbb']['itype'], '基础版')
        self.assertEqual(new_out['es-cn-ddd']['exp'], '2027-01-15', '包年包月实例的到期时间')
        self.assertEqual(new_out['es-cn-aaa']['exp'], '按量')

    def test_detail_call_count_unchanged(self):
        """云 API 的调用次数不变：每个有 id 的实例查询一次详情，不多不少。"""
        old_cloud = FakeCloud(ES_DETAILS, failures=['es-cn-ccc'])
        new_cloud = FakeCloud(ES_DETAILS, failures=['es-cn-ccc'])
        self.run_version('old', old_cloud)
        self.run_version('new', new_cloud)
        self.assertEqual(len(new_cloud.detail_calls), len(old_cloud.detail_calls))
        self.assertEqual(sorted(i for i, _ in new_cloud.detail_calls), ['es-cn-aaa', 'es-cn-bbb', 'es-cn-ccc', 'es-cn-ddd'])

    def test_detail_queries_run_concurrently(self):
        """详情查询确实并发执行：串行版的并发峰值是 1，并发版大于 1。"""
        slow = ['es-cn-aaa', 'es-cn-bbb', 'es-cn-ccc', 'es-cn-ddd']
        old_cloud = FakeCloud(ES_DETAILS, failures=['es-cn-ccc'], slow=slow, delay=0.05)
        new_cloud = FakeCloud(ES_DETAILS, failures=['es-cn-ccc'], slow=slow, delay=0.05)
        begin = time.monotonic()
        self.run_version('old', old_cloud)
        old_elapsed = time.monotonic() - begin
        begin = time.monotonic()
        self.run_version('new', new_cloud)
        new_elapsed = time.monotonic() - begin
        self.assertEqual(old_cloud.max_active, 1, '串行版同一时刻应只有一个详情查询')
        self.assertGreater(new_cloud.max_active, 1, '并发版应同时发出多个详情查询')
        self.assertLess(new_elapsed, old_elapsed / 2, f'并发版应明显更快（串行 {old_elapsed:.2f}s，并发 {new_elapsed:.2f}s）')

    def test_all_details_failing_still_produces_output(self):
        """所有详情都查询失败时，仍然用列表数据完成同步（与原来一致，不会中断）。"""
        cloud = FakeCloud({}, failures=['es-cn-aaa', 'es-cn-bbb', 'es-cn-ccc', 'es-cn-ddd'])
        out = self.run_version('new', cloud)['dict']
        self.assertEqual(len(out), 4)
        self.assertTrue(all(v['name'].startswith(('from-list-', '未命名')) for v in out.values()))

    def test_empty_instance_list(self):
        """没有任何实例时正常结束，不调用详情接口。"""
        global ES_INSTANCES
        saved = ES_INSTANCES
        ES_INSTANCES = []
        try:
            cloud = FakeCloud({})
            out = self.run_version('new', cloud)['dict']
        finally:
            ES_INSTANCES = saved
        self.assertEqual(out, {})
        self.assertEqual(cloud.detail_calls, [])


KAFKA_INSTANCES = [
    {'instance_id': 'k-001', 'name': 'kafka-prod', 'status': 'RUNNING', 'type': 'cluster', 'port': 9092,
     'connect_address': 'kafka-001.example.com', 'storage_space': 600, 'engine_version': '2.7',
     'enterprise_project_id': '0', 'specification': '100MB'},
    {'instance_id': 'k-002', 'name': 'kafka-dev', 'status': 'SHUTDOWN', 'type': 'single', 'port': 9094,
     'connect_address': '10.0.0.2:9094', 'storage_space': None, 'charging_mode': 1, 'vpc_id': 'vpc-2'},
    {'name': 'no-id'},
    {'instance_id': 'k-003', 'name': 'kafka-test', 'status': 'ERROR', 'type': None, 'resource_spec_code': 'single.small.3'},
]
KAFKA_TOPICS = {'k-001': 42, 'k-002': 0, 'k-003': 7}


class KafkaNPlusOneTest(unittest.TestCase):
    """华为云 Kafka：ListInstanceTopics 由逐个串行改为有限并发。"""

    def run_version(self, module, cloud, failures):
        received = {}

        def w2consul(vendor, account, region, kafka_dict):
            received['dict'] = json.loads(json.dumps(kafka_dict))
            return (1, 2)

        sync_kafka = types.ModuleType('sync_kafka')
        sync_kafka.w2consul = w2consul
        consul_data = {'ConsulManager/assets/huaweicloud/group/prod': {'0': '默认项目'}}
        mod, calls, restore = load_cloud_module(
            'huaweicloud', consul_data=consul_data, sync_module=sync_kafka)
        self.addCleanup(restore)
        target = mod if module == 'new' else load_old_cloud_module('huaweicloud', sync_module=sync_kafka)

        class TopicRequest:
            instance_id = None

        class Client:
            def list_instances(self, request):
                return types.SimpleNamespace(to_dict=lambda: {'instances': list(KAFKA_INSTANCES), 'instance_num': len(KAFKA_INSTANCES)})

            def list_instance_topics(self, request):
                iid = request.instance_id
                record_detail(cloud, iid, lookup=False)   # 只记录调用与并发情况，不从 responses 取数据
                if iid in failures:
                    raise RuntimeError('topics unavailable')
                return types.SimpleNamespace(to_dict=lambda: {'total': KAFKA_TOPICS[iid], 'topics': []})

        # 被测代码的写法：KafkaClient.new_builder().with_credentials(..).with_region(..).build()
        class Builder:
            def with_credentials(self, credentials):
                return self

            def with_region(self, region):
                return self

            def build(self):
                return Client()

        target.KafkaClient = types.SimpleNamespace(new_builder=Builder)
        target.KafkaListInstancesRequest = lambda: types.SimpleNamespace(openapi_types={})
        target.ListInstanceTopicsRequest = TopicRequest
        target.KafkaRegion = types.SimpleNamespace(value_of=lambda r: r)
        target.BasicCredentials = lambda ak, sk: None
        target._get_exp_dict = lambda account: {'k-001': '2027-06-30'}
        for name in ('sync_es', 'sync_ecs', 'sync_rds', 'sync_redis', 'sync_kafka', 'sync_lightserver'):
            setattr(target, name, getattr(mod, name))
        target.consul_kv = mod.consul_kv
        errors = []
        target.logger = make_logger(errors)
        target.exceptions = types.SimpleNamespace(ClientRequestException=type('CRE', (Exception,), {}))
        target.kafka('prod', 'cn-north-4')
        received['errors'] = errors
        return received

    def test_output_identical_to_serial_version(self):
        failures = {'k-002'}
        old_run = self.run_version('old', FakeCloud({}), failures)
        new_run = self.run_version('new', FakeCloud({}), failures)
        old_out, new_out = old_run['dict'], new_run['dict']
        self.assertEqual(new_out, old_out)
        self.assertEqual(new_run['errors'], old_run['errors'], '两个版本打出的错误日志应一致')
        self.assertEqual(len(new_run['errors']), 1, '应有且只有一条错误日志（k-002 的 topic 查询失败）')
        self.assertIn('k-002', new_run['errors'][0])
        # 关键取值，确保不是「两边都错所以相等」
        self.assertEqual(sorted(new_out), ['k-001', 'k-002', 'k-003'])
        self.assertEqual(new_out['k-001']['topicnum'], 42)
        self.assertEqual(new_out['k-002']['topicnum'], 0, '查询失败时 topic 数为 0（与原来一致）')
        self.assertEqual(new_out['k-003']['topicnum'], 7)
        self.assertEqual(new_out['k-001']['group'], '默认项目')
        self.assertEqual(new_out['k-001']['exp'], '2027-06-30')
        self.assertEqual(new_out['k-002']['domain'], '10.0.0.2', '地址里带端口时应拆分')
        self.assertEqual(new_out['k-002']['port'], '9094')
        self.assertEqual(new_out['k-003']['itype'], 'single.small.3')

    def test_detail_call_count_unchanged(self):
        old_cloud, new_cloud = FakeCloud({}), FakeCloud({})
        self.run_version('old', old_cloud, set())
        self.run_version('new', new_cloud, set())
        self.assertEqual(len(new_cloud.detail_calls), len(old_cloud.detail_calls))
        self.assertEqual(sorted(i for i, _ in new_cloud.detail_calls), ['k-001', 'k-002', 'k-003'])

    def test_detail_queries_run_concurrently(self):
        old_cloud = FakeCloud({}, slow=['k-001', 'k-002', 'k-003'], delay=0.05)
        new_cloud = FakeCloud({}, slow=['k-001', 'k-002', 'k-003'], delay=0.05)
        self.run_version('old', old_cloud, set())
        self.run_version('new', new_cloud, set())
        self.assertEqual(old_cloud.max_active, 1)
        self.assertGreater(new_cloud.max_active, 1)


if __name__ == '__main__':
    unittest.main()
