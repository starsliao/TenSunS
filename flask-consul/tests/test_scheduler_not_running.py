"""调度器没有运行的进程里，任务相关接口的行为。

APScheduler 运行在进程内。拿不到文件锁的进程（被配置成多 worker 或多副本时）
不会启动调度器。在这种进程里：
- 任务列表（读取）仍然可用——任务清单来自 Consul，「下次运行时间」显示为「无」
- 新增 / 修改 / 删除 / 手动运行必须被明确拒绝，而且要在任何修改发生之前拒绝：
  它们操作的是本进程里一个没有运行的调度器，如果只是改了 Consul 或只改了调度器，
  会出现两边不一致，用户却看到「操作成功」。

这里用真实的 views.jobs 代码，只替换 flask_apscheduler、鉴权和 Consul。
"""
import os
import sys
import types
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import load_module  # noqa: E402

JOB_ID = 'alicloud/prod/ecs/cn-hangzhou'


class FakeAPScheduler:
    """代替 flask_apscheduler.APScheduler：记录对调度器的每一次操作。"""

    created = []

    def __init__(self):
        self.app = None
        self.calls = []
        FakeAPScheduler.created.append(self)

    def init_app(self, app):
        self.app = app

    def add_job(self, **kwargs):
        self.calls.append(('add_job', kwargs['id']))

    def remove_job(self, jobid):
        self.calls.append(('remove_job', jobid))

    def modify_job(self, jobid, **kwargs):
        self.calls.append(('modify_job', jobid))

    def run_job(self, jobid):
        self.calls.append(('run_job', jobid))

    def get_jobs(self):
        return []

    def get_job(self, jobid):
        return None


