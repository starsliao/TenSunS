from huaweicloudsdkcore.auth.credentials import GlobalCredentials,BasicCredentials
from huaweicloudsdkeps.v1.region.eps_region import EpsRegion
from huaweicloudsdkcore.exceptions import exceptions
from huaweicloudsdkbss.v2.region.bss_region import BssRegion
from huaweicloudsdkeps.v1 import *
from huaweicloudsdkbss.v2 import *
from huaweicloudsdkecs.v2 import *
from huaweicloudsdkecs.v2.region.ecs_region import EcsRegion
from huaweicloudsdkdcs.v2 import *
from huaweicloudsdkdcs.v2.region.dcs_region import DcsRegion
from huaweicloudsdkrds.v3 import *
from huaweicloudsdkrds.v3.region.rds_region import RdsRegion
from huaweicloudsdkkafka.v2 import KafkaClient
from huaweicloudsdkkafka.v2.region.kafka_region import KafkaRegion
from huaweicloudsdkkafka.v2.model.list_instances_request import ListInstancesRequest as KafkaListInstancesRequest
from huaweicloudsdkkafka.v2.model.list_instance_topics_request import ListInstanceTopicsRequest
from huaweicloudsdkcss.v1 import CssClient
from huaweicloudsdkcss.v1.region.css_region import CssRegion
from huaweicloudsdkcss.v1.model.list_clusters_details_request import ListClustersDetailsRequest
import sys,datetime,hashlib,traceback,re
from units.cloud import sync_ecs
from units.cloud import sync_rds
from units.cloud import sync_redis
from units.cloud import sync_kafka
from units.cloud import sync_es
from units.cloud import sync_lightserver
from units.cloud import notify
from units.config_log import *
from units import consul_kv,consul_svc
from units.concurrency import map_concurrent
from config import cloud_api_concurrency

