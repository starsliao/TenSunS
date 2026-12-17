from tencentcloud.common import credential
from tencentcloud.common.profile.client_profile import ClientProfile
from tencentcloud.common.profile.http_profile import HttpProfile
from tencentcloud.common.exception.tencent_cloud_sdk_exception import TencentCloudSDKException

import sys,datetime,hashlib,json,traceback
#sys.path.append("..")
#import consul_kv,sync_ecs
from units import consul_kv
from units.cloud import sync_ecs,sync_rds,sync_redis,sync_kafka,sync_es,sync_lightserver,notify
from units.config_log import *

_CST = datetime.timezone(datetime.timedelta(hours=8))

def _iso_date_cst(value):
    """将腾讯云返回的 ISO8601 UTC 时间转换为北京时间日期，解析失败时回退原始日期。"""
    if not value:
        return ''
    try:
        dt = datetime.datetime.fromisoformat(value.replace('Z', '+00:00'))
        return dt.astimezone(_CST).strftime('%Y-%m-%d')
    except Exception:
        return value.split('T')[0].split(' ')[0]

def exp(account,collect_days,notify_days,notify_amount):
    from tencentcloud.billing.v20180709 import billing_client, models
    ak,sk = consul_kv.get_aksk('tencent_cloud',account)
    exp_dict = {}
    isnotify_list = consul_kv.get_keys_list(f'ConsulManager/exp/isnotify/tencent_cloud/{account}')
    isnotify_list = [i.split('/')[-1] for i in isnotify_list]
    notify_dict = {}
    amount_dict = {}
    try:
        ecs_list = consul_kv.get_services_meta(f'tencent_cloud_{account}_ecs').get('ecs_list',[])
        now = datetime.datetime.now()
        for i in [x for x in ecs_list if x['exp'] != '按量']:
            exp_day = datetime.datetime.strptime(i['exp'], '%Y-%m-%d')
            notify_id = hashlib.md5(str(i).encode(encoding='UTF-8')).hexdigest()
            if (exp_day - now).days <= collect_days:
                exp_dict[i['iid']] = {'Region':i['region'],'Product':i['os'],'Name':i['name'],
                    'EndTime':i['exp'],'Ptype':i['cpu']+i['mem'],'Group':i['group'],'notify_id':notify_id}
            if (exp_day - now).days <= notify_days and i['iid'] in exp_dict and notify_id not in isnotify_list:
                notify_dict[i['iid']] = exp_dict[i['iid']]
        consul_kv.put_kv(f'ConsulManager/exp/lists/tencent_cloud/{account}/exp', exp_dict)

        cred = credential.Credential(ak, sk)
        httpProfile = HttpProfile()
        httpProfile.endpoint = "billing.tencentcloudapi.com"

        clientProfile = ClientProfile()
        clientProfile.httpProfile = httpProfile
        client = billing_client.BillingClient(cred, "", clientProfile)

        req = models.DescribeAccountBalanceRequest()
        params = {}
        req.from_json_string(json.dumps(params))

        amount = client.DescribeAccountBalance(req).RealBalance/100
        consul_kv.put_kv(f'ConsulManager/exp/lists/tencent_cloud/{account}/amount',{'amount':amount})
        if amount < notify_amount:
            amount_dict = {'amount':amount}
        exp_config = consul_kv.get_value('ConsulManager/exp/config')
        wecomwh = exp_config.get('wecomwh','')
        dingdingwh = exp_config.get('dingdingwh','')
        feishuwh = exp_config.get('feishuwh','')
        isatall = exp_config.get('isatall', True)
        if notify_dict != {}:
            msg = [f'### 腾讯云账号 {account}：\n### 以下资源到期日小于 {notify_days} 天：']
            for k,v in notify_dict.items():
                msg.append(f"- {v['Region']}：{v['Product']}：{v['Group']}：{v['Name']}：<font color=\"#ff0000\">{v['EndTime']}</font>")
            content = '\n'.join(msg)
            if exp_config['switch'] and exp_config.get('wecom',False):
                notify.wecom(wecomwh,content)
            if exp_config['switch'] and exp_config.get('dingding',False):
                notify.dingding(dingdingwh,content,isatall)
            if exp_config['switch'] and exp_config.get('feishu',False):
                title = '腾讯云资源到期通知'
                md = content
                notify.feishu(feishuwh,title,md,isatall)
        if amount_dict != {}:
            content = f'### 腾讯云账号 {account}：\n### 可用余额：<font color=\"#ff0000\">{amount}</font> 元'
            if exp_config['switch'] and exp_config.get('wecom',False):
                notify.wecom(wecomwh,content)
            if exp_config['switch'] and exp_config.get('dingding',False):
                notify.dingding(dingdingwh,content,isatall)
            if exp_config['switch'] and exp_config.get('feishu',False):
                title = '腾讯云余额不足通知'
                md = content
                notify.feishu(feishuwh,title,md,isatall)
    except TencentCloudSDKException as e:
        logger.error(f'{e}\n{traceback.format_exc()}')

