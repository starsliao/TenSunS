"""带过期时间的进程内缓存。

用途：
- Consul 里不常变、但会被高频读取的数据（如任务列表），减少对 Consul 的重复请求
- 需要调用外部接口（云监控 API）才能得到的结果，避免每次请求都实时调用

说明：
- 缓存只在单个进程内有效。本项目默认单 worker 部署，各线程共用同一份缓存；
  多 worker 或多副本部署时每个进程各有一份，最多多刷新几次，结果不受影响。
- 刷新时加了锁：同一时刻同一个 key 只有一个线程去取数据，其余线程等待结果，
  避免缓存过期瞬间大量请求同时打到下游（缓存击穿）。
"""
import threading
import time

_UNSET = object()


class Entry:
    """loader 可以用它指定本次结果的缓存时间（不用时使用调用方传入的 ttl）。"""
    __slots__ = ('value', 'ttl')

    def __init__(self, value, ttl):
        self.value = value
        self.ttl = ttl


class TTLCache:
    def __init__(self, default_ttl, stale_while_error=False):
        """
        :param default_ttl: 默认过期时间（秒）
        :param stale_while_error: 取数失败时是否返回过期的旧值。
            关闭（默认）：loader 的异常原样抛给调用方，行为最诚实；
            开启：返回上一次成功的结果（没有旧值时仍抛异常），适合「旧数据好过没数据」的场景，
                  例如 Prometheus 指标接口，下游云 API 偶发失败时继续提供上一份数据。
        """
        self.default_ttl = default_ttl
        self.stale_while_error = stale_while_error
        self._data = {}          # key -> (过期时间戳, 值)
        self._lock = threading.Lock()
        self._refreshing = {}    # key -> threading.Event，用于让并发请求等待同一次刷新
        # 失效的「代次」：每次失效都会加一。取数线程在开始取数时记下当时的代次，
        # 写回缓存时如果代次变了，说明取数期间发生过失效，这次读到的可能是旧值，不写回。
        self._generation = 0
        self.hits = 0
        self.misses = 0

    def _fetch(self, key, loader, ttl, generation):
        """取数并写入缓存。失败时按 stale_while_error 决定是返回旧值还是抛出异常。

        注意：这里不碰 _refreshing。刷新标记由发起刷新的调用点持有并负责释放，
        等待方在那一轮没拿到结果后也会调用本方法自行取数，那时它并不持有标记。
        """
        try:
            value = loader()
        except BaseException:
            if self.stale_while_error:
                with self._lock:
                    entry = self._data.get(key)
                if entry is not None:
                    # 保留原来的过期时间：下次读取仍会重试取数
                    return entry[1]
            raise
        # loader 可以返回 Entry(value, ttl) 来为这一次的结果单独指定缓存时间
        # （例如「键不存在」只缓存 1 秒，而正常数据按默认时间缓存）
        if isinstance(value, Entry):
            ttl, value = value.ttl, value.value
        with self._lock:
            if self._generation != generation:
                # 取数期间缓存被失效过：这次读到的值可能已经是旧的，不写回。
                # 本次调用仍把它返回给调用方（那是它发出请求时的数据），
                # 但下一次读取会重新取数，不会命中这个在途的旧结果。
                return value
            self._data[key] = (time.monotonic() + ttl, value)
        return value

    def _release(self, key):
        """结束一次刷新：唤醒所有在等待的线程。"""
        with self._lock:
            self._refreshing.pop(key, None).set()

    def get(self, key, loader, ttl=None):
        """读取缓存；未命中或已过期时调用 loader() 取数并写入缓存。

        loader() 抛出异常时，失败的结果不会写入缓存：
        - stale_while_error 关闭：异常原样抛出；
        - stale_while_error 开启：返回上一次成功的结果（保留原来的过期时间，下次仍会重试）。
        """
        ttl = self.default_ttl if ttl is None else ttl
        now = time.monotonic()
        with self._lock:
            entry = self._data.get(key)
            if entry is not None and entry[0] > now:
                self.hits += 1
                return entry[1]
            self.misses += 1
            wait_for = self._refreshing.get(key)   # 已有线程在刷新：在锁外等它完成
            if wait_for is None:
                self._refreshing[key] = threading.Event()   # 由当前线程负责刷新
            generation = self._generation           # 记下取数开始时的代次

        if wait_for is None:
            try:
                return self._fetch(key, loader, ttl, generation)
            finally:
                self._release(key)

        wait_for.wait()
        with self._lock:
            entry = self._data.get(key)
            current_generation = self._generation
        if entry is not None and entry[0] > time.monotonic() and current_generation == generation:
            return entry[1]
        # 那一轮刷新没有留下可用的结果（失败、写入后立刻又过期，或中途发生过失效）：
        # 由当前线程自己取一次，保证每个调用方都得到明确的结果。
        return self._fetch(key, loader, ttl, current_generation)

    def _bump_generation(self):
        self._generation += 1

    def invalidate(self, *keys):
        """让指定 key 失效；不传 key 时清空全部缓存。"""
        with self._lock:
            self._bump_generation()
            if keys:
                for key in keys:
                    self._data.pop(key, None)
            else:
                self._data.clear()

    def invalidate_if(self, predicate):
        """让所有满足 predicate(key) 的缓存项失效。"""
        with self._lock:
            self._bump_generation()
            for key in [k for k in self._data if predicate(k)]:
                del self._data[key]

    def clear_prefix(self, prefix):
        """让所有以 prefix 开头的 key 失效。"""
        with self._lock:
            self._bump_generation()
            for key in [k for k in self._data if k.startswith(prefix)]:
                del self._data[key]

    def stats(self):
        with self._lock:
            return {'size': len(self._data), 'hits': self.hits, 'misses': self.misses}