def exp(account,collect_days,notify_days,notify_amount):
    ak,sk = consul_kv.get_aksk('huaweicloud',account)
    now = datetime.datetime.utcnow().strftime('%Y-%m-%dT16:00:00Z')
    collect = (datetime.datetime.utcnow() + datetime.timedelta(days=collect_days+1)).strftime('%Y-%m-%dT16:00:00Z')
    credentials = GlobalCredentials(ak, sk)
    try:
        client = BssClient.new_builder() \
            .with_credentials(credentials) \
            .with_region(BssRegion.value_of("cn-north-1")) \
            .build()
        request = ListPayPerUseCustomerResourcesRequest()
        listQueryResourcesReqStatusListbody = [2]
        request.body = QueryResourcesReq(
            expire_time_end=collect,
            limit=500,
            status_list=listQueryResourcesReqStatusListbody,
            only_main_resource=1
        )
        exp_list = client.list_pay_per_use_customer_resources(request).to_dict()['data']
        exp_dict = {}
        isnotify_list = consul_kv.get_keys_list(f'ConsulManager/exp/isnotify/huaweicloud/{account}')
        isnotify_list = [i.split('/')[-1] for i in isnotify_list]
        notify_dict = {}
        amount_dict = {}
        for i in exp_list:
            endtime = datetime.datetime.strptime(i['expire_time'],'%Y-%m-%dT%H:%M:%SZ') + datetime.timedelta(hours=8.1)
            endtime_str = endtime.strftime('%Y-%m-%d')
            i['service_type_code'].replace('hws.service.type.','')
            if i['expire_policy'] not in [1,3,4]:
                notify_id = hashlib.md5(str(i).encode(encoding='UTF-8')).hexdigest()
                exp_dict[i['resource_id']] = {'Region':i['region_code'],'Product':i['resource_spec_code'],
                    'EndTime':endtime_str,'Name':i['resource_name'],'Ptype':i['resource_type_code'],'notify_id':notify_id}
                if (endtime - datetime.datetime.now()).days < notify_days and notify_id not in isnotify_list:
                    notify_dict[i['resource_id']] = exp_dict[i['resource_id']]

        consul_kv.put_kv(f'ConsulManager/exp/lists/huaweicloud/{account}/exp', exp_dict)

        request = ShowCustomerAccountBalancesRequest()
        response = client.show_customer_account_balances(request).to_dict()['account_balances']
        amount = [i['amount'] for i in response if i['account_type'] == 1][0]
        consul_kv.put_kv(f'ConsulManager/exp/lists/huaweicloud/{account}/amount',{'amount':amount})
        if amount < notify_amount:
            amount_dict = {'amount':amount}
        exp_config = consul_kv.get_value('ConsulManager/exp/config')
        wecomwh = exp_config.get('wecomwh','')
        dingdingwh = exp_config.get('dingdingwh','')
        feishuwh = exp_config.get('feishuwh','')
        isatall = exp_config.get('isatall', True)
        if notify_dict != {}:
            msg = [f'### 华为云账号 {account}：\n### 以下资源到期日小于 {notify_days} 天：']
            for k,v in notify_dict.items():
                msg.append(f"- {v['Region']}：{v['Product']}：{v['Name']}：<font color=\"#ff0000\">{v['EndTime']}</font>")
            content = '\n'.join(msg)
            if exp_config['switch'] and exp_config.get('wecom',False):
                notify.wecom(wecomwh,content)
            if exp_config['switch'] and exp_config.get('dingding',False):
                notify.dingding(dingdingwh,content,isatall)
            if exp_config['switch'] and exp_config.get('feishu',False):
                title = '华为云资源到期通知'
                md = content
                notify.feishu(feishuwh,title,md,isatall)
        if amount_dict != {}:
            content = f'### 华为云账号 {account}：\n### 可用余额：<font color=\"#ff0000\">{amount}</font> 元'
            if exp_config['switch'] and exp_config.get('wecom',False):
                notify.wecom(wecomwh,content)
            if exp_config['switch'] and exp_config.get('dingding',False):
                notify.dingding(dingdingwh,content,isatall)
            if exp_config['switch'] and exp_config.get('feishu',False):
                title = '华为云余额不足通知'
                md = content
                notify.feishu(feishuwh,title,md,isatall)

    except exceptions.ClientRequestException as e:
        logger.error(e.status_code)
        logger.error(e.request_id)
        logger.error(e.error_code)
        logger.error(f'{e.error_msg}\n{traceback.format_exc()}')

def group(account):
    ak,sk = consul_kv.get_aksk('huaweicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    credentials = GlobalCredentials(ak, sk)
    try:
        client = EpsClient.new_builder() \
            .with_credentials(credentials) \
            .with_region(EpsRegion.value_of("cn-north-4")) \
            .build()
        request = ListEnterpriseProjectRequest()
        # request.status = 1
        request.offset = 0
        info = client.list_enterprise_project(request).to_dict()['enterprise_projects']
        group_dict = {i['id']:i['name'] for i in info}
        consul_kv.put_kv(f'ConsulManager/assets/huaweicloud/group/{account}',group_dict)
        count = len(group_dict)
        data = {'count':count,'update':now,'status':20000,'msg':f'同步企业项目成功！总数：{count}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/group', data)
        logger.info(f'【JOB】===>huaweicloud_group {account} {data}')
    except exceptions.ClientRequestException as e:
        logger.error(e.status_code)
        logger.error(e.request_id)
        logger.error(e.error_code)
        logger.error(f'{e.error_msg}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/huaweicloud/{account}/group')
        if data == {}:
            data = {'count':'无','update':f'失败{e.status_code}','status':50000,'msg':e.error_msg}
        else:
            data['update'] = f'失败{e.status_code}'
            data['msg'] = e.error_msg
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/group', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/group', data)

