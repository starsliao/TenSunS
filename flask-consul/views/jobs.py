import re

from flask import Blueprint
from flask_restful import reqparse, Resource, Api
from flask_apscheduler import APScheduler
from config import vendors,regions
from units import token_auth,consul_kv
import json
blueprint = Blueprint('jobs',__name__)
api = Api(blueprint)

parser = reqparse.RequestParser()
parser.add_argument('job_id',type=str)
parser.add_argument('job_dict',type=dict)
parser.add_argument('query_dict',type=str)

# 定时任务的函数是以字符串形式登记并保存到 Consul 的，例如 "__main__:tencent_cloud.group"。
# APScheduler 解析它时是按「模块名:属性」去 import 的，所以 "__main__:" 的含义取决于
# 用哪个文件作为主模块启动：用 python manager.py 启动时，manager.py 就是 __main__，
# 它顶层 import 过的云厂商模块都能找到；而用 gunicorn 加载 wsgi:app 启动时，
# __main__ 是 gunicorn 自己的入口，没有这些名字，解析会报
# "module '__main__' has no attribute 'tencent_cloud'"，新增任务返回 500，重启后已保存的任务也恢复不了。
#
# 这里在任务交给 APScheduler 之前，把 "__main__:名字.函数" 翻译成函数真正所在的模块。
# 保存到 Consul 的 func 字段保持原样（仍是 "__main__:..."），与旧数据和 python manager.py 的启动方式兼容。
_JOB_FUNC_PREFIX = re.compile(r'^__main__:([A-Za-z_][A-Za-z0-9_]*)\.')
_JOB_MODULES = {
    # 云厂商模块：units/cloud/<vendor>.py，vendor 与 config.vendors 里的键一致
    'alicloud': 'units.cloud.alicloud',
    'tencent_cloud': 'units.cloud.tencent_cloud',
    'huaweicloud': 'units.cloud.huaweicloud',
    'awscloud': 'units.cloud.awscloud',
    'azurecloud': 'units.cloud.azurecloud',
    # 其它定时任务
    'avd_list': 'units.avd.avd_list',
    'sync_jms': 'units.jms.sync_jms',
}


def resolve_job_func(func):
    """把任务函数的字符串引用转换成不依赖启动方式的形式。非字符串或无法识别的引用原样返回。

    APScheduler 的引用格式是 "模块:属性"，例如 "units.cloud.alicloud:ecs"。
    """
    if not isinstance(func, str):
        return func
    match = _JOB_FUNC_PREFIX.match(func)
    if not match:
        return func
    module = _JOB_MODULES.get(match.group(1))
    if module is None:
        return func
    # match.group(0) 是 "__main__:alicloud." 这一段，后面剩下的是 "ecs" 这样的函数名
    return f'{module}:{func[match.end():]}'


class TenSunSScheduler(APScheduler):
    """APScheduler 的薄封装：登记任务时修正函数引用，见 resolve_job_func 的说明。"""

    def add_job(self, id, func, **kwargs):
        return super().add_job(id, resolve_job_func(func), **kwargs)


def init():
    global Scheduler
    Scheduler = TenSunSScheduler()
    return Scheduler

# 本进程的调度器是否真正在运行。
# 每个进程都会调用 init() 创建 Scheduler 对象（它本身不连接任何服务，没有副作用），
# 但只有拿到文件锁的那个进程才会 start()（见 wsgi.py）。
# 调度器没有运行的进程里，任务的新增/修改/删除/手动运行都不会生效——它们操作的是
# 本进程里一个没有运行的调度器——所以这些操作要明确拒绝，而不是返回「成功」却没有效果。
scheduler_running = False

def mark_scheduler_running():
    global scheduler_running
    scheduler_running = True

SCHEDULER_NOT_RUNNING_MSG = (
    '本进程没有运行定时任务，无法执行该操作。'
    'TenSunS 的定时任务运行在单个进程内，只支持单 worker 部署：'
    '请把 gunicorn 的 -w 参数设为 1，或把副本数缩到 1，然后重试。'
)

class SchedulerNotRunning(Exception):
    """本进程没有运行定时任务（被配置成了多 worker 或多副本）。

    这个异常是在 flask-restful 的 Resource 方法里抛出的，flask-restful 不会把它交给
    Flask 的 @app.errorhandler，而是直接返回 500。它有一个约定：如果异常对象带 data 属性，
    就用 data 作为响应内容。所以这里直接在异常上给出接口统一的错误格式
    （{'code': 50000, 'data': '提示文字'}，前端会显示 data 里的文字）。
    """
    def __init__(self, message=SCHEDULER_NOT_RUNNING_MSG):
        super().__init__(message)
        self.data = {'code': 50000, 'data': message}