def group(account):
    from tencentcloud.dcdb.v20180411 import dcdb_client, models
    ak,sk = consul_kv.get_aksk('tencent_cloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    try:
        cred = credential.Credential(ak, sk)
        httpProfile = HttpProfile()
        httpProfile.endpoint = "dcdb.tencentcloudapi.com"
        clientProfile = ClientProfile()
        clientProfile.httpProfile = httpProfile
        client = dcdb_client.DcdbClient(cred, "ap-guangzhou", clientProfile)
        req = models.DescribeProjectsRequest()
        params = {}
        req.from_json_string(json.dumps(params))
        proj_list = client.DescribeProjects(req).Projects

        group_dict = {i.ProjectId:i.Name for i in proj_list}
        consul_kv.put_kv(f'ConsulManager/assets/tencent_cloud/group/{account}',group_dict)
        count = len(group_dict)
        data = {'count':count,'update':now,'status':20000,'msg':f'同步资源组成功！总数：{count}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/group', data)
        logger.info(f'【JOB】===>tencent_cloud_group {account} {data}')
    except TencentCloudSDKException as err:
        logger.error(f'{err}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/tencent_cloud/{account}/group')
        if data == {}:
            data = {'count':'无','update':f'失败','status':50000,'msg':str(err)}
        else:
            data['update'] = f'失败'
            data['msg'] = str(err)
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/group', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/group', data)

def ecs(account,region,isextip=False):
    from tencentcloud.cvm.v20170312 import cvm_client, models
    ak,sk = consul_kv.get_aksk('tencent_cloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/tencent_cloud/group/{account}')
    try:
        cred = credential.Credential(ak, sk)
        httpProfile = HttpProfile()
        httpProfile.endpoint = "cvm.tencentcloudapi.com"

        clientProfile = ClientProfile()
        clientProfile.httpProfile = httpProfile
        client = cvm_client.CvmClient(cred, region, clientProfile)
        req = models.DescribeInstancesRequest()
        offset = 0
        total = 0
        ecs_dict = {}
        ecs_list_temp = []
        while offset <= total:
            params = {"Offset": offset, "Limit": 100}
            req.from_json_string(json.dumps(params))
            resp = client.DescribeInstances(req)
            ecs_list = resp.InstanceSet
            ecs_list_temp.extend(ecs_list)
            total = resp.TotalCount
            ecs_dict_temp = {i.InstanceId:{'name':i.InstanceName,'group':group_dict.get(str(i.Placement.ProjectId),'无'),
                'ostype': 'windows' if 'win' in (i.OsName or '').lower() else 'linux',
                'status': i.InstanceState, 'region': region, 'ip':(i.PrivateIpAddresses or [''])[0],
                'cpu': f'{i.CPU}核','mem': f'{i.Memory}GB',
                'exp': '按量' if not i.ExpiredTime or '0000-00-00' in i.ExpiredTime else i.ExpiredTime.split('T')[0],'ecstag': [] if i.Tags is None else i.Tags
                } for i in ecs_list}
            offset = offset + 100
            ecs_dict.update(ecs_dict_temp)

        if isextip:
            for i in ecs_list_temp:
                try:
                    if i.PublicIpAddresses:
                        ecs_dict[i.InstanceId]['ip'] = i.PublicIpAddresses[0]
                    else:
                        pass
                except:
                    pass

        count = len(ecs_dict)
        off,on = sync_ecs.w2consul('tencent_cloud',account,region,ecs_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'ECS同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/ecs/{region}', data)
        logger.info(f'【JOB】===>tencent_cloud_ecs {account} {region} {data}')
    except TencentCloudSDKException as err:
        logger.error(f'{err}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/tencent_cloud/{account}/ecs/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败','status':50000,'msg':str(err)}
        else:
            data['update'] = f'失败'
            data['msg'] = str(err)
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/ecs/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/ecs/{region}', data)