def ecs(account,region,isextip=False):
    ak,sk = consul_kv.get_aksk('huaweicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/huaweicloud/group/{account}')
    credentials = BasicCredentials(ak, sk)
    try:
        paycredentials = GlobalCredentials(ak, sk)
        payclient = BssClient.new_builder() \
            .with_credentials(paycredentials) \
            .with_region(BssRegion.value_of("cn-north-1")) \
            .build()
        payrequest = ListPayPerUseCustomerResourcesRequest()
        listQueryResourcesReqStatusListbody = [2]
        payrequest.body = QueryResourcesReq(
            limit=500,
            status_list=listQueryResourcesReqStatusListbody,
            only_main_resource=1
        )
        exp_list = payclient.list_pay_per_use_customer_resources(payrequest).to_dict()['data']
        #logger.info(exp_list)
        exp_dict = {}
        for i in exp_list:
            if i['service_type_code'].replace('hws.service.type.',''):
               #exp_dict[i['resource_id']] = datetime.datetime.strptime(i['expire_time'],'%Y-%m-%d')
               exp_dict[i['resource_id']] = i['expire_time'].split('T')[0]
        client = EcsClient.new_builder() \
            .with_credentials(credentials) \
            .with_region(EcsRegion.value_of(region)) \
            .build()
        request = ListServersDetailsRequest()
        request.limit = 1000
        info = client.list_servers_details(request).to_dict()['servers']
        ecs_dict = {i['id']:{'name':i['name'],
                             'ip':i['addresses'][i['metadata']['vpc_id']][0].addr,
                             'region':region,
                             'group':group_dict[i['enterprise_project_id']],
                             'status':i['status'],
                             'ostype':i['metadata']['os_type'].lower(),
                             'cpu':i['flavor']['vcpus'] + '核',
                             'mem':f"{str(round(int(i['flavor']['ram'])/1024,1)).rstrip('.0')}GB",
                             'exp': exp_dict.get(i['id'], '-')
                            } for i in info}

        if isextip:
            for i in info:
                try:
                    pubip_list = [x.addr for x in i['addresses'][i['metadata']['vpc_id']] if 'floating' in str(x)]
                    if pubip_list:
                        ecs_dict[i['id']]['ip'] = pubip_list[0]
                    else:
                        pass
                except:
                    pass
        count = len(ecs_dict)
        off,on = sync_ecs.w2consul('huaweicloud',account,region,ecs_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'ECS同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/ecs/{region}', data)
        logger.info(f'【JOB】===>huaweicloud_ecs {account} {region} {data}')
    except exceptions.ClientRequestException as e:
        logger.error(e.status_code)
        logger.error(e.request_id)
        logger.error(e.error_code)
        logger.error(f'{e.error_msg}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/huaweicloud/{account}/ecs/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.status_code}','status':50000,'on':0,'off':0,'msg':e.error_msg}
        else:
            data['update'] = f'失败{e.status_code}'
            data['msg'] = e.error_msg
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/ecs/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/ecs/{region}', data)


def rds(account,region):
    ak,sk = consul_kv.get_aksk('huaweicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/huaweicloud/group/{account}')
    credentials = BasicCredentials(ak, sk)
    try:
        client = RdsClient.new_builder() \
            .with_credentials(credentials) \
            .with_region(RdsRegion.value_of(region)) \
            .build()
        request = ListInstancesRequest()
        request.datastore_type = "MySQL"
        request.limit = 100
        info = client.list_instances(request).to_dict()['instances']

        rds_dict = {i['id']:{'name':i['name'],
                             'domain':i['private_dns_names'][0] if i['private_dns_names'] else i['private_ips'][0],
                             'ip':i['private_ips'][0],
                             'port':i['port'],
                             'region':region,
                             'group':group_dict[i['enterprise_project_id']],
                             'status':i['status'],
                             'itype':i['type'],
                             'ver':i['datastore']['version'],
                             'cpu':f"{i['cpu']}核",
                             'mem':f"{i['mem']}GB",
                             'disk':f"{i['volume']['size']}GB",
                             'exp': '-' if i['expiration_time'] == None else i['expiration_time'].split('T')[0],
                             'team': {'team':x.get('value') for x in i['tags'] if x.get('key') == 'team'}.get('team','无')
                            } for i in info if i['datastore']['type'] == 'MySQL'}
        count = len(rds_dict)
        off,on = sync_rds.w2consul('huaweicloud',account,region,rds_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'RDS同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/rds/{region}', data)
        logger.info(f'【JOB】===>huaweicloud_rds {account} {region} {data}')
    except exceptions.ClientRequestException as e:
        logger.error(e.status_code)
        logger.error(e.request_id)
        logger.error(e.error_code)
        logger.error(f'{e.error_msg}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/huaweicloud/{account}/rds/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.status_code}','status':50000,'on':0,'off':0,'msg':e.error_msg}
        else:
            data['update'] = f'失败{e.status_code}'
            data['msg'] = e.error_msg
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/rds/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/rds/{region}', data)

