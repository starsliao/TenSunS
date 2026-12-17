"""gunicorn 入口：启动 Flask 应用与 APScheduler。

多 worker 部署时，每个 worker 进程都会导入本模块。APScheduler 运行在进程内，
如果每个进程都启动调度器，同一个定时任务会被重复执行（重复调用云 API、重复写 Consul）。
这里用文件锁保证：同一时刻只有一个进程启动调度器，其余进程只对外提供 HTTP 服务。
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


def _acquire_scheduler_lock(path):
    """尝试获取调度器的独占锁。

    返回 True 表示本进程可以启动调度器，False 表示已有其它进程持有锁。
    拿到锁后文件句柄保持打开，进程存活期间锁一直有效；进程退出时由系统自动释放。
    """
    global _lock_handle
    if fcntl is None:
        # 无文件锁的平台（如本地 Windows 调试）：视为单进程部署，直接启动调度器
        return True
    try:
        handle = open(path, 'w')
    except OSError as e:
        logger.warning("【调度器】无法打开锁文件 %s：%s，本进程仍启动定时任务", path, e)
        return True
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False  # 已有别的进程持有锁
    handle.truncate(0)
    handle.write(str(os.getpid()))
    handle.flush()
    _lock_handle = handle  # 必须保持打开，否则锁会失效
    return True


def _start_scheduler():
    """启动调度器；拿不到锁的进程会跳过，保证多 worker 时任务只执行一份。"""
    global _scheduler
    if not _acquire_scheduler_lock(scheduler_lock_file):
        logger.warning("【调度器】其它进程已在运行定时任务，本进程（pid=%s）不启动调度器", os.getpid())
        return
    scheduler = jobs.init()
    scheduler.init_app(app)
    scheduler.start()
    _scheduler = scheduler
    atexit.register(lambda: scheduler.shutdown(wait=False))
    logger.info("【调度器】本进程（pid=%s）负责运行定时任务", os.getpid())


_start_scheduler()
