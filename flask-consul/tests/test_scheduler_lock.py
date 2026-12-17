"""定时任务的文件锁（wsgi.py）。

APScheduler 运行在进程内。wsgi.py 用文件锁保证只有一个进程真正运行定时任务，
拿不到锁的进程不启动调度器。这里验证锁的获取/释放，以及「谁启动、谁不启动」。
jobs、manager.app 都用桩代替：这个文件只关心 wsgi.py 自己的控制流程，
「调度器没运行时接口怎么表现」由 test_scheduler_not_running.py 覆盖。
"""
import os
import sys
import types
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import load_module  # noqa: E402

TMP = os.environ.get('TEMP') or '/tmp'


class FakeScheduler:
    """记录被调用的方法，代替 flask_apscheduler.APScheduler。"""

    created = []

    def __init__(self):
        self.events = []
        FakeScheduler.created.append(self)

    def init_app(self, app):
        self.events.append('init_app')

    def start(self):
        self.events.append('start')

    def shutdown(self, wait=False):
        self.events.append('shutdown')


def load_wsgi(fcntl_module=None, lock_raises=False):
    """加载 wsgi.py，把它依赖的东西都换成桩。

    :param fcntl_module: 用作 fcntl 的模块对象；None 表示当前平台没有 fcntl
    :param lock_raises: 模拟「锁已被其它进程持有」（flock 抛 OSError）
    :return: (wsgi 模块, 事件记录列表, flock 被调用的参数列表, 恢复函数)
    """
    FakeScheduler.created = []
    events = []          # 按顺序记录：APScheduler() / init_app / start / mark_running
    lock_calls = []

    fake_jobs = types.ModuleType('jobs')
    fake_jobs.init = lambda: (events.append('APScheduler()'), FakeScheduler())[1]
    fake_jobs.mark_scheduler_running = lambda: events.append('mark_running')
    # FakeScheduler 的方法调用也记到同一个事件列表里，便于按顺序断言
    for name in ('init_app', 'start'):
        setattr(FakeScheduler, name, (lambda n: (lambda self, *a: self.events.append(n) or events.append(n)))(name))

    def flock(fd, operation):
        lock_calls.append(operation)
        if lock_raises:
            raise OSError(11, 'Resource temporarily unavailable')

    if fcntl_module is not None:
        fcntl_module.flock = flock
        fcntl_module.LOCK_EX = 2
        fcntl_module.LOCK_NB = 4

    lock_path = os.path.join(TMP, 'tensuns-test-scheduler.lock')
    config = types.SimpleNamespace(scheduler_lock_file=lock_path)
    module, restore = load_module(
        'wsgi', config=config, consul=types.ModuleType('units.consul_kv'),
        extra_stubs={
            'fcntl': fcntl_module, 'manager': types.SimpleNamespace(app=object()),
            # 键名要与 wsgi.py 里的导入名完全一致（from views import jobs）
            'views.jobs': fake_jobs, 'atexit': types.SimpleNamespace(register=lambda f: events.append('atexit')),
        })
    return module, events, lock_calls, restore