def redis(account,region):
    ak,sk = consul_kv.get_aksk('huaweicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/huaweicloud/group/{account}')
    credentials = BasicCredentials(ak, sk)
    try:
        client = DcsClient.new_builder() \
            .with_credentials(credentials) \
            .with_region(DcsRegion.value_of(region)) \
            .build()
        request = ListInstancesRequest()
        request.include_failure = "false"
        request.include_delete = "false"
        request.limit = 1000
        info = client.list_instances(request).to_dict()['instances']

        redis_dict = {i['instance_id']:{'name':i['name'],
                             'domain':i['domain_name'],
                             'ip':i['ip'],
                             'port':i['port'],
                             'region':region,
                             'group':group_dict[i['enterprise_project_id']],
                             'status':i['status'],
                             'itype':i['spec_code'],
                             'ver':i['engine_version'],
                             'mem':f"{i['max_memory']}MB",
                             'exp': '-'
                            } for i in info}
        count = len(redis_dict)
        off,on = sync_redis.w2consul('huaweicloud',account,region,redis_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'REDIS同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/redis/{region}', data)
        logger.info(f'【JOB】===>huaweicloud_redis {account} {region} {data}')
    except exceptions.ClientRequestException as e:
        logger.error(e.status_code)
        logger.error(e.request_id)
        logger.error(e.error_code)
        logger.error(f'{e.error_msg}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/huaweicloud/{account}/redis/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.status_code}','status':50000,'on':0,'off':0,'msg':e.error_msg}
        else:
            data['update'] = f'失败{e.status_code}'
            data['msg'] = e.error_msg
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/redis/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/redis/{region}', data)

def _get_exp_dict(account):
    # 查询按需资源的到期时间；BSS 查询失败时返回空字典，不影响资源同步。
    try:
        ak,sk = consul_kv.get_aksk('huaweicloud',account)
        credentials = GlobalCredentials(ak, sk)
        client = BssClient.new_builder() \
            .with_credentials(credentials) \
            .with_region(BssRegion.value_of("cn-north-1")) \
            .build()
        request = ListPayPerUseCustomerResourcesRequest()
        request.body = QueryResourcesReq(
            limit=500,
            status_list=[2],
            only_main_resource=1
        )
        exp_list = client.list_pay_per_use_customer_resources(request).to_dict().get('data') or []
        exp_dict = {}
        for i in exp_list:
            if i.get('resource_id') and i.get('expire_time'):
                exp_dict[i['resource_id']] = i['expire_time'].split('T')[0]
        return exp_dict
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        return {}