def rds(account,region):
    from tencentcloud.cdb.v20170320 import cdb_client, models
    ak,sk = consul_kv.get_aksk('tencent_cloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/tencent_cloud/group/{account}')
    try:
        cred = credential.Credential(ak, sk)
        httpProfile = HttpProfile()
        httpProfile.endpoint = "cdb.tencentcloudapi.com"

        clientProfile = ClientProfile()
        clientProfile.httpProfile = httpProfile
        client = cdb_client.CdbClient(cred, region, clientProfile)
        req = models.DescribeDBInstancesRequest()
        params = {"Limit": 2000}
        req.from_json_string(json.dumps(params))
        resp = client.DescribeDBInstances(req)
        rds_list = resp.Items
        total = resp.TotalCount
        rds_dict = {i.InstanceId:{'name':i.InstanceName,
                             'domain':i.Vip,
                             'ip':i.Vip,
                             'port':i.Vport,
                             'region':region,
                             'group':group_dict.get(str(i.ProjectId),'无'),
                             'status': '运行中' if i.Status == 1 else '非运行中',
                             'itype':{1:'主实例',2:'灾备实例',3:'只读实例'}[i.InstanceType],
                             'ver':i.EngineVersion,
                             'exp': '按量' if i.DeadlineTime == "0000-00-00 00:00:00" else i.DeadlineTime.split(' ')[0],
                             'cpu':f"{i.Cpu}核",
                             'mem':f"{round(i.Memory/1024)}GB",
                             'disk':f"{i.Volume}GB"
                            } for i in rds_list}
        count = len(rds_dict)
        off,on = sync_rds.w2consul('tencent_cloud',account,region,rds_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'rds同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/rds/{region}', data)
        logger.info(f'【JOB】===>tencent_cloud_rds {account} {region} {data}')
    except TencentCloudSDKException as err:
        logger.error(f'{err}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/tencent_cloud/{account}/rds/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败','status':50000,'msg':str(err)}
        else:
            data['update'] = f'失败'
            data['msg'] = str(err)
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/rds/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/rds/{region}', data)

def redis(account,region):
    from tencentcloud.redis.v20180412 import redis_client, models
    ak,sk = consul_kv.get_aksk('tencent_cloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/tencent_cloud/group/{account}')
    try:
        cred = credential.Credential(ak, sk)
        httpProfile = HttpProfile()
        httpProfile.endpoint = "redis.tencentcloudapi.com"

        clientProfile = ClientProfile()
        clientProfile.httpProfile = httpProfile
        client = redis_client.RedisClient(cred, region, clientProfile)
        req = models.DescribeInstancesRequest()
        params = {"Limit": 1000}
        req.from_json_string(json.dumps(params))
        resp = client.DescribeInstances(req)
        redis_list = resp.InstanceSet
        total = resp.TotalCount
        redis_dict = {i.InstanceId:{'name':i.InstanceName,
                             'domain':i.WanIp,
                             'ip':i.WanIp,
                             'port':i.Port,
                             'region':region,
                             'group':group_dict.get(str(i.ProjectId),'无'),
                             'status': '运行中' if i.Status == 2 else '非运行中',
                             'itype':{2:'主从', 3:'主从', 4:'集群', 5:'单机', 6:'主从', 7:'集群', 8:'主从', 9:'集群', 15:'主从', 16:'集群', 17:'主从', 18:'集群'}.get(i.Type,i.Type),
                             'ver':i.CurrentRedisVersion,
                             'exp': '按量' if i.DeadlineTime == "0000-00-00 00:00:00" else i.DeadlineTime.split(' ')[0],
                             'mem':f"{i.Size}MB",
                            } for i in redis_list}
        count = len(redis_dict)
        off,on = sync_redis.w2consul('tencent_cloud',account,region,redis_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'redis同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/redis/{region}', data)
        logger.info(f'【JOB】===>tencent_cloud_redis {account} {region} {data}')
    except TencentCloudSDKException as err:
        logger.error(f'{err}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/tencent_cloud/{account}/redis/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败','status':50000,'msg':str(err)}
        else:
            data['update'] = f'失败'
            data['msg'] = str(err)
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/redis/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/redis/{region}', data)