class LockAcquireTest(unittest.TestCase):
    def _load(self, lock_raises=False):
        module, events, lock_calls, restore = load_wsgi(types.ModuleType('fcntl'), lock_raises)
        self.addCleanup(restore)
        return module, lock_calls

    def test_holder_gets_lock_and_records_pid(self):
        module, lock_calls = self._load()
        path = os.path.join(TMP, 'tensuns-lock-holder.lock')
        if os.path.exists(path):
            os.remove(path)
        self.assertTrue(module._acquire_scheduler_lock(path))
        self.assertEqual(lock_calls[-1], 2 | 4, '应以「独占 + 非阻塞」方式加锁')
        self.assertIsNotNone(module._lock_handle, '拿到锁后文件句柄必须保持打开，否则锁会失效')
        self.assertFalse(module._lock_handle.closed)
        with open(path) as handle:
            self.assertEqual(handle.read(), str(os.getpid()), '锁文件里记录持锁进程的 pid')
        module._lock_handle.close()

    @unittest.skipIf(os.name != 'posix', 'flock 的独占性由操作系统保证；Windows 上的 fcntl 只是兼容层，不做真正的文件锁')
    def test_lock_is_exclusive_within_the_process(self):
        """已经持有锁时，另一个句柄无法再获取（flock 按打开的文件描述计）。"""
        module, _ = self._load()
        path = os.path.join(TMP, 'tensuns-lock-exclusive.lock')
        self.assertTrue(module._acquire_scheduler_lock(path))
        first = module._lock_handle
        # 第二个「进程」：用同一套 flock 逻辑再开一个句柄去抢
        import fcntl as real_fcntl
        second = open(path, 'a+')
        try:
            with self.assertRaises(OSError):
                real_fcntl.flock(second.fileno(), real_fcntl.LOCK_EX | real_fcntl.LOCK_NB)
        finally:
            second.close()
            first.close()

    def test_failing_to_get_lock_does_not_truncate_the_file(self):
        """拿不到锁的进程不能清掉持锁进程写入的内容。"""
        module, _ = self._load(lock_raises=True)
        path = os.path.join(TMP, 'tensuns-lock-no-truncate.lock')
        with open(path, 'w') as handle:
            handle.write('4242')
        self.assertFalse(module._acquire_scheduler_lock(path))
        self.assertIsNone(module._lock_handle)
        with open(path) as handle:
            self.assertEqual(handle.read(), '4242', '获取锁失败时不应改动锁文件的内容')

    def test_unwritable_lock_file_does_not_block_scheduler(self):
        """锁文件打不开时不阻止定时任务启动（按单进程处理），这是一个降级情况。"""
        module, _, _, restore = load_wsgi(types.ModuleType('fcntl'))
        self.addCleanup(restore)
        bad = os.path.join(TMP, 'no-such-dir-tensuns', 'lock')
        self.assertTrue(module._acquire_scheduler_lock(bad))

    def test_without_fcntl_always_allowed(self):
        """没有 fcntl 的平台（Windows 本地调试）不做文件锁。"""
        module, _, lock_calls, restore = load_wsgi(None)
        self.addCleanup(restore)
        self.assertTrue(module._acquire_scheduler_lock(os.path.join(TMP, 'x.lock')))
        self.assertEqual(lock_calls, [])


class StartSchedulerTest(unittest.TestCase):
    def _run(self, fcntl_module, lock_raises=False):
        module, events, _, restore = load_wsgi(fcntl_module, lock_raises)
        self.addCleanup(restore)
        return module, events

    def test_lock_holder_starts_scheduler(self):
        module, events = self._run(types.ModuleType('fcntl'))
        self.assertEqual(events, ['APScheduler()', 'init_app', 'start', 'mark_running', 'atexit'])
        self.assertTrue(module.scheduler_enabled)
        self.assertIsNotNone(module._scheduler)

    def test_process_without_lock_creates_object_but_does_not_start(self):
        """拿不到锁的进程：创建调度器对象（供读取接口使用），但不启动、不标记为运行中。"""
        module, events = self._run(types.ModuleType('fcntl'), lock_raises=True)
        self.assertEqual(events, ['APScheduler()'], '只应创建对象')
        self.assertFalse(module.scheduler_enabled)
        self.assertIsNone(module._scheduler)
        self.assertIsNone(module._lock_handle)

    def test_platform_without_fcntl_starts_scheduler(self):
        module, events = self._run(None)
        self.assertEqual(events, ['APScheduler()', 'init_app', 'start', 'mark_running', 'atexit'])
        self.assertTrue(module.scheduler_enabled)

    def test_default_lock_path_is_writable_in_container(self):
        """Dockerfile 里把锁文件放在 /run/tensuns 下，并以非 root 用户运行；
        config.py 的默认值只是给没设置环境变量的场景兜底。"""
        import io
        import re
        source = io.open(os.path.join(BASE_DIR, 'Dockerfile'), encoding='utf-8').read()
        self.assertIn('scheduler_lock_file=/run/tensuns/scheduler.lock', source)
        self.assertIn('mkdir -p /run/tensuns', source, '锁文件的目录要在镜像里创建并授权')


if __name__ == '__main__':
    unittest.main()