def kafka(account,region):
    ak,sk = consul_kv.get_aksk('huaweicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/huaweicloud/group/{account}')
    credentials = BasicCredentials(ak, sk)
    try:
        client = KafkaClient.new_builder() \
            .with_credentials(credentials) \
            .with_region(KafkaRegion.value_of(region)) \
            .build()
        info = []
        offset = 0
        limit = 50
        while True:
            request = KafkaListInstancesRequest()
            # 3.1.11 版本的 ListInstancesRequest 没有 offset/limit，只能取默认页；
            # 3.1.227 及以上版本支持分页。
            if 'offset' in request.openapi_types:
                request.offset = str(offset)
                request.limit = str(limit)
            response = client.list_instances(request).to_dict()
            batch = response.get('instances') or []
            info.extend(batch)
            total = response.get('instance_num') or 0
            if 'offset' not in request.openapi_types or not batch or len(info) >= total:
                break
            offset += limit

        exp_dict = _get_exp_dict(account)

        # Topic 数量需要按实例逐个查询（ListInstanceTopics）。实例多时串行调用很慢，
        # 这里改为有限并发：先一次性取回所有实例的 topic 数，下面的循环只做数据整理。
        # 单个实例查询失败时保持与原来一致：记一条错误日志，topic 数记为 0。
        def _get_topicnum(instance):
            request = ListInstanceTopicsRequest()
            request.instance_id = instance
            return client.list_instance_topics(request).to_dict().get('total') or 0

        def _topicnum_failed(instance, error):
            logger.error(f'kafka topicnum {instance} {error}')
            return 0

        topic_ids = list(dict.fromkeys(i['instance_id'] for i in info if i.get('instance_id')))  # 去重并保持顺序
        topicnum_dict = dict(zip(topic_ids, map_concurrent(_get_topicnum, topic_ids, on_error=_topicnum_failed,
                                              concurrency=cloud_api_concurrency)))

        kafka_dict = {}
        for i in info:
            if not i.get('instance_id'):
                continue
            connect_address = i.get('connect_address') or i.get('public_connect_address') or i.get('management_connect_address') or ''
            domain = connect_address
            port = str(i.get('port') or '9092')
            if ':' in domain:
                host, p = domain.rsplit(':', 1)
                if p.isdigit():
                    domain = host
                    port = p
            status_code = i.get('status') or ''
            status_text = {
                'RUNNING':'运行中','STARTING':'启动中','RESTARTING':'重启中',
                'DELETING':'删除中','ERROR':'故障','CREATE_FAILED':'创建失败',
                'FROZEN':'已冻结','FREEZING':'冻结中','EXTENDING':'扩容中',
                'SHRINKING':'缩容中','CONFIGURING':'配置中','SCALING':'变更中',
                'SCALING_FAILED':'变更失败','SHUTDOWN':'已关闭','UPGRADING':'升级中',
                'ROLLBACK':'回滚中','RESTORING':'恢复中','RECYCLING':'回收中'
            }.get(status_code, status_code)
            topicnum = topicnum_dict.get(i['instance_id'], 0)
            exp = exp_dict.get(i['instance_id'])
            if exp is None:
                exp = '按量' if i.get('charging_mode', 0) == 0 else '-'
            kafka_dict[i['instance_id']] = {
                'name': i.get('name') or '',
                'domain': domain or '',
                'ip': domain or connect_address or '',
                'port': port,
                'region': region,
                'group': group_dict.get(i.get('enterprise_project_id'), '无'),
                'status': '运行中' if status_code == 'RUNNING' else '非运行中',
                'itype': {'single':'单机','cluster':'集群'}.get(i.get('type'), i.get('type') or i.get('resource_spec_code') or '未知'),
                'ver': i.get('engine_version') or '',
                'exp': exp,
                'bandwidth': i.get('specification') or '无',
                'disk': f"{i['storage_space']}GB" if i.get('storage_space') is not None else '无',
                'topicnum': topicnum,
                'vpc': i.get('vpc_id') or '',
                'subnet': i.get('subnet_id') or '',
                'healthy': '健康' if status_code == 'RUNNING' else '异常',
                'healthmsg': status_text or ''
            }
        count = len(kafka_dict)
        off,on = sync_kafka.w2consul('huaweicloud',account,region,kafka_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'kafka同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/kafka/{region}', data)
        logger.info(f'【JOB】===>huaweicloud_kafka {account} {region} {data}')
    except exceptions.ClientRequestException as e:
        logger.error(e.status_code)
        logger.error(e.request_id)
        logger.error(e.error_code)
        logger.error(f'{e.error_msg}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/huaweicloud/{account}/kafka/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.status_code}','status':50000,'on':0,'off':0,'msg':e.error_msg}
        else:
            data['update'] = f'失败{e.status_code}'
            data['msg'] = e.error_msg
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/kafka/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/kafka/{region}', data)

