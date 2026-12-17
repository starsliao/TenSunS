"""TTLCache 的单元测试：过期、失效、并发刷新时只取数一次。"""
import os
import sys
import threading
import time
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from units.ttl_cache import TTLCache  # noqa: E402


class TTLCacheTest(unittest.TestCase):
    def test_returns_cached_value_within_ttl(self):
        cache = TTLCache(default_ttl=60)
        calls = []
        loader = lambda: calls.append(1) or 'v'  # noqa: E731
        self.assertEqual(cache.get('k', loader), 'v')
        self.assertEqual(cache.get('k', loader), 'v')
        self.assertEqual(len(calls), 1, '60 秒内第二次读取应命中缓存，不再调用 loader')

    def test_expires_after_ttl(self):
        cache = TTLCache(default_ttl=0.05)
        calls = []
        loader = lambda: calls.append(1) or len(calls)  # noqa: E731
        self.assertEqual(cache.get('k', loader), 1)
        time.sleep(0.08)
        self.assertEqual(cache.get('k', loader), 2, '过期后应重新取数')
        self.assertEqual(cache.get('k', loader), 2, '未过期时沿用新值')
        self.assertEqual(len(calls), 2)

    def test_invalidate_forces_reload(self):
        cache = TTLCache(default_ttl=60)
        calls = []
        loader = lambda: calls.append(1) or len(calls)  # noqa: E731
        cache.get('k', loader)
        cache.invalidate('k')
        self.assertEqual(cache.get('k', loader), 2, '失效后应重新取数')
        cache.get('k', loader)
        cache.invalidate('other')      # 失效别的 key 不影响 'k'
        self.assertEqual(cache.get('k', loader), 2)
        cache.invalidate()             # 不传参数：清空全部
        self.assertEqual(cache.get('k', loader), 3)

    def test_clear_prefix(self):
        cache = TTLCache(default_ttl=60)
        loader = lambda: object()  # noqa: E731
        a1 = cache.get('jobs/a', loader)
        a2 = cache.get('jobs/b', loader)
        b = cache.get('other/c', loader)
        cache.clear_prefix('jobs/')
        self.assertIsNot(cache.get('jobs/a', loader), a1)
        self.assertIsNot(cache.get('jobs/b', loader), a2)
        self.assertIs(cache.get('other/c', loader), b, '前缀不匹配的 key 不应被清除')

    def test_loader_error_is_not_cached(self):
        cache = TTLCache(default_ttl=60)
        state = {'fail': True}

        def loader():
            if state['fail']:
                raise RuntimeError('下游不可用')
            return 'ok'

        with self.assertRaises(RuntimeError):
            cache.get('k', loader)
        state['fail'] = False
        self.assertEqual(cache.get('k', loader), 'ok', '取数失败不应写入缓存，下次应重试')

    def test_concurrent_refresh_calls_loader_once(self):
        """缓存过期瞬间 50 个线程同时读取，loader 只应被调用一次（防止缓存击穿）。"""
        cache = TTLCache(default_ttl=0.02)
        cache.get('k', lambda: 'initial')
        time.sleep(0.04)  # 让缓存过期
        calls = []
        started = threading.Barrier(50)

        def loader():
            calls.append(1)
            time.sleep(0.15)  # 模拟慢速的下游调用
            return 'refreshed'

        results = []

        def worker():
            started.wait()  # 让所有线程尽量同时发起
            results.append(cache.get('k', loader))

        threads = [threading.Thread(target=worker) for _ in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(calls), 1, f'loader 应只被调用一次，实际 {len(calls)} 次')
        self.assertEqual(set(results), {'refreshed'})

    def test_concurrent_error_does_not_deadlock(self):
        """默认不回退旧值：刷新线程的 loader 抛错时，等待的线程各自重试并都收到异常，不死锁。"""
        cache = TTLCache(default_ttl=0.01)
        cache.get('k', lambda: 'old')
        time.sleep(0.03)

        def loader():
            time.sleep(0.01)
            raise RuntimeError('boom')

        errors = []
        values = []

        def worker():
            try:
                values.append(cache.get('k', loader))
            except RuntimeError:
                errors.append(1)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(len(threads), 8)
        self.assertEqual(len(errors), 8, '每个线程都应收到真实的失败，而不是拿到旧值')
        self.assertEqual(values, [])
        self.assertEqual(cache.get('k', lambda: 'fresh', ttl=60), 'fresh', '失败后仍可正常恢复')

    def test_stale_while_error_returns_old_value_on_failure(self):
        """开启 stale_while_error：取数失败时返回上一次成功的结果。"""
        cache = TTLCache(default_ttl=0.01, stale_while_error=True)
        state = {'value': 'v1', 'fail': False}

        def loader():
            if state['fail']:
                raise RuntimeError('下游不可用')
            return state['value']

        self.assertEqual(cache.get('k', loader), 'v1')
        time.sleep(0.03)
        state['fail'] = True
        self.assertEqual(cache.get('k', loader), 'v1', '取数失败时应返回旧值而不是抛异常')
        time.sleep(0.03)
        self.assertEqual(cache.get('k', loader), 'v1', '旧值过期后仍然回退，直到取数恢复')
        state.update(fail=False, value='v2')
        self.assertEqual(cache.get('k', loader), 'v2', '取数恢复后应返回新值')

    def test_stale_without_old_value_still_raises(self):
        """开启 stale_while_error 但从未成功取过数：仍然抛出异常。"""
        cache = TTLCache(default_ttl=60, stale_while_error=True)

        def loader():
            raise RuntimeError('boom')

        with self.assertRaises(RuntimeError):
            cache.get('k', loader)

    def test_stale_while_error_concurrent_all_get_old_value(self):
        """开启 stale_while_error 时，并发线程在下游失败时都拿到旧值，没有异常。"""
        cache = TTLCache(default_ttl=0.01, stale_while_error=True)
        cache.get('k', lambda: 'old')
        time.sleep(0.03)

        def loader():
            time.sleep(0.01)
            raise RuntimeError('boom')

        results, errors = [], []

        def worker():
            try:
                results.append(cache.get('k', loader))
            except RuntimeError:
                errors.append(1)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(errors, [])
        self.assertEqual(results, ['old'] * 8)

    def test_per_call_ttl_override(self):
        cache = TTLCache(default_ttl=60)
        calls = []
        loader = lambda: calls.append(1) or len(calls)  # noqa: E731
        self.assertEqual(cache.get('k', loader, ttl=0.01), 1)
        time.sleep(0.03)
        self.assertEqual(cache.get('k', loader), 2, '单次调用指定的 ttl 生效')

    def test_invalidate_during_refresh_wins(self):
        """取数过程中发生了失效：这次取到的「旧值」不能写回缓存。

        场景：线程 A 在数据被修改之前就发出了读取请求；线程 B 修改数据并让缓存失效；
        然后 A 的响应才回来。如果 A 把它读到的旧值写进缓存，失效就白做了，
        旧值会一直留到过期——调用方以为「写入后立即可见」，实际读到的还是旧值。
        """
        cache = TTLCache(default_ttl=60)
        state = {'value': 'old'}
        started = threading.Event()
        release = threading.Event()

        def slow_loader():
            snapshot = state['value']          # 在数据被修改之前读取
            started.set()
            release.wait(5)                    # 等到缓存被失效之后再返回
            return snapshot

        cache.get('k', lambda: 'initial')
        cache.invalidate('k')
        result = []

        def reader():
            result.append(cache.get('k', slow_loader))

        thread = threading.Thread(target=reader)
        thread.start()
        self.assertTrue(started.wait(5))
        state['value'] = 'new'
        cache.invalidate('k')                  # 模拟「写入后失效」
        release.set()
        thread.join(10)
        self.assertFalse(thread.is_alive())
        # 读请求本身拿到的是它发出时的值，这是 unavoidable 的；但缓存里不能留下这个旧值
        self.assertEqual(cache.get('k', lambda: 'fresh-after-invalidate'), 'fresh-after-invalidate',
                         '失效之后发起的读取必须重新取数，不能命中失效前就在途的旧结果')

    def test_invalidate_all_during_refresh_wins(self):
        """清空全部缓存时同样要挡住在途的旧结果。"""
        cache = TTLCache(default_ttl=60)
        release = threading.Event()
        started = threading.Event()

        def slow_loader():
            started.set()
            release.wait(5)
            return 'stale'

        cache.get('k', lambda: 'initial')
        cache.invalidate()
        thread = threading.Thread(target=lambda: cache.get('k', slow_loader))
        thread.start()
        self.assertTrue(started.wait(5))
        cache.invalidate()
        release.set()
        thread.join(10)
        self.assertEqual(cache.get('k', lambda: 'fresh'), 'fresh')

    def test_refresh_after_invalidate_is_kept(self):
        """失效之后才开始取数的结果是新鲜的，应当正常写入缓存。"""
        cache = TTLCache(default_ttl=60)
        cache.get('k', lambda: 'old')
        cache.invalidate('k')
        self.assertEqual(cache.get('k', lambda: 'new'), 'new')
        self.assertEqual(cache.get('k', lambda: 'should-not-be-called'), 'new')

    def test_stats(self):
        cache = TTLCache(default_ttl=60)
        cache.get('a', lambda: 1)
        cache.get('a', lambda: 1)
        cache.get('b', lambda: 2)
        stats = cache.stats()
        self.assertEqual(stats['size'], 2)
        self.assertEqual(stats['hits'], 1)
        self.assertEqual(stats['misses'], 2)


if __name__ == '__main__':
    unittest.main()
