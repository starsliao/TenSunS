"""gunicorn 入口：启动 Flask 应用与 APScheduler。

关于 worker 数量
----------------
定时任务（APScheduler）运行在进程内，任务的管理接口（views/jobs.py 等）也是直接操作
本进程里的调度器对象。所以本项目**只支持单 worker**：请保持 gunicorn 的 `-w 1`，
通过 `--threads` 来提高并发能力。

下面的文件锁是一种保护：万一被误配成多个 worker（或多副本），它保证同一时刻只有一个
进程真正运行定时任务，避免同一个任务被重复执行（重复调用云 API、重复写 Consul）。
拿不到锁的进程仍然正常提供页面和接口，但定时任务相关的接口会返回明确的错误提示，
而不是悄悄地操作一个并没有在运行的调度器。

注意：这并不等于「支持多 worker」。在多 worker 下任务管理接口无法工作，
因为它需要操作的是另一个进程里的调度器。
"""
import atexit
import logging
import os

logger = logging.getLogger('tensuns.scheduler')

try:
    import fcntl
except ImportError:  # Windows 等非 POSIX 平台没有 fcntl
    fcntl = None

from config import scheduler_lock_file
from manager import app
from views import jobs

_scheduler = None
_lock_handle = None
# 本进程是否负责运行定时任务
scheduler_enabled = False


def _acquire_scheduler_lock(path):
    """尝试获取定时任务的独占锁，返回是否获取成功。

    拿到锁后文件句柄保持打开，进程存活期间锁一直有效；进程退出时由系统自动释放。
    """
    global _lock_handle
    if fcntl is None:
        # 没有文件锁的平台（如本地 Windows 调试）：按单进程部署处理
        return True
    try:
        # 用追加模式打开：它不会截断文件，拿不到锁时不会清掉持锁进程写入的内容
        handle = open(path, 'a+')
    except OSError as e:
        logger.warning("【定时任务】无法打开锁文件 %s：%s。本进程将继续启动定时任务；"
                       "如果是多副本部署，请确认该路径可写，否则任务会被重复执行", path, e)
        return True
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False  # 已有别的进程持有锁
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    _lock_handle = handle  # 必须保持打开，否则锁会失效
    return True


def _start_scheduler():
    global _scheduler, scheduler_enabled
    # 每个进程都创建调度器对象（只是 APScheduler()，不连接任何服务），
    # 这样任务列表等读取接口不会因为对象不存在而报错；它是否真正在运行由 jobs.scheduler_running 标记
    scheduler = jobs.init()
    if not _acquire_scheduler_lock(scheduler_lock_file):
        logger.warning("【定时任务】已有其它进程在运行定时任务（锁文件：%s），"
                       "本进程（pid=%s）不启动定时任务。本项目只支持单 worker，"
                       "请检查 gunicorn 的 -w 参数与副本数", scheduler_lock_file, os.getpid())
        return
    scheduler.init_app(app)
    scheduler.start()
    _scheduler = scheduler
    scheduler_enabled = True
    jobs.mark_scheduler_running()
    atexit.register(lambda: scheduler.shutdown(wait=False))
    logger.info("【定时任务】本进程（pid=%s）负责运行定时任务", os.getpid())


_start_scheduler()