def es(account,region):
    ak,sk = consul_kv.get_aksk('huaweicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/huaweicloud/group/{account}')
    credentials = BasicCredentials(ak, sk)
    try:
        client = CssClient.new_builder() \
            .with_credentials(credentials) \
            .with_region(CssRegion.value_of(region)) \
            .build()
        clusters = []
        offset = 1
        limit = 100
        while True:
            request = ListClustersDetailsRequest()
            request.limit = limit
            # 3.1.11 版本使用 start 分页，3.1.227 及以上版本使用 offset 分页。
            if 'offset' in request.openapi_types:
                request.offset = offset
            else:
                request.start = offset
            response = client.list_clusters_details(request).to_dict()
            batch = response.get('clusters') or []
            clusters.extend(batch)
            total = response.get('total_size') or 0
            if not batch or len(clusters) >= total:
                break
            offset += limit

        exp_dict = _get_exp_dict(account)
        es_dict = {}
        for i in clusters:
            if not i.get('id'):
                continue
            endpoint = i.get('endpoint') or ''
            domain = endpoint
            port = '9200'
            if ':' in domain:
                host, p = domain.rsplit(':', 1)
                if p.isdigit():
                    domain = host
                    port = p
            instances = i.get('instances') or []
            ip = (instances[0].get('ip') if instances else '') or domain
            status_code = str(i.get('status') or '')
            status_text = {'100':'创建中','200':'可用','300':'不可用','303':'创建失败'}.get(status_code, status_code)
            datastore = i.get('datastore') or {}
            spec_code = (instances[0].get('spec_code') if instances else '') or ''
            cpu = mem = ''
            match = re.search(r'(\d+)u(\d+)g', spec_code, re.IGNORECASE)
            if match:
                cpu = f"{match.group(1)}核"
                mem = f"{match.group(2)}GB"
            disk = 0
            for inst in instances:
                volume = inst.get('volume') or {}
                try:
                    disk += int(float(volume.get('size') or 0))
                except Exception:
                    pass
            az_list = {inst.get('az_code') for inst in instances if inst.get('az_code')}
            deploy = '多可用区' if len(az_list) > 1 else '单可用区'
            exp = '按量' if not i.get('period') else exp_dict.get(i['id'], '-')
            es_dict[i['id']] = {
                'name': i.get('name') or '',
                'domain': domain or '',
                'ip': ip or '',
                'port': port,
                'region': region,
                'group': group_dict.get(i.get('enterprise_project_id'), '无'),
                'status': '运行中' if status_code == '200' else '非运行中',
                'statustext': status_text or '',
                'itype': {'elasticsearch':'Elasticsearch','opensearch':'OpenSearch'}.get((datastore.get('type') or '').lower(), datastore.get('type') or '未知'),
                'ver': datastore.get('version') or '',
                'exp': exp,
                'cpu': cpu,
                'mem': mem,
                'disk': f"{disk}GB" if disk else '无',
                'nodenum': len(instances),
                'nodetype': spec_code or (instances[0].get('type') if instances else '') or '',
                'kibana': (i.get('public_kibana_resp') or {}).get('public_kibana_ip') or '',
                'vpc': i.get('vpc_id') or '',
                'subnet': i.get('subnet_id') or i.get('current_subnet_ids') or '',
                'deploy': deploy
            }
        count = len(es_dict)
        off,on = sync_es.w2consul('huaweicloud',account,region,es_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'es同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/es/{region}', data)
        logger.info(f'【JOB】===>huaweicloud_es {account} {region} {data}')
    except exceptions.ClientRequestException as e:
        logger.error(e.status_code)
        logger.error(e.request_id)
        logger.error(e.error_code)
        logger.error(f'{e.error_msg}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/huaweicloud/{account}/es/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.status_code}','status':50000,'on':0,'off':0,'msg':e.error_msg}
        else:
            data['update'] = f'失败{e.status_code}'
            data['msg'] = e.error_msg
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/es/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/es/{region}', data)

