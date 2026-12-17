from flask import Blueprint
from flask_restful import reqparse, Resource, Api
from flask_apscheduler import APScheduler
from config import vendors,regions
from units import token_auth,consul_kv
from .jobs import deljob,addjob,runjob,modjob_interval,modjob_args
import json
from units.config_log import *
blueprint = Blueprint('edit_cloud',__name__)
api = Api(blueprint)

parser = reqparse.RequestParser()
parser.add_argument('vendor',type=str)
parser.add_argument('account',type=str)
parser.add_argument('region',type=str)
parser.add_argument('editJob',type=dict)
class Edit(Resource):
    decorators = [token_auth.auth.login_required]
    def get(self,stype):
        job_list = list(consul_kv.get_kv_dict(f'ConsulManager/jobs').values())
        if stype == 'cloud':
            cloud_dict = {}
            for i in job_list:
                vendor,account = i['id'].split('/')[0:2]
                if vendor in cloud_dict:
                    if account not in cloud_dict[vendor]:
                        cloud_dict[vendor].append(account)
                else:
                    cloud_dict[vendor] = [account]
            return {'code': 20000,'cloud_dict': cloud_dict}
        if stype == 'find':
            args = parser.parse_args()
            vendor = args['vendor']
            account = args['account']
            region = args['region']
            restype = ['group']
            interval = {'proj_interval': 60, 'ecs_interval': 10, 'rds_interval': 20, 'redis_interval': 20, 'kafka_interval': 20, 'es_interval': 20, 'lightserver_interval': 20}
            isextip = False
            for i in job_list:
                if f'{vendor}/{account}/group' == i['id']:
                    interval['proj_interval'] = i['minutes']
                elif f'{vendor}/{account}/ecs/{region}' == i['id']:
                    restype.append('ecs')
                    interval['ecs_interval'] = i['minutes']
                    isextip = i["args"][-1] if len(i["args"]) == 3 else False
                elif f'{vendor}/{account}/rds/{region}' == i['id']:
                    restype.append('rds')
                    interval['rds_interval'] = i['minutes']
                elif f'{vendor}/{account}/redis/{region}' == i['id']:
                    restype.append('redis')
                    interval['redis_interval'] = i['minutes']
                elif f'{vendor}/{account}/kafka/{region}' == i['id']:
                    restype.append('kafka')
                    interval['kafka_interval'] = i['minutes']
                elif f'{vendor}/{account}/es/{region}' == i['id']:
                    restype.append('es')
                    interval['es_interval'] = i['minutes']
                elif f'{vendor}/{account}/lightserver/{region}' == i['id']:
                    restype.append('lightserver')
                    interval['lightserver_interval'] = i['minutes']
            if 'kafka' in restype and vendor not in ['alicloud','tencent_cloud','huaweicloud']:
                restype.remove('kafka')
            if 'es' in restype and vendor not in ['alicloud','tencent_cloud','huaweicloud']:
                restype.remove('es')
            if 'lightserver' in restype and vendor not in ['alicloud','tencent_cloud','huaweicloud']:
                restype.remove('lightserver')
            return {'code': 20000, 'restype': restype, 'interval': interval, 'isextip': isextip}
    def post(self,stype):
        job_list = list(consul_kv.get_kv_dict(f'ConsulManager/jobs').values())
        if stype == 'commit':
            args = parser.parse_args()
            editjob_dict = args['editJob']
            vendor = editjob_dict['vendor']
            account = editjob_dict['account']
            region = editjob_dict['region']
            restype = editjob_dict['restype']
            isextip = editjob_dict['isextip']
            proj_interval = int(editjob_dict['proj_interval'])
            ecs_interval = int(editjob_dict['ecs_interval'])
            rds_interval = int(editjob_dict['rds_interval'])
            redis_interval = int(editjob_dict['redis_interval'])
            kafka_interval = int(editjob_dict['kafka_interval'])
            es_interval = int(editjob_dict['es_interval'])
            lightserver_interval = int(editjob_dict['lightserver_interval'])
            logger.info(f'{editjob_dict}')
            if ('kafka' in restype or 'es' in restype or 'lightserver' in restype) and vendor not in ['alicloud','tencent_cloud','huaweicloud']:
                return {'code': 50000, 'data': 'KAFKA/ES/轻量服务器目前仅支持阿里云、腾讯云、华为云！'}
            if editjob_dict['akskswitch']:
                ak = editjob_dict['ak']
                sk = editjob_dict['sk']
                consul_kv.put_aksk(editjob_dict['vendor'],editjob_dict['account'],ak,sk)

            jobgroup = [x for x in job_list if x['id'] == f'{vendor}/{account}/group'][0]
            if proj_interval != jobgroup['minutes']:
                jobgroup['minutes'] = proj_interval
                jobid = f'{vendor}/{account}/group'
                consul_kv.put_kv(f'ConsulManager/jobs/{jobid}',jobgroup)
                modjob_interval(jobid,proj_interval)

            ecs_jobid = f'{vendor}/{account}/ecs/{region}'
            rds_jobid = f'{vendor}/{account}/rds/{region}'
            redis_jobid = f'{vendor}/{account}/redis/{region}'
            kafka_jobid = f'{vendor}/{account}/kafka/{region}'
            es_jobid = f'{vendor}/{account}/es/{region}'
            lightserver_jobid = f'{vendor}/{account}/lightserver/{region}'
            if 'ecs' in restype:
                isecs = [x for x in job_list if x['id'] == f'{vendor}/{account}/ecs/{region}']
                if len(isecs) == 1:
                    if ecs_interval != isecs[0]['minutes']:
                        isecs[0]['minutes'] = ecs_interval
                        consul_kv.put_kv(f'ConsulManager/jobs/{ecs_jobid}',isecs[0])
                        modjob_interval(ecs_jobid,ecs_interval)

                    if len(isecs[0]['args']) != 3 or isextip != isecs[0]['args'][2]:
                        try:
                            isecs[0]['args'][2] = isextip
                        except:
                            isecs[0]['args'].append(isextip)
                        consul_kv.put_kv(f'ConsulManager/jobs/{ecs_jobid}',isecs[0])
                        modjob_args(ecs_jobid,isecs[0]['args'])
                else:
                    job_func = f"__main__:{vendor}.ecs"
                    job_args = [account,region,isextip]
                    job_interval = ecs_interval
                    addjob(ecs_jobid, job_func, job_args, job_interval)      
                    job_dict = {'id':ecs_jobid,'func':job_func,'args':job_args,'minutes':job_interval,
                                "trigger": "interval","replace_existing": True}
                    consul_kv.put_kv(f'ConsulManager/jobs/{ecs_jobid}',job_dict)
            else:
                try:
                    consul_kv.del_key(f'ConsulManager/jobs/{ecs_jobid}')
                    deljob(ecs_jobid)
                except:
                    pass        

            if 'rds' in restype:
                isrds = [x for x in job_list if x['id'] == f'{vendor}/{account}/rds/{region}']
                if len(isrds) == 1:
                    if rds_interval != isrds[0]['minutes']:
                        isrds[0]['minutes'] = rds_interval
                        consul_kv.put_kv(f'ConsulManager/jobs/{rds_jobid}',isrds[0])
                        modjob_interval(rds_jobid,rds_interval)
                else:
                    job_func = f"__main__:{vendor}.rds"
                    job_args = [account,region]
                    job_interval = rds_interval
                    addjob(rds_jobid, job_func, job_args, job_interval)
                    job_dict = {'id':rds_jobid,'func':job_func,'args':job_args,'minutes':job_interval,
                                "trigger": "interval","replace_existing": True}
                    consul_kv.put_kv(f'ConsulManager/jobs/{rds_jobid}',job_dict)
            else:
                try:
                    consul_kv.del_key(f'ConsulManager/jobs/{rds_jobid}')
                    deljob(rds_jobid)
                except:
                    pass

            if 'redis' in restype:
                isredis = [x for x in job_list if x['id'] == f'{vendor}/{account}/redis/{region}']
                if len(isredis) == 1:
                    if redis_interval != isredis[0]['minutes']:
                        isredis[0]['minutes'] = redis_interval
                        consul_kv.put_kv(f'ConsulManager/jobs/{redis_jobid}',isredis[0])
                        modjob_interval(redis_jobid,redis_interval)
                else:
                    job_func = f"__main__:{vendor}.redis"
                    job_args = [account,region]
                    job_interval = redis_interval
                    addjob(redis_jobid, job_func, job_args, job_interval)
                    job_dict = {'id':redis_jobid,'func':job_func,'args':job_args,'minutes':job_interval,
                                "trigger": "interval","replace_existing": True}
                    consul_kv.put_kv(f'ConsulManager/jobs/{redis_jobid}',job_dict)
            else:
                try:
                    consul_kv.del_key(f'ConsulManager/jobs/{redis_jobid}')
                    deljob(redis_jobid)
                except:
                    pass


            if 'kafka' in restype:
                iskafka = [x for x in job_list if x['id'] == f'{vendor}/{account}/kafka/{region}']
                if len(iskafka) == 1:
                    if kafka_interval != iskafka[0]['minutes']:
                        iskafka[0]['minutes'] = kafka_interval
                        consul_kv.put_kv(f'ConsulManager/jobs/{kafka_jobid}',iskafka[0])
                        modjob_interval(kafka_jobid,kafka_interval)
                else:
                    job_func = f"__main__:{vendor}.kafka"
                    job_args = [account,region]
                    job_interval = kafka_interval
                    addjob(kafka_jobid, job_func, job_args, job_interval)
                    job_dict = {'id':kafka_jobid,'func':job_func,'args':job_args,'minutes':job_interval,
                                "trigger": "interval","replace_existing": True}
                    consul_kv.put_kv(f'ConsulManager/jobs/{kafka_jobid}',job_dict)
            else:
                try:
                    consul_kv.del_key(f'ConsulManager/jobs/{kafka_jobid}')
                    deljob(kafka_jobid)
                except:
                    pass


            if 'es' in restype:
                ises = [x for x in job_list if x['id'] == f'{vendor}/{account}/es/{region}']
                if len(ises) == 1:
                    if es_interval != ises[0]['minutes']:
                        ises[0]['minutes'] = es_interval
                        consul_kv.put_kv(f'ConsulManager/jobs/{es_jobid}',ises[0])
                        modjob_interval(es_jobid,es_interval)
                else:
                    job_func = f"__main__:{vendor}.es"
                    job_args = [account,region]
                    job_interval = es_interval
                    addjob(es_jobid, job_func, job_args, job_interval)
                    job_dict = {'id':es_jobid,'func':job_func,'args':job_args,'minutes':job_interval,
                                "trigger": "interval","replace_existing": True}
                    consul_kv.put_kv(f'ConsulManager/jobs/{es_jobid}',job_dict)
            else:
                try:
                    consul_kv.del_key(f'ConsulManager/jobs/{es_jobid}')
                    deljob(es_jobid)
                except:
                    pass


            if 'lightserver' in restype:
                islightserver = [x for x in job_list if x['id'] == f'{vendor}/{account}/lightserver/{region}']
                if len(islightserver) == 1:
                    if lightserver_interval != islightserver[0]['minutes']:
                        islightserver[0]['minutes'] = lightserver_interval
                        consul_kv.put_kv(f'ConsulManager/jobs/{lightserver_jobid}',islightserver[0])
                        modjob_interval(lightserver_jobid,lightserver_interval)
                else:
                    job_func = f"__main__:{vendor}.lightserver"
                    job_args = [account,region]
                    job_interval = lightserver_interval
                    addjob(lightserver_jobid, job_func, job_args, job_interval)
                    job_dict = {'id':lightserver_jobid,'func':job_func,'args':job_args,'minutes':job_interval,
                                "trigger": "interval","replace_existing": True}
                    consul_kv.put_kv(f'ConsulManager/jobs/{lightserver_jobid}',job_dict)
            else:
                try:
                    consul_kv.del_key(f'ConsulManager/jobs/{lightserver_jobid}')
                    deljob(lightserver_jobid)
                except:
                    pass

            return {'code': 20000, 'data': f'{vendor}/{account}/{region}：编辑成功！'}
api.add_resource(Edit, '/api/edit/<stype>')
