"""应用启动冒烟测试：按容器里的方式把整个应用加载起来。

为什么要这个测试
----------------
2026-12-18 后端容器第一次真实启动时 worker 启动失败：
    views/ldap.py: ImportError: cannot import name 'TimedJSONWebSignatureSerializer' from 'itsdangerous'
这个类在 itsdangerous 2.0 就被移除了，迁移时 units/token_auth.py 已经换成 URLSafeTimedSerializer，
但 views/ldap.py 里一处没人用的旧写法被漏掉了。

它能漏到服务器上，是因为此前没有任何测试真的执行 manager.py：
其它测试要么只加载一两个 view（其余模块根本没被导入），要么用 ast 从 manager.py 里
取出片段单独执行。于是「某个模块在导入时就崩」这类问题只能靠真实启动发现。

所以这里走和 gunicorn 完全相同的路径——加载真实的 wsgi.py，它会导入 manager.py，
manager.py 再导入全部 views 与 units.cloud.*，然后启动调度器。项目自己的代码全部真实导入，
只替换外部依赖：配置、Consul、云厂商 SDK、文件锁。
"""
import os
import sys
import types
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import CLOUD_SDK_PACKAGES, load_module, sdk_stubs  # noqa: E402

# manager.py 注册的蓝图，与 manager.py 里的 register_blueprint 一一对应
BLUEPRINTS = ('login', 'blackbox', 'consul', 'jobs', 'nodes', 'selfnode', 'selfrds', 'selfredis',
              'avd', 'exp', 'jms', 'edit_cloud', 'cloud_metrics', 'ldap', 'rds', 'redis', 'kafka',
              'es', 'lightserver', 'selfkafka', 'selfes', 'sd')


def boot(kv_data=None, consul_ok=True):
    """像容器启动时那样加载 wsgi.py。

    :param kv_data: Consul 里已有的键值（{键: 值}）；不传表示全新环境
    :param consul_ok: False 模拟 Consul 连接失败（manager.py 会因此直接退出）
    :return: (wsgi 模块, 记录了 Consul 写入的列表, 恢复函数)
    """
    store = dict(kv_data or {})
    writes = []

    # 每次启动都从干净的解释器状态开始。
    #
    # units / views 是没有 __init__.py 的命名空间包。别的测试文件（如 test_ttl_cache）可能已经
    # import 过 units.ttl_cache，于是 units 包对象早就存在于 sys.modules 里。应用启动时，
    # manager.py 导入的子模块会作为属性绑定到这个包对象上；load_module 的恢复函数只移除
    # sys.modules 里的子模块，包对象本身带着这些属性留了下来。
    # 下一次启动时 `from units import token_auth` 先看包对象的属性，直接拿到上一次的旧模块，
    # 既不再导入、也不经过桩——表现为 KeyError: 'units.token_auth' 或个别模块没有被导入。
    # 所以启动前把已有的项目模块（连同 units、views 这两个包对象）整体取出，结束时再放回。
    parked = _park_project_modules()

    fake_kv = types.ModuleType('units.consul_kv')
    fake_kv.get_value = lambda path: store.get(path, {})
    fake_kv.get_kv_dict = lambda path: {k: v for k, v in store.items() if k.startswith(path)}
    fake_kv.get_keys_list = lambda path: [k for k in store if k.startswith(path)]
    fake_kv.put_kv = lambda path, value: (writes.append((path, value)), store.__setitem__(path, value))[0] or True
    fake_kv.del_key = lambda path: store.pop(path, None) is not None
    fake_kv.del_key_all = lambda path: any(store.pop(k) is not None for k in [k for k in store if k.startswith(path)])
    fake_kv.get_session = lambda: None

    fake_consul = types.ModuleType('units.consul_manager')
    fake_consul.get_consul_ver = lambda: consul_ok

    config = types.SimpleNamespace(
        consul_token='t', consul_url='http://consul:8500/v1', admin_passwd='pw',
        consul_kv_cache_ttl=0, log_level='INFO',
        cors_origins=[], audit_log=False,
        scheduler_lock_file=os.path.join(os.environ.get('TEMP') or '/tmp', 'tensuns-test-app-boot.lock'),
        sd_token='', sd_refresh_interval=30, metrics_cache_ttl=0, cloud_api_concurrency=4,
        vendors={'alicloud': '阿里云'}, regions={'alicloud': {'cn-hangzhou': '杭州', 'none': '无'}},
    )

    stubs, restore_sdk = sdk_stubs(CLOUD_SDK_PACKAGES)
    try:
        wsgi, restore_wsgi = load_module(
            'wsgi', config=config, consul=fake_kv,
            extra_stubs={**stubs, 'units.consul_manager': fake_consul,
                         # units/myaes.py 用的是裸导入 `import consul_kv`（不是 units.consul_kv）。
                         # 真实运行时靠 consul_kv.py 顶层的 sys.path.append(单位目录) 才能找到它；
                         # 这里 consul_kv 被换成了桩，那句话不会执行，所以要另外提供一个顶层的 consul_kv。
                         'consul_kv': fake_kv,
                         # 传 None 表示「没有 fcntl 的平台」（同 Windows 本地调试）：不做文件锁，
                         # 直接启动调度器。这个测试只关心应用能否加载，文件锁本身由
                         # test_scheduler_lock.py 覆盖。注意不能给一个空模块——wsgi.py 会认为
                         # 有 fcntl 并去调用不存在的 fcntl.flock。
                         'fcntl': None})
    except BaseException:
        restore_sdk()
        raise

    def restore_all():
        restore_wsgi()
        restore_sdk()
        _unpark_project_modules(parked)

    return wsgi, writes, restore_all