def lightserver(account,region):
    ak,sk = consul_kv.get_aksk('huaweicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/huaweicloud/group/{account}')
    credentials = BasicCredentials(ak, sk)
    try:
        client = EcsClient.new_builder() \
            .with_credentials(credentials) \
            .with_region(EcsRegion.value_of(region)) \
            .build()
        servers = []
        offset = 0
        limit = 1000
        while True:
            request = ListServersDetailsRequest()
            request.limit = limit
            request.offset = offset
            response = client.list_servers_details(request).to_dict()
            batch = response.get('servers') or []
            servers.extend(batch)
            if len(batch) < limit:
                break
            offset += limit

        exp_dict = _get_exp_dict(account)
        lightserver_dict = {}
        for i in servers:
            if not i.get('id'):
                continue
            flavor = i.get('flavor') or {}
            flavor_name = str(flavor.get('name') or flavor.get('id') or '').lower()
            # Flexus X 实例规格为 x1.?u.?g / x1e.?u.?g，底层复用 ECS API；
            # 同时兼容控制台中可能出现的 flexus/hecs 规格前缀。
            if not flavor_name.startswith(('x1','x1e','flexus','hecs')):
                continue
            metadata = i.get('metadata') or {}
            vpc_id = metadata.get('vpc_id')
            addresses = i.get('addresses') or {}
            net_ips = addresses.get(vpc_id) if vpc_id in addresses else (next(iter(addresses.values())) if addresses else [])
            ip = (net_ips[0].get('addr') or '') if net_ips else ''
            pubip_list = [x.get('addr') for x in net_ips if 'floating' in str(x).lower()]
            publicip = pubip_list[0] if pubip_list else ''
            status_code = i.get('status') or ''
            charging_mode = metadata.get('charging_mode')
            charge = {'0':'按需','1':'包年/包月','2':'竞价','postPaid':'按需','prePaid':'包年/包月','spot':'竞价'}.get(str(charging_mode), str(charging_mode) if charging_mode is not None else '按需')
            exp = exp_dict.get(i['id']) or ('按量' if charge == '按需' else '-')
            lightserver_dict[i['id']] = {
                'name': i.get('name') or '',
                'ip': ip,
                'region': region,
                'group': group_dict.get(i.get('enterprise_project_id'), '无'),
                'status': '运行中' if status_code == 'ACTIVE' else '非运行中',
                'ostype': (metadata.get('os_type') or 'linux').lower(),
                'cpu': f"{flavor.get('vcpus')}核" if flavor.get('vcpus') is not None else '无',
                'mem': f"{str(round(float(flavor['ram'])/1024,1)).rstrip('.0')}GB" if flavor.get('ram') is not None else '无',
                'exp': exp,
                'publicip': publicip or '',
                'charge': charge
            }
        count = len(lightserver_dict)
        off,on = sync_lightserver.w2consul('huaweicloud',account,region,lightserver_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'轻量服务器同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/lightserver/{region}', data)
        logger.info(f'【JOB】===>huaweicloud_lightserver {account} {region} {data}')
    except exceptions.ClientRequestException as e:
        logger.error(e.status_code)
        logger.error(e.request_id)
        logger.error(e.error_code)
        logger.error(f'{e.error_msg}\n{traceback.format_exc()}')
        data = consul_kv.get_value(f'ConsulManager/record/jobs/huaweicloud/{account}/lightserver/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.status_code}','status':50000,'on':0,'off':0,'msg':e.error_msg}
        else:
            data['update'] = f'失败{e.status_code}'
            data['msg'] = e.error_msg
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/lightserver/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/huaweicloud/{account}/lightserver/{region}', data)