def _require_scheduler():
    if not scheduler_running:
        raise SchedulerNotRunning(SCHEDULER_NOT_RUNNING_MSG)

def deljob(jobid):
    _require_scheduler()
    Scheduler.remove_job(jobid)

def modjob_interval(jobid,job_interval):
    _require_scheduler()
    Scheduler.modify_job(jobid,trigger='interval',minutes=job_interval)

def modjob_args(jobid,args):
    _require_scheduler()
    Scheduler.modify_job(jobid,args=args)

def addjob(job_id,job_func,job_args,job_interval):
    _require_scheduler()
    Scheduler.add_job(id=job_id, func=job_func, misfire_grace_time=100, args=job_args, trigger='interval',
                      minutes=job_interval, replace_existing=True)
def runjob(jobid):
    _require_scheduler()
    Scheduler.run_job(jobid)

def getjob(jobid):
    """返回任务对象；本进程的调度器没有运行时返回 None（调用方据此显示「无」）。"""
    if not scheduler_running:
        return None
    return Scheduler.get_job(jobid)

class Jobs(Resource):
    decorators = [token_auth.auth.login_required]
    def get(self):
        args = parser.parse_args()
        query_dict = json.loads(args['query_dict'])
        if query_dict['vendor'] != '':
            query_dict['vendor'] = {v : k for k, v in vendors.items()}[query_dict['vendor']]
        query_set = set({k:v for k,v in query_dict.items() if v != ''}.items())
        job_list = list(consul_kv.get_kv_dict(f'ConsulManager/jobs').values())
        # 任务清单来自 Consul；「下次运行时间」取自本进程的调度器。
        # 调度器没有运行（多 worker 部署）、或某个任务尚未注册进调度器时，这一项显示为「无」
        if scheduler_running:
            job_run_dict = {job.id:job.next_run_time.strftime("%m.%d/%H:%M") for job in Scheduler.get_jobs()}
        else:
            job_run_dict = {}
        job_count_dict = consul_kv.get_kv_dict('ConsulManager/record/jobs')
        jobs = []
        for i in job_list:
            vendor,account,itype = i['id'].split('/')[0:3]
            job_info_dict = {'vendor':vendor,'account':account,'itype':itype}
            if query_set.issubset(job_info_dict.items()):
                pass
            else:
                continue
            region = i['args'][1] if len(i['args']) >= 2 else 'none'
            interval = i['minutes']
            if f'ConsulManager/record/jobs/{i["id"]}' in job_count_dict:
                count = job_count_dict[f'ConsulManager/record/jobs/{i["id"]}']['count']
                runtime = job_count_dict[f'ConsulManager/record/jobs/{i["id"]}']['update']
                on = job_count_dict[f'ConsulManager/record/jobs/{i["id"]}'].get('on',0)
                off = job_count_dict[f'ConsulManager/record/jobs/{i["id"]}'].get('off',0)
            else:
                count = '无'
                runtime = '无'
                on,off = 0,0
            jobs.append({'region':regions[vendor][region],'vendor':vendors[vendor],'account':account,'itype':itype,
                         'interval':interval,'jobid':i['id'],'nextime':job_run_dict.get(i['id'],'无'),'on':on,'off':off,
                         'count':count, 'runtime':runtime})
        vendor_list = sorted(list(set([i['vendor'] for i in jobs])))
        account_list = sorted(list(set([i['account'] for i in jobs])))
        itype_list = sorted(list(set([i['itype'] for i in jobs])))
        return {'code': 20000,'all_jobs':jobs,'vendor_list':vendor_list,'account_list':account_list,'itype_list':itype_list}

    def post(self):
        _require_scheduler()
        args = parser.parse_args()
        job_dict = args['job_dict']
        job_status = job_dict['dialogStatus']
        if job_status == 'create':
            unsupported = {'kafka','es','lightserver'} & set(job_dict.get('restype', []))
            if unsupported and job_dict['vendor'] not in ['alicloud','tencent_cloud','huaweicloud']:
                return {'code': 50000, 'data': 'KAFKA/ES/轻量服务器目前仅支持阿里云、腾讯云、华为云！'}
            ak = job_dict['ak']
            sk = job_dict['sk']
            consul_kv.put_aksk(job_dict['vendor'],job_dict['account'],ak,sk)
            restype = job_dict['restype']
            restype.remove('group')
            proj_job_id = f"{job_dict['vendor']}/{job_dict['account']}/group"
            proj_job_func = f"__main__:{job_dict['vendor']}.group"
            proj_job_args = [job_dict['account']]
            proj_job_interval = int(job_dict['proj_interval'])
            Scheduler.add_job(id=proj_job_id, func=proj_job_func, args=proj_job_args, trigger='interval',
                              minutes=proj_job_interval, replace_existing=True)
            proj_job_dict = {'id':proj_job_id,'func':proj_job_func,'args':proj_job_args,'minutes':proj_job_interval,
                             "trigger": "interval","replace_existing": True}
            Scheduler.run_job(proj_job_id)

            record_dict = consul_kv.get_value(f"ConsulManager/record/jobs/{proj_job_id}")
            if record_dict['status'] == 20000:
                consul_kv.put_kv(f'ConsulManager/jobs/{proj_job_id}',proj_job_dict)
                for res in restype:
                    for reg in job_dict['region']:
                        res_job_id = f"{job_dict['vendor']}/{job_dict['account']}/{res}/{reg}"
                        res_job_func = f"__main__:{job_dict['vendor']}.{res}"
                        if res == 'ecs':
                            res_job_args = [job_dict['account'],reg,job_dict['isextip']]
                        else:
                            res_job_args = [job_dict['account'],reg]
                        res_job_interval = int(job_dict[f'{res}_interval'])
                        Scheduler.add_job(id=res_job_id, func=res_job_func, args=res_job_args, trigger='interval',
                                          minutes=res_job_interval, replace_existing=True)
                        res_job_dict = {'id':res_job_id,'func':res_job_func,'args':res_job_args,'minutes':res_job_interval,
                                        'trigger': 'interval','replace_existing': True}

                        consul_kv.put_kv(f'ConsulManager/jobs/{res_job_id}',res_job_dict)
            else:
                Scheduler.remove_job(proj_job_id)

            exp = consul_kv.get_value(f'ConsulManager/exp/config')
            switch = exp.get('switch',False)
            if switch and record_dict['status'] == 20000:
                vendor = job_dict['vendor']
                account = job_dict['account']
                exp_job_id = f'{vendor}/{account}/exp'
                exp_job_func = f'__main__:{vendor}.exp'
                exp_job_args = [account,exp['collect_days'],exp['notify_days'],exp['notify_amount']]
                exp_job_interval = 60
                Scheduler.add_job(id=exp_job_id, func=exp_job_func, args=exp_job_args, trigger='interval',
                                  minutes=exp_job_interval, replace_existing=True)
                exp_job_dict = {'id':exp_job_id,'func':exp_job_func,'args':exp_job_args,
                                'minutes':exp_job_interval,'trigger': 'interval','replace_existing': True}
                consul_kv.put_kv(f'ConsulManager/exp/jobs/{vendor}/{account}',exp_job_dict)
                runjob(exp_job_id)
            return {'code': record_dict['status'], 'data': f"{record_dict['update']}：{record_dict['msg']}"}
        elif job_status == 'update':
            jobid = job_dict['jobid']
            interval = int(job_dict['interval'])
            Scheduler.modify_job(jobid,trigger='interval',minutes=interval)
            upjob_dict = consul_kv.get_value(f'ConsulManager/jobs/{jobid}')
            upjob_dict['minutes'] = interval
            consul_kv.put_kv(f'ConsulManager/jobs/{jobid}',upjob_dict)
            return {'code': 20000, 'data': '更新成功！'}
        elif job_status == 'run':
            Scheduler.run_job(job_dict['jobid'])
            record_dict = consul_kv.get_value(f"ConsulManager/record/jobs/{job_dict['jobid']}")
            return {'code': record_dict['status'], 'data': f"{record_dict['update']}：{record_dict['msg']}"}

    def delete(self):
        _require_scheduler()
        args = parser.parse_args()
        job_id = args['job_id']
        Scheduler.remove_job(job_id)
        del_job = consul_kv.del_key(f'ConsulManager/jobs/{job_id}')
        if '/group' in job_id and consul_kv.get_value(f'ConsulManager/exp/config').get('switch',False):
            job_id = job_id.replace('/group','/exp')
            Scheduler.remove_job(job_id)
            del_job = consul_kv.del_key(f"ConsulManager/exp/jobs/{job_id.replace('/exp','')}")
            consul_kv.del_key_all(f"ConsulManager/exp/lists/{job_id.replace('/exp','')}")
        return {'code': 20000, 'data': '删除成功！'}

api.add_resource(Jobs, '/api/jobs')