def _project_module_names():
    """sys.modules 里属于本项目的模块：units / views 及其子模块，以及顶层的 config、manager、wsgi、myaes。"""
    tops = ('units', 'views')
    singles = ('config', 'manager', 'wsgi', 'myaes', 'consul_kv')
    return [name for name in list(sys.modules)
            if name in singles or any(name == top or name.startswith(top + '.') for top in tops)]


def _park_project_modules():
    """把此刻已在 sys.modules 里的项目模块取出来，返回 {模块名: 模块} 供恢复时放回。"""
    return {name: sys.modules.pop(name) for name in _project_module_names()}


def _unpark_project_modules(parked):
    """把 _park_project_modules 取走的模块放回 sys.modules，以别的测试加载时的样子为准。"""
    sys.modules.update(parked)


class AppBootTest(unittest.TestCase):

    def _boot(self, **kwargs):
        wsgi, writes, restore = boot(**kwargs)
        self.addCleanup(restore)
        return wsgi, writes

    @staticmethod
    def _auth(client):
        """登录后返回受保护接口要带的请求头。

        登录接口返回的 data.token 本身就带 "Bearer " 前缀，前端把它原样放进 Authorization 头
        （见 vue-consul/src/utils/request-ops.js），这里保持同样的用法：不要再加一次前缀。
        """
        response = client.post('/api/user/login', json={'username': 'admin', 'password': 'pw'})
        assert response.get_json()['code'] == 20000, response.get_data(as_text=True)[:300]
        return {'Authorization': response.get_json()['data']['token']}

    def test_app_boots(self):
        """整个应用能加载完成：全部模块都能导入、全部蓝图都已注册、调度器已启动。"""
        wsgi, _ = self._boot()
        self.assertTrue(wsgi.scheduler_enabled, '拿到文件锁的进程应启动调度器')
        self.assertIsNotNone(wsgi._scheduler, '调度器对象应已创建')
        self.assertEqual(set(wsgi.app.blueprints), set(BLUEPRINTS), '注册的蓝图与 manager.py 不一致')

    def test_healthcheck_endpoint_on_fresh_install(self):
        """容器健康检查访问的接口，在全新环境下返回 200（前端容器依赖它才会启动）。"""
        wsgi, _ = self._boot()
        response = wsgi.app.test_client().get('/api/login/logo')
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:300])
        self.assertEqual(response.get_json()['code'], 20000)
        self.assertEqual(response.get_json()['data'], 'default')

    def test_fresh_install_creates_secret_key(self):
        """全新环境（Consul 里没有 skey）启动时自动生成签名密钥，并用它签发 / 校验登录 token。"""
        wsgi, writes = self._boot()
        created = [value for path, value in writes if path == 'ConsulManager/assets/secret/skey']
        self.assertEqual(len(created), 1, f'全新环境应写入一份 skey，实际写入: {[p for p, _ in writes]}')
        token_auth = sys.modules['units.token_auth']
        self.assertEqual(token_auth.secret_key, created[0]['sk'], 'token_auth 应使用 Consul 里的密钥')
        token = token_auth.generate_token('admin')
        self.assertTrue(token_auth.verify_token(token))
        self.assertFalse(token_auth.verify_token(token[:-3] + 'abc'))
        # 保存一份备份
        self.assertTrue([p for p, _ in writes if p.startswith('ConsulManager/assets/secret/bak-skey')])

    def test_existing_secret_key_is_reused(self):
        """已有密钥的环境（升级、重启）：沿用原来的密钥，不重新生成——否则已登录用户的 token 全部失效。"""
        wsgi, writes = self._boot(kv_data={'ConsulManager/assets/secret/skey': {'sk': 'k' * 32}})
        self.assertEqual([p for p, _ in writes], [], '已有密钥时不应写入任何东西')
        self.assertEqual(sys.modules['units.token_auth'].secret_key, 'k' * 32)

    def test_login_works_end_to_end(self):
        """登录接口：正确的密码拿到 token，用它访问受保护的接口能通过，错误密码被拒绝。"""
        wsgi, _ = self._boot()
        client = wsgi.app.test_client()

        denied = client.get('/api/user/info')
        self.assertEqual(denied.get_json()['code'], 50000, '未带 token 不应通过')

        wrong = client.post('/api/user/login', json={'username': 'admin', 'password': 'nope'})
        self.assertEqual(wrong.get_json()['code'], 40000)

        response = client.post('/api/user/login', json={'username': 'admin', 'password': 'pw'})
        self.assertEqual(response.get_json()['code'], 20000, response.get_data(as_text=True)[:300])
        token = response.get_json()['data']['token']
        self.assertTrue(token.startswith('Bearer '), '登录接口返回的 token 应带 Bearer 前缀（前端原样放进请求头）')

        # 与前端一致：把接口返回的 token 原样放进 Authorization 头
        info = client.get('/api/user/info', headers={'Authorization': token})
        self.assertEqual(info.get_json()['code'], 20000, info.get_data(as_text=True)[:300])
        self.assertEqual(info.get_json()['data']['name'], 'admin')

        # 再加一层前缀是不对的：应被拒绝
        twice = client.get('/api/user/info', headers={'Authorization': f'Bearer {token}'})
        self.assertEqual(twice.get_json()['code'], 50000)

    def test_scheduler_starts_with_existing_jobs(self):
        """Consul 里已有定时任务的环境：任务清单被读入配置，调度器里的任务函数能被解析。

        任务函数是以字符串登记的（"__main__:alicloud.ecs"）。用 gunicorn 启动时 __main__ 是
        gunicorn 自己的入口，按字面解析会找不到 alicloud；views/jobs.py 会把它翻译成真实的模块。
        """
        job = {'id': 'alicloud/prod/ecs/cn-hangzhou', 'func': '__main__:alicloud.ecs',
               'args': ['prod', 'cn-hangzhou', False], 'minutes': 10,
               'trigger': 'interval', 'replace_existing': True}
        wsgi, _ = self._boot(kv_data={f'ConsulManager/jobs/{job["id"]}': job})
        self.assertTrue(wsgi.scheduler_enabled)
        self.assertEqual(list(wsgi.app.config['JOBS']), [job], '任务清单应被读入配置（供调度器注册）')
        registered = wsgi._scheduler.get_jobs()
        self.assertEqual([j.id for j in registered], [job['id']], '已保存的任务应在重启后被恢复')
        self.assertTrue(callable(registered[0].func), '任务函数必须被解析成可调用对象')
        self.assertEqual(registered[0].func.__module__, 'units.cloud.alicloud')

    def test_read_only_job_list_works(self):
        """任务列表接口：数据来自 Consul，调度器在运行时正常返回。"""
        job_id = 'alicloud/prod/ecs/cn-hangzhou'
        job = {'id': job_id, 'func': '__main__:alicloud.ecs', 'args': ['prod', 'cn-hangzhou', False],
               'minutes': 10, 'trigger': 'interval', 'replace_existing': True}
        wsgi, _ = self._boot(kv_data={f'ConsulManager/jobs/{job_id}': job})
        client = wsgi.app.test_client()
        response = client.get('/api/jobs', query_string={
            'query_dict': '{"vendor":"","account":"","itype":""}'}, headers=self._auth(client))
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:300])
        data = response.get_json()
        self.assertEqual(data['code'], 20000, data)
        self.assertEqual([i['jobid'] for i in data['all_jobs']], [job_id])

    def test_add_job_resolves_main_module_reference(self):
        """新增任务时登记的函数引用 "__main__:厂商.函数" 能被解析，不依赖应用是怎么启动的。

        线上第一次接入云厂商时，这个接口返回 500：
            AttributeError: module '__main__' has no attribute 'tencent_cloud'
        """
        wsgi, _ = self._boot()
        jobs = sys.modules['views.jobs']
        scheduler = wsgi._scheduler
        # (登记时用的引用, 函数真正所在的模块, 该函数的位置参数个数)
        cases = [('__main__:tencent_cloud.group', 'units.cloud.tencent_cloud', 1),
                 ('__main__:alicloud.ecs', 'units.cloud.alicloud', 3),
                 ('__main__:avd_list.get_avd', 'units.avd.avd_list', 0),
                 ('__main__:sync_jms.run', 'units.jms.sync_jms', 2)]
        for ref, module, argc in cases:
            job_id = 'probe/' + ref.replace(':', '_').replace('.', '_')
            scheduler.add_job(id=job_id, func=ref, args=['x'] * argc, trigger='interval', minutes=60,
                              replace_existing=True)
            func = scheduler.get_job(job_id).func
            self.assertTrue(callable(func), ref)
            self.assertEqual(func.__module__, module, ref)
            scheduler.remove_job(job_id)
        # 无法识别的名字、非 __main__ 的引用、非字符串都原样返回
        self.assertEqual(jobs.resolve_job_func('some.module:fn'), 'some.module:fn')
        self.assertEqual(jobs.resolve_job_func('__main__:unknown.fn'), '__main__:unknown.fn')
        sentinel = object()
        self.assertIs(jobs.resolve_job_func(sentinel), sentinel)

    def test_ldap_config_endpoint_works(self):
        """LDAP 配置接口（views/ldap.py，就是这次启动失败的模块）。全新环境下返回默认值。"""
        wsgi, _ = self._boot()
        client = wsgi.app.test_client()
        response = client.get('/api/ldap/config', headers=self._auth(client))
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:300])
        self.assertEqual(response.get_json()['code'], 20000)
        self.assertEqual(response.get_json()['ldap_info'], {'port': '389', 'allow': '*'})

    def test_all_views_are_importable_after_boot(self):
        """manager.py 导入列表里的每个模块都真的被加载了（防止以后新增模块时忘了进这条链）。"""
        wsgi, _ = self._boot()
        imported = {name for name in ('views', 'units') for name in _submodules(name)}
        for module in ('ldap', 'rds', 'redis', 'kafka', 'es', 'lightserver', 'sd', 'selfkafka', 'selfes',
                       'nodes', 'selfnode', 'selfrds', 'selfredis', 'blackbox', 'consul', 'jobs',
                       'avd', 'exp', 'jms', 'edit_cloud', 'login'):
            self.assertIn(f'views.{module}', imported, f'views.{module} 没有被导入')
        for module in ('alicloud', 'tencent_cloud', 'huaweicloud', 'awscloud'):
            self.assertIn(f'units.cloud.{module}', imported, f'units.cloud.{module} 没有被导入')
        self.assertIn('units.avd.avd_list', imported)
        self.assertIn('units.jms.sync_jms', imported)
        self.assertIn('units.myaes', imported, 'units/myaes.py 用的是裸导入 import consul_kv，依赖 sys.path 的设置')


def _submodules(package):
    return [name for name in sys.modules if name.startswith(package + '.')]


if __name__ == '__main__':
    unittest.main()
