"""把「对列表里的每一项调用一次外部接口」改成有限并发，减少逐项调用的总耗时。

背景：同步云资源时，有些详情需要按实例逐个查询（例如查每个 ES 实例的详情、
查每个 Kafka 实例的 Topic 数量）。实例较多时，串行调用会明显拖慢同步速度。

注意：
- 并发数不宜过大，否则容易触发云厂商 API 的限流；
  云资源同步代码使用的并发数由配置项 cloud_api_concurrency 控制（1~32，默认 8）。
- 只用于「各项之间互不依赖」的场景。返回结果与输入顺序一一对应，与是否并发无关。
- 某一项失败不会影响其它项：fn 抛出的异常按原样交给 on_error 处理（默认把异常返回）。
"""
from concurrent.futures import ThreadPoolExecutor

# 未显式指定并发数时使用的默认值。
# 本模块是纯工具，不读取配置；需要受配置控制时由调用方传入
# （例如 config.py 的 cloud_api_concurrency，云厂商同步代码就是这样做的）。
DEFAULT_CONCURRENCY = 8
MAX_CONCURRENCY = 32


def _default_concurrency():
    return DEFAULT_CONCURRENCY


def map_concurrent(fn, items, on_error=None, concurrency=None):
    """对 items 中的每一项调用 fn(item)，以有限并发执行。

    :param fn: 取数函数，接收一个 item
    :param items: 输入列表
    :param on_error: fn 抛出异常时的处理函数，接收 (item, 异常)，返回该项的结果；
                     为 None 时把异常对象本身作为该项的结果返回。
                     on_error 自己抛出的异常不会被吞掉：全部任务结束后重新抛出（见下）。
    :param concurrency: 并发数；不传时使用 DEFAULT_CONCURRENCY（8）
    :return: 与 items 顺序一一对应的结果列表
    :raises: on_error 重新抛出异常时，等待全部任务结束后抛出第一个这样的异常。
             需要让某类错误直接导致整体失败时，可以用这个方式。

    items 为空、或并发数为 1 时直接串行执行（不创建线程池）。
    """
    items = list(items)
    if not items:
        return []
    workers = concurrency if concurrency is not None else _default_concurrency()
    if workers <= 1 or len(items) == 1:
        return [_run(fn, item, on_error) for item in items]

    results = [None] * len(items)
    raised = []

    def work(index):
        results[index] = _run(fn, items[index], on_error)

    # 等待全部任务完成后再返回：提交的异常会保存在 future 里，
    # 必须逐个取结果，否则线程池退出时会被静默丢弃
    with ThreadPoolExecutor(max_workers=min(workers, len(items)), thread_name_prefix='cloud-api') as pool:
        futures = [pool.submit(work, index) for index in range(len(items))]
        for future in futures:
            try:
                future.result()
            except BaseException as e:  # noqa: BLE001 - on_error 重新抛出的异常，先记下
                raised.append(e)
    if raised:
        raise raised[0]
    return results


def _run(fn, item, on_error):
    """执行一项。fn 抛异常时交给 on_error 处理；on_error 自己抛出的异常向上传递。"""
    try:
        return fn(item)
    except BaseException as e:  # noqa: BLE001 - 与原来的逐项 try/except 一致，单项失败不中断整体
        if on_error is not None:
            return on_error(item, e)
        return e


def is_error(result):
    """判断某一项的结果是否是「调用失败」（在未提供 on_error 时使用）。"""
    return isinstance(result, BaseException)