class SchedulerNotRunningTest(unittest.TestCase):
    def setUp(self):
        from flask import Flask

        FakeAPScheduler.created = []
        kv_data = {
            f'ConsulManager/jobs/{JOB_ID}': {'id': JOB_ID, 'args': ['prod', 'cn-hangzhou', False], 'minutes': 10},
        }
        self.writes = []       # 对 Consul 的写操作
        self.record = {'status': 20000, 'update': '刚刚', 'msg': '同步成功'}   # 手动运行后读取的执行记录

        fake_kv = types.ModuleType('units.consul_kv')
        fake_kv.get_value = lambda path: self.record if path.startswith('ConsulManager/record/jobs/') else kv_data.get(path, {})
        fake_kv.get_kv_dict = lambda path: {k: v for k, v in kv_data.items() if k.startswith(path)}
        fake_kv.get_keys_list = lambda path: list(kv_data)
        fake_kv.put_kv = lambda path, value: self.writes.append(('put', path)) or True
        fake_kv.del_key = lambda path: self.writes.append(('del', path)) or True
        fake_kv.del_key_all = lambda path: self.writes.append(('delall', path)) or True

        fake_auth = types.ModuleType('units.token_auth')
        fake_auth.auth = types.SimpleNamespace(login_required=lambda fn: fn)
        config = types.SimpleNamespace(vendors={'alicloud': '阿里云'}, regions={'alicloud': {'cn-hangzhou': '杭州', 'none': '无'}})
        jobs, restore = load_module(
            'views.jobs', config=config, consul=fake_kv,
            extra_stubs={'flask_apscheduler': types.SimpleNamespace(APScheduler=FakeAPScheduler),
                         'units.token_auth': fake_auth})
        self.addCleanup(restore)
        self.jobs = jobs
        self.app = Flask(__name__)
        # 与真实应用一致：manager.py 里注册了这个请求类，flask-restful 的 reqparse 才能处理
        # 不带 JSON 请求体的 GET / DELETE 请求（Flask 3 对非 JSON 请求不再返回 None 而是抛异常）
        from flask import Request

        class LenientJsonRequest(Request):
            def get_json(self, force=False, silent=False, cache=True):
                return super().get_json(force=force, silent=True, cache=cache)

        self.app.request_class = LenientJsonRequest
        self.app.register_blueprint(jobs.blueprint)

        self.client = self.app.test_client()

    # ---------- 调度器没有运行 ----------

    def test_scheduler_object_does_not_exist_until_init(self):
        """不调用 init() 就直接导入 views.jobs 时，Scheduler 这个名字并不存在。
        wsgi.py 与 manager.py 都会在启动时对每个进程调用 init()。"""
        self.assertFalse(self.jobs.scheduler_running)
        with self.assertRaises(AttributeError):
            self.jobs.Scheduler  # noqa: B018

    def test_helper_functions_raise_when_not_running(self):
        self.jobs.init()
        for name, args in (('deljob', ('x',)), ('runjob', ('x',)), ('modjob_interval', ('x', 5)),
                           ('modjob_args', ('x', [])), ('addjob', ('x', 'f', [], 5))):
            with self.subTest(function=name):
                with self.assertRaises(self.jobs.SchedulerNotRunning):
                    getattr(self.jobs, name)(*args)
        self.assertIsNone(self.jobs.getjob('x'), 'getjob 返回 None 而不是抛异常，供读取接口显示「无」')

    def test_job_list_is_readable_without_running_scheduler(self):
        self.jobs.init()
        response = self.client.get('/api/jobs', query_string={'query_dict': '{"vendor":"","account":"","itype":""}'})
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data['code'], 20000)
        self.assertEqual(len(data['all_jobs']), 1, '任务清单来自 Consul，不受调度器影响')
        self.assertEqual(data['all_jobs'][0]['jobid'], JOB_ID)
        self.assertEqual(data['all_jobs'][0]['interval'], 10)
        self.assertEqual(data['all_jobs'][0]['nextime'], '无', '拿不到下次运行时间时显示「无」')

    def test_write_operations_are_rejected_before_any_change(self):
        self.jobs.init()
        cases = [
            ('run', lambda: self.client.post('/api/jobs', json={'job_dict': {'dialogStatus': 'run', 'jobid': JOB_ID}})),
            ('update', lambda: self.client.post('/api/jobs', json={'job_dict': {'dialogStatus': 'update', 'jobid': JOB_ID, 'interval': 20}})),
            ('create', lambda: self.client.post('/api/jobs', json={'job_dict': {
                'dialogStatus': 'create', 'vendor': 'alicloud', 'account': 'prod', 'ak': 'a', 'sk': 's',
                'restype': ['group', 'ecs'], 'region': ['cn-hangzhou'], 'proj_interval': 60, 'ecs_interval': 10}})),
            ('delete', lambda: self.client.delete('/api/jobs', query_string={'job_id': JOB_ID})),
        ]
        for label, call in cases:
            with self.subTest(operation=label):
                self.writes.clear()
                for scheduler in FakeAPScheduler.created:
                    scheduler.calls.clear()
                response = call()
                data = response.get_json()
                # 真实应用里没有为这个异常注册任何处理器：响应内容来自异常自带的 data 属性
                self.assertEqual(response.content_type, 'application/json')
                self.assertEqual(data['code'], 50000, data)
                self.assertIn('只支持单 worker', data['data'])
                self.assertIn('-w', data['data'], '提示里要告诉用户怎么改')
                self.assertEqual(self.writes, [], '不应修改 Consul')
                self.assertTrue(all(not s.calls for s in FakeAPScheduler.created), '不应操作调度器')

    def test_error_is_raised_through_other_views_too(self):
        """别的 view（avd / exp / jms / edit_cloud）通过 from .jobs import addjob 等使用调度器，
        抛出的是同一个异常类型，所以同样会被 manager.py 的错误处理接住。"""
        self.jobs.init()
        with self.assertRaises(self.jobs.SchedulerNotRunning):
            self.jobs.addjob('x', 'f', [], 5)

    # ---------- 调度器在运行（默认的单 worker 部署） ----------

    def test_operations_work_once_scheduler_is_running(self):
        self.jobs.init()
        self.jobs.mark_scheduler_running()
        scheduler = FakeAPScheduler.created[-1]

        # 任务列表：正常读取
        data = self.client.get('/api/jobs', query_string={'query_dict': '{"vendor":"","account":"","itype":""}'}) \
            .get_json()['all_jobs']
        self.assertEqual(data[0]['nextime'], '无', '调度器里没有已注册的任务时为「无」')

        # 手动运行：真的调用了调度器，并返回执行记录
        response = self.client.post('/api/jobs', json={'job_dict': {'dialogStatus': 'run', 'jobid': JOB_ID}})
        self.assertEqual(response.get_json(), {'code': 20000, 'data': '刚刚：同步成功'})
        self.assertIn(('run_job', JOB_ID), scheduler.calls)

        # 修改间隔：改调度器，也改 Consul
        self.writes.clear()
        response = self.client.post('/api/jobs', json={'job_dict': {'dialogStatus': 'update', 'jobid': JOB_ID, 'interval': 20}})
        self.assertEqual(response.get_json(), {'code': 20000, 'data': '更新成功！'})
        self.assertIn(('modify_job', JOB_ID), scheduler.calls)
        self.assertIn(('put', f'ConsulManager/jobs/{JOB_ID}'), self.writes)

        # 删除：从调度器移除，也从 Consul 删除
        self.writes.clear()
        response = self.client.delete('/api/jobs', query_string={'job_id': JOB_ID})
        self.assertEqual(response.get_json(), {'code': 20000, 'data': '删除成功！'})
        self.assertIn(('remove_job', JOB_ID), scheduler.calls)
        self.assertIn(('del', f'ConsulManager/jobs/{JOB_ID}'), self.writes)

    def test_error_message_explains_the_situation(self):
        message = self.jobs.SCHEDULER_NOT_RUNNING_MSG
        self.assertIn('单 worker', message)
        self.assertIn('-w', message)


if __name__ == '__main__':
    unittest.main()