def kafka(account,region):
    from tencentcloud.ckafka.v20190819 import ckafka_client, models
    ak,sk = consul_kv.get_aksk('tencent_cloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    try:
        cred = credential.Credential(ak, sk)
        httpProfile = HttpProfile()
        httpProfile.endpoint = "ckafka.tencentcloudapi.com"

        clientProfile = ClientProfile()
        clientProfile.httpProfile = httpProfile
        client = ckafka_client.CkafkaClient(cred, region, clientProfile)
        offset = 0
        total = 0
        kafka_list = []
        while offset <= total:
            req = models.DescribeInstancesDetailRequest()
            params = {"Offset": offset, "Limit": 20}
            req.from_json_string(json.dumps(params))
            resp = client.DescribeInstancesDetail(req)
            result = resp.Result
            instance_list = result.InstanceList if result else None
            if instance_list:
                kafka_list.extend(instance_list)
            total = (result.TotalCount if result else 0) or 0
            if not instance_list:
                break
            offset = offset + 20

        kafka_dict = {}
        for i in kafka_list:
            if not i.InstanceId:
                continue
            group = '无'
            for tag in (i.Tags or []):
                if tag.TagKey in ('project','Project','项目'):
                    group = tag.TagValue or '无'
                    break
            expire = '按量'
            if i.ExpireTime and i.ExpireTime > 0:
                expire = datetime.datetime.fromtimestamp(i.ExpireTime, tz=_CST).strftime('%Y-%m-%d')
            kafka_dict[i.InstanceId] = {
                'name': i.InstanceName,
                'domain': i.Vip or '',
                'ip': i.Vip or '',
                'port': i.Vport or '9092',
                'region': region,
                'group': group,
                'status': '运行中' if i.Status == 1 else '非运行中',
                'itype': {'standard':'标准版','profession':'专业版','premium':'高级版'}.get(i.InstanceType, i.InstanceType or '未知'),
                'ver': i.Version or '',
                'exp': expire,
                'bandwidth': f"{i.Bandwidth}Mbps" if i.Bandwidth is not None else '无',
                'disk': f"{i.DiskSize}GB" if i.DiskSize is not None else '无',
                'topicnum': i.TopicNum if i.TopicNum is not None else 0,
                'vpc': i.VpcId or '',
                'subnet': i.SubnetId or '',
                'healthy': {1:'健康',2:'告警',3:'异常'}.get(i.Healthy, i.Healthy if i.Healthy is not None else ''),
                'healthmsg': i.HealthyMessage or ''
            }
        count = len(kafka_dict)
        off,on = sync_kafka.w2consul('tencent_cloud',account,region,kafka_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'kafka同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/kafka/{region}', data)
        logger.info(f'【JOB】===>tencent_cloud_kafka {account} {region} {data}')
    except TencentCloudSDKException as err:
        logger.error(f'{err}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/tencent_cloud/{account}/kafka/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败','status':50000,'msg':str(err)}
        else:
            data['update'] = f'失败'
            data['msg'] = str(err)
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/kafka/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/kafka/{region}', data)

def es(account,region):
    from tencentcloud.es.v20180416 import es_client, models
    ak,sk = consul_kv.get_aksk('tencent_cloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    try:
        cred = credential.Credential(ak, sk)
        httpProfile = HttpProfile()
        httpProfile.endpoint = "es.tencentcloudapi.com"

        clientProfile = ClientProfile()
        clientProfile.httpProfile = httpProfile
        client = es_client.EsClient(cred, region, clientProfile)
        offset = 0
        total = 0
        es_list = []
        while offset <= total:
            req = models.DescribeInstancesRequest()
            params = {"Offset": offset, "Limit": 20}
            req.from_json_string(json.dumps(params))
            resp = client.DescribeInstances(req)
            if resp.InstanceList:
                es_list.extend(resp.InstanceList)
            total = resp.TotalCount or 0
            if not resp.InstanceList:
                break
            offset = offset + 20

        es_dict = {}
        for i in es_list:
            if not i.InstanceId:
                continue
            group = '无'
            for tag in (i.TagList or []):
                if tag.TagKey in ('project','Project','项目'):
                    group = tag.TagValue or '无'
                    break
            expire = '按量'
            if i.ChargeType == 'PREPAID' and i.Deadline and '0000-00-00' not in i.Deadline:
                expire = i.Deadline.split('T')[0].split(' ')[0]
            es_dict[i.InstanceId] = {
                'name': i.InstanceName,
                'domain': i.EsDomain or '',
                'ip': i.EsVip or i.EsDomain or '',
                'port': str(i.EsPort) if i.EsPort else '9200',
                'region': region,
                'group': group,
                'status': '运行中' if i.Status == 1 else '非运行中',
                'statustext': {0:'处理中',1:'运行中',2:'初始化中',-1:'已停止',-2:'销毁中',-3:'已销毁'}.get(i.Status, str(i.Status)),
                'itype': {'oss':'开源版','basic':'基础版','platinum':'白金版'}.get(i.LicenseType, i.LicenseType or '未知'),
                'ver': i.EsVersion or '',
                'exp': expire,
                'cpu': f"{i.CpuNum}核" if i.CpuNum is not None else '无',
                'mem': f"{i.MemSize}GB" if i.MemSize is not None else '无',
                'disk': f"{i.DiskSize}GB" if i.DiskSize is not None else '无',
                'nodenum': i.NodeNum if i.NodeNum is not None else 0,
                'nodetype': i.NodeType or '',
                'kibana': i.KibanaUrl or '',
                'vpc': i.VpcUid or '',
                'subnet': i.SubnetUid or '',
                'deploy': '多可用区' if i.DeployMode == 1 else '单可用区'
            }
        count = len(es_dict)
        off,on = sync_es.w2consul('tencent_cloud',account,region,es_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'es同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/es/{region}', data)
        logger.info(f'【JOB】===>tencent_cloud_es {account} {region} {data}')
    except TencentCloudSDKException as err:
        logger.error(f'{err}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/tencent_cloud/{account}/es/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败','status':50000,'msg':str(err)}
        else:
            data['update'] = f'失败'
            data['msg'] = str(err)
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/es/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/es/{region}', data)


def lightserver(account,region):
    from tencentcloud.lighthouse.v20200324 import lighthouse_client, models
    ak,sk = consul_kv.get_aksk('tencent_cloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    try:
        cred = credential.Credential(ak, sk)
        httpProfile = HttpProfile()
        httpProfile.endpoint = "lighthouse.tencentcloudapi.com"

        clientProfile = ClientProfile()
        clientProfile.httpProfile = httpProfile
        client = lighthouse_client.LighthouseClient(cred, region, clientProfile)
        offset = 0
        total = 0
        lightserver_list = []
        while offset <= total:
            req = models.DescribeInstancesRequest()
            params = {"Offset": offset, "Limit": 100}
            req.from_json_string(json.dumps(params))
            resp = client.DescribeInstances(req)
            if resp.InstanceSet:
                lightserver_list.extend(resp.InstanceSet)
            total = resp.TotalCount or 0
            if not resp.InstanceSet:
                break
            offset = offset + 100

        lightserver_dict = {}
        for i in lightserver_list:
            if not i.InstanceId:
                continue
            #轻量应用服务器字段为PrivateAddresses/PublicAddresses，兼容PrivateIpAddresses/PublicIpAddresses
            private_ips = getattr(i,'PrivateAddresses',None) or getattr(i,'PrivateIpAddresses',None) or []
            public_ips = getattr(i,'PublicAddresses',None) or getattr(i,'PublicIpAddresses',None) or []
            group = '无'
            for tag in (i.Tags or []):
                tag_key = getattr(tag, 'Key', None) or getattr(tag, 'TagKey', None)
                if tag_key in ('project','Project','项目'):
                    group = getattr(tag, 'Value', None) or getattr(tag, 'TagValue', None) or '无'
                    break
            expire = '按量'
            if i.InstanceChargeType == 'PREPAID' and i.ExpiredTime and '0000-00-00' not in i.ExpiredTime:
                expire = _iso_date_cst(i.ExpiredTime)
            lightserver_dict[i.InstanceId] = {
                'name': i.InstanceName or '',
                'ip': private_ips,
                'region': region,
                'group': group,
                'status': '运行中' if i.InstanceState == 'RUNNING' else '非运行中',
                'ostype': 'windows' if i.PlatformType == 'WINDOWS' or 'win' in (i.OsName or '').lower() else 'linux',
                'cpu': f'{i.CPU:g}核' if i.CPU is not None else '无',
                'mem': f'{i.Memory:g}GB' if i.Memory is not None else '无',
                'exp': expire,
                'publicip': public_ips[0] if public_ips else '',
                'charge': '包年包月' if i.InstanceChargeType == 'PREPAID' else '按量'
            }
        count = len(lightserver_dict)
        off,on = sync_lightserver.w2consul('tencent_cloud',account,region,lightserver_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'轻量服务器同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/lightserver/{region}', data)
        logger.info(f'【JOB】===>tencent_cloud_lightserver {account} {region} {data}')
    except TencentCloudSDKException as err:
        logger.error(f'{err}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/tencent_cloud/{account}/lightserver/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败','status':50000,'msg':str(err)}
        else:
            data['update'] = f'失败'
            data['msg'] = str(err)
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/lightserver/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/tencent_cloud/{account}/lightserver/{region}', data)
