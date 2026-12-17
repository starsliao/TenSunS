#!/usr/bin/env python3
from flask import Flask, Request, request
from flask_cors import CORS
from units import consul_kv,consul_manager
import uuid,sys
from units.config_log import *
from config import cors_origins, audit_log

if consul_manager.get_consul_ver() == False:
    sys.exit("请求consul异常, 程序退出.")

skey_path = 'ConsulManager/assets/secret/'
if consul_kv.get_kv_dict(skey_path + 'skey') == {}:
    from datetime import datetime
    now = datetime.strftime(datetime.now(), '%Y-%m-%d_%H-%M-%S')
    skeyuid = ''.join(str(uuid.uuid4()).split('-'))
    consul_kv.put_kv(skey_path + 'skey',{'sk':skeyuid})
    consul_kv.put_kv(f'{skey_path}bak-skey{now}',{'sk':skeyuid})
    logger.warning(f"【初始化SKey完成】")        

from views import login, blackbox, consul, jobs, nodes, selfnode, selfrds, selfredis, selfkafka, selfes, avd, exp, jms, edit_cloud, ldap, rds, redis, kafka, es, lightserver, sd
from views.prom import cloud_metrics
from units.cloud import huaweicloud,alicloud,tencent_cloud,awscloud
from units.avd import avd_list
from units.jms import sync_jms

class LenientJsonRequest(Request):
    # flask-restful 的 reqparse 对每个参数都会访问 request.json。
    # Flask 3 对非 JSON 请求不再静默返回 None 而是抛异常（会导致普通 GET 接口全部 400），
    # 这里恢复 Flask 2 的宽松行为，使项目里的 21 处 reqparse 无需改动即可在 Flask 3 下工作。
    def get_json(self, force=False, silent=False, cache=True):
        return super().get_json(force=force, silent=True, cache=cache)


app = Flask(__name__)
app.request_class = LenientJsonRequest
# 中文 JSON 直接输出，不转义成 \\uXXXX（Flask 3 移除了 JSON_AS_ASCII 配置项）
app.json.ensure_ascii = False

# 跨域：仅在显式配置了来源白名单（环境变量 cors_origins）时才启用
if cors_origins:
    CORS(app, origins=cors_origins, supports_credentials=True)

@app.before_request
def audit_write_requests():
    """写接口审计日志：只记录方法、路径、来源 IP 与是否带认证头，不记录请求体和 token 值。"""
    if not audit_log or request.method not in ('POST', 'PUT', 'DELETE', 'PATCH'):
        return
    has_token = bool(request.headers.get('X-Token') or request.headers.get('Authorization'))
    client_ip = request.headers.get('X-Forwarded-For', '').split(',')[0].strip() or (request.remote_addr or '')
    logger.info(f"【审计】{request.method} {request.path} 来源={client_ip} 认证={'是' if has_token else '否'}")

app.register_blueprint(login.blueprint)
app.register_blueprint(blackbox.blueprint)
app.register_blueprint(consul.blueprint)
app.register_blueprint(jobs.blueprint)
app.register_blueprint(nodes.blueprint)
app.register_blueprint(selfnode.blueprint)
app.register_blueprint(selfrds.blueprint)
app.register_blueprint(selfredis.blueprint)
app.register_blueprint(avd.blueprint)
app.register_blueprint(exp.blueprint)
app.register_blueprint(jms.blueprint)
app.register_blueprint(edit_cloud.blueprint)
app.register_blueprint(cloud_metrics.blueprint)
app.register_blueprint(ldap.blueprint)
app.register_blueprint(rds.blueprint)
app.register_blueprint(redis.blueprint)
app.register_blueprint(kafka.blueprint)
app.register_blueprint(es.blueprint)
app.register_blueprint(lightserver.blueprint)
app.register_blueprint(selfkafka.blueprint)
app.register_blueprint(selfes.blueprint)
app.register_blueprint(sd.blueprint)

class Config(object):
    JOBS = []
    SCHEDULER_API_ENABLED = True

ecs_jobs = consul_kv.get_kv_dict('ConsulManager/jobs')
avd_jobs = consul_kv.get_kv_dict('ConsulManager/avd/jobs')
exp_jobs = consul_kv.get_kv_dict('ConsulManager/exp/jobs')
jms_jobs = consul_kv.get_kv_dict('ConsulManager/jms/jobs')
init_jobs = { **ecs_jobs, **avd_jobs, **exp_jobs, **jms_jobs }

if init_jobs is not None:
    for k,v in init_jobs.items():
        logger.info(f"初始化任务：{k}：{v['args']}，{v['minutes']}m")
    Config.JOBS = init_jobs.values()

app.config.from_object(Config())

if __name__ == "__main__":    
    scheduler = jobs.init()
    scheduler.init_app(app)
    scheduler.start()
    app.run(host="0.0.0.0", port=2026)
