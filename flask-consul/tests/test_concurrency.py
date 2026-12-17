"""有限并发工具的单元测试：结果与顺序一一对应、单项失败不影响其它项、并发数受限。"""
import os
import sys
import threading
import time
import unittest
from unittest import mock

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from concurrent.futures import ThreadPoolExecutor  # noqa: E402

from units.concurrency import map_concurrent  # noqa: E402


class MapConcurrentTest(unittest.TestCase):
    def test_results_match_input_order(self):
        """各项耗时不同、完成顺序乱序，结果仍与输入顺序一一对应。"""
        items = list(range(50))

        def fn(n):
            # 让编号小的先睡久一点，完成顺序与输入顺序相反
            time.sleep((50 - n) / 2000)
            return n * n

        self.assertEqual(map_concurrent(fn, items), [n * n for n in items])

    def test_runs_concurrently(self):
        """30 个各耗时 30ms 的调用，并发 10 时总耗时应远小于串行的 900ms。"""
        started, peak = [], []
        lock = threading.Lock()

        def fn(_):
            with lock:
                started.append(1)
                peak.append(len(started))
            time.sleep(0.03)
            with lock:
                started.pop()

        begin = time.monotonic()
        map_concurrent(fn, range(30), concurrency=10)
        elapsed = time.monotonic() - begin
        self.assertLess(elapsed, 0.6, f'并发执行不应接近串行耗时，实际 {elapsed:.2f}s')
        self.assertEqual(len(started), 0)

    def test_concurrency_is_capped(self):
        """同一时刻正在执行的任务数不超过指定的并发数。"""
        active, seen_max = [0], [0]
        lock = threading.Lock()

        def fn(_):
            with lock:
                active[0] += 1
                seen_max[0] = max(seen_max[0], active[0])
            time.sleep(0.01)
            with lock:
                active[0] -= 1

        map_concurrent(fn, range(60), concurrency=4)
        self.assertLessEqual(seen_max[0], 4, f'并发数应不超过 4，实际峰值 {seen_max[0]}')
        self.assertGreater(seen_max[0], 1, '应当确实并发执行了')

    def test_single_item_failure_does_not_abort_others(self):
        """某一项失败不影响其它项；未提供 on_error 时该项结果是异常对象。"""
        def fn(n):
            if n == 3:
                raise ValueError('boom')
            return n

        results = map_concurrent(fn, range(6))
        self.assertEqual([r for i, r in enumerate(results) if i != 3], [0, 1, 2, 4, 5])
        self.assertIsInstance(results[3], ValueError)

    def test_on_error_receives_item_and_exception(self):
        seen = []
        results = map_concurrent(
            lambda n: 1 / n, [1, 0, 2],
            on_error=lambda item, e: seen.append((item, type(e).__name__)) or f'err:{item}')
        self.assertEqual(results, [1.0, 'err:0', 0.5])
        self.assertEqual(seen, [(0, 'ZeroDivisionError')])

    def test_empty_and_single(self):
        self.assertEqual(map_concurrent(lambda x: x, []), [])
        self.assertEqual(map_concurrent(lambda x: x + 1, [41]), [42])

    def test_serial_when_concurrency_is_one(self):
        """并发数为 1 时不创建线程池，直接在当前线程串行执行。"""
        threads = []
        map_concurrent(lambda n: threads.append(threading.current_thread().name), range(5), concurrency=1)
        self.assertEqual(len(set(threads)), 1, '应在同一个线程里执行')

    def test_default_concurrency(self):
        """不传 concurrency 时使用模块默认值；工具本身不读环境变量（配置由调用方负责）。"""
        from units import concurrency as module
        self.assertEqual(module.DEFAULT_CONCURRENCY, 8)
        with mock.patch.dict(os.environ, {'cloud_api_concurrency': '1'}):
            active, seen_max = [0], [0]
            lock = threading.Lock()

            def fn(_):
                with lock:
                    active[0] += 1
                    seen_max[0] = max(seen_max[0], active[0])
                time.sleep(0.01)
                with lock:
                    active[0] -= 1

            map_concurrent(fn, range(40))
            self.assertGreater(seen_max[0], 1, '环境变量不应影响工具模块的默认并发数')

    def test_workers_never_exceed_item_count(self):
        """线程数不超过待处理的项数（避免为 2 项创建 8 个线程）。"""
        created = []
        real_executor = ThreadPoolExecutor

        class Recording(real_executor):
            def __init__(self, max_workers=1, **kwargs):
                created.append(max_workers)
                super().__init__(max_workers=max_workers, **kwargs)

        with mock.patch('units.concurrency.ThreadPoolExecutor', Recording):
            map_concurrent(lambda n: n, [1, 2], concurrency=8)
            map_concurrent(lambda n: n, list(range(100)), concurrency=8)
        self.assertEqual(created, [2, 8])

    def test_exception_in_fn_propagates_when_on_error_reraises(self):
        """需要「任一失败就整体失败」时，可以在 on_error 里重新抛出。"""
        def re_raise(item, e):
            raise e

        with self.assertRaises(ValueError):
            map_concurrent(lambda n: (_ for _ in ()).throw(ValueError('x')) if n == 1 else n,
                           [0, 1, 2], on_error=re_raise)


if __name__ == '__main__':
    unittest.main()
