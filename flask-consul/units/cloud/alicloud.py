from Tea.exceptions import TeaException
from alibabacloud_tea_openapi import models as open_api_models
from alibabacloud_tea_util import models as util_models
from alibabacloud_tea_util.client import Client as UtilClient

from alibabacloud_resourcemanager20200331.client import Client as ResourceManager20200331Client
from alibabacloud_resourcemanager20200331 import models as resource_manager_20200331_models
from alibabacloud_ecs20140526.client import Client as Ecs20140526Client
from alibabacloud_ecs20140526 import models as ecs_20140526_models
from alibabacloud_bssopenapi20171214.client import Client as BssOpenApi20171214Client
from alibabacloud_bssopenapi20171214 import models as bss_open_api_20171214_models
from alibabacloud_rds20140815.client import Client as Rds20140815Client
from alibabacloud_rds20140815 import models as rds_20140815_models
from alibabacloud_r_kvstore20150101 import models as r_kvstore_20150101_models
from alibabacloud_r_kvstore20150101.client import Client as R_kvstore20150101Client
from alibabacloud_alikafka20190916.client import Client as Alikafka20190916Client
from alibabacloud_alikafka20190916 import models as alikafka_20190916_models
from alibabacloud_elasticsearch20170613.client import Client as Elasticsearch20170613Client
from alibabacloud_elasticsearch20170613 import models as elasticsearch_20170613_models
from alibabacloud_swas_open20200601.client import Client as SwasOpen20200601Client
from alibabacloud_swas_open20200601 import models as swas_open20200601_models

import sys,datetime,hashlib,math,re,traceback
from units import consul_kv,consul_svc
from units.cloud import sync_ecs,sync_rds,sync_redis,sync_kafka,sync_es,sync_lightserver,notify
from units.config_log import *
from units.concurrency import map_concurrent
from config import cloud_api_concurrency

def exp(account,collect_days,notify_days,notify_amount):
    logger.debug(f"=====【阿里云：余额与到期日统计开始：{account}】")
    ak,sk = consul_kv.get_aksk('alicloud',account)
    now = datetime.datetime.utcnow().strftime('%Y-%m-%dT16:00:00Z')
    collect = (datetime.datetime.utcnow() + datetime.timedelta(days=collect_days+1)).strftime('%Y-%m-%dT16:00:00Z')
    config = open_api_models.Config(access_key_id=ak,access_key_secret=sk)
    config.endpoint = f'business.aliyuncs.com'
    client = BssOpenApi20171214Client(config)
    exp_config = consul_kv.get_value('ConsulManager/exp/config')
    wecomwh = exp_config.get('wecomwh','')
    dingdingwh = exp_config.get('dingdingwh','')
    feishuwh = exp_config.get('feishuwh','')
    isatall = exp_config.get('isatall', True)
    try:
        amount_response = client.query_account_balance()
        if amount_response.body.success:
            available_amount = amount_response.body.data.available_amount
            amount = float(available_amount.replace(',',''))
            consul_kv.put_kv(f'ConsulManager/exp/lists/alicloud/{account}/amount',{'amount':amount})
            logger.debug(f'alicloud {account} 可用余额:{available_amount}')
            amount_dict = {}
            if amount < notify_amount:
                amount_dict = {'amount':amount}
                content = f'### 阿里云账号 {account}：\n### 可用余额：<font color=\"#ff0000\">{amount}</font> 元'
                if exp_config['switch'] and exp_config.get('wecom',False):
                    notify.wecom(wecomwh,content)
                if exp_config['switch'] and exp_config.get('dingding',False):
                    notify.dingding(dingdingwh,content,isatall)
                if exp_config['switch'] and exp_config.get('feishu',False):
                    title = '阿里云余额不足通知'
                    md = content
                    notify.feishu(feishuwh,title,md,isatall)
        else:
            logger.error(f'查询失败，Code:{amount_response.body.code}, 信息:{amount_response.body.message}, requestId:{amount_response.body.request_id}')
    except Exception as e:
        logger.error(f'==ERROR=={e}\n{traceback.format_exc()}')
        raise
    query_available_instances_request = bss_open_api_20171214_models.QueryAvailableInstancesRequest(renew_status='ManualRenewal',end_time_start=now,end_time_end=collect)
    runtime = util_models.RuntimeOptions()
    try:
        exp = client.query_available_instances_with_options(query_available_instances_request, runtime)
        exp_list = exp.body.to_map()['Data']['InstanceList']
    except Exception as e:
        #exp_list = []
        logger.error(f'==ERROR=={e}\n{traceback.format_exc()}')
        raise
    exp_dict = {}
    isnotify_list = consul_kv.get_keys_list(f'ConsulManager/exp/isnotify/alicloud/{account}')
    isnotify_list = [i.split('/')[-1] for i in isnotify_list]
    notify_dict = {}
    for i in exp_list:
        notify_id = hashlib.md5(str(i).encode(encoding='UTF-8')).hexdigest()
        endtime = datetime.datetime.strptime(i['EndTime'],'%Y-%m-%dT%H:%M:%SZ') + datetime.timedelta(hours=8)
        endtime_str = endtime.strftime('%Y-%m-%d')
        logger.debug(f"{i['ProductCode']} {i['InstanceID']}")
        iname = consul_svc.get_sid(i['InstanceID'])['instance']['Meta']['name'] if i['ProductCode'] == 'ecs' else 'Null'
        exp_dict[i['InstanceID']] = {'Region':i.get('Region','Null'),'Product':i['ProductCode'],
            'Name':iname,'EndTime':endtime_str,'notify_id':notify_id,
            'Ptype':i.get('ProductType',i['ProductCode'])}
        if (endtime - datetime.datetime.now()).days < notify_days and notify_id not in isnotify_list:
            notify_dict[i['InstanceID']] = exp_dict[i['InstanceID']]
    consul_kv.put_kv(f'ConsulManager/exp/lists/alicloud/{account}/exp', exp_dict)
    if notify_dict != {}:
        msg = [f'### 阿里云账号 {account}：\n### 以下资源到期日小于 {notify_days} 天：']
        for k,v in notify_dict.items():
            iname = k if v['Name'] == 'Null' else v['Name']
            msg.append(f"- {v['Region']}：{v['Product']}：{iname}：<font color=\"#ff0000\">{v['EndTime']}</font>")
        content = '\n'.join(msg)
        if exp_config['switch'] and exp_config.get('wecom',False):
            notify.wecom(wecomwh,content)
        if exp_config['switch'] and exp_config.get('dingding',False):
            notify.dingding(dingdingwh,content,isatall)
        if exp_config['switch'] and exp_config.get('feishu',False):
            title = '阿里云资源到期通知'
            md = content
            notify.feishu(feishuwh,title,md,isatall)
    logger.debug(f"=====【阿里云：余额与到期日统计结束：{account}】")

def group(account):
    ak,sk = consul_kv.get_aksk('alicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    config = open_api_models.Config(access_key_id=ak,access_key_secret=sk)
    config.endpoint = f'resourcemanager.aliyuncs.com'
    client = ResourceManager20200331Client(config)
    list_resource_groups_request = resource_manager_20200331_models.ListResourceGroupsRequest(page_size=100)
    try:
        proj = client.list_resource_groups(list_resource_groups_request)
        proj_list = proj.body.resource_groups.to_map()['ResourceGroup']
        group_dict = {i['Id']:i['DisplayName'] for i in proj_list}
        consul_kv.put_kv(f'ConsulManager/assets/alicloud/group/{account}',group_dict)
        count = len(group_dict)
        data = {'count':count,'update':now,'status':20000,'msg':f'同步资源组成功！总数：{count}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/group', data)
        logger.info(f'【JOB】===>alicloud_group {account} {data}')
    except TeaException as e:
        emsg = e.message.split('. ',1)[0]
        logger.error(f"【code:】{e.code}\n【message:】{emsg}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/alicloud/{account}/group')
        if data == {}:
            data = {'count':'无','update':f'失败{e.code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{e.code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/group', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/group', data)

def ecs(account,region,isextip=False):
    ak,sk = consul_kv.get_aksk('alicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/alicloud/group/{account}')

    config = open_api_models.Config(access_key_id=ak,access_key_secret=sk)
    config.endpoint = f'ecs.{region}.aliyuncs.com'
    client = Ecs20140526Client(config)

    next_token = '0'
    ecs_dict = {}
    try:
        while next_token != '':
            describe_instances_request = ecs_20140526_models.DescribeInstancesRequest(
                max_results=100,
                region_id=region,
                next_token=next_token
            )
            ecs = client.describe_instances(describe_instances_request)
            ecs_list = ecs.body.instances.to_map()['Instance']
            ecs_dict_temp = {i['InstanceId']:{
                'name':i['InstanceName'],'group':group_dict.get(i['ResourceGroupId'],'无'),'ostype':i['OSType'].lower(),'status':i['Status'],'region':region,
                'ip':i["InnerIpAddress"]["IpAddress"][0] if i["InnerIpAddress"]["IpAddress"] else i['NetworkInterfaces']['NetworkInterface'][0].get('PrimaryIpAddress','NoneInnerIp'),
                'cpu':f"{i['Cpu']}核",'mem':f"{str(round(i['Memory']/1024,1)).rstrip('.0')}GB",'exp':i['ExpiredTime'].split('T')[0],'ecstag': i.get('Tags',{}).get('Tag',[])
                }for i in ecs_list}

            if isextip:
                for i in ecs_list:
                    try:
                        if i['PublicIpAddress']['IpAddress']:
                            ecs_dict_temp[i['InstanceId']]['ip'] = i['PublicIpAddress']['IpAddress'][0]
                        elif i["EipAddress"]["IpAddress"] != '':
                            ecs_dict_temp[i['InstanceId']]['ip'] = i["EipAddress"]["IpAddress"]
                    except:
                        pass
            ecs_dict.update(ecs_dict_temp)
            next_token = ecs.body.next_token

        count = len(ecs_dict)
        off,on = sync_ecs.w2consul('alicloud',account,region,ecs_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'ECS同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/ecs/{region}', data)
        logger.info(f'【JOB】===>alicloud_ecs {account} {region} {data}')
    except TeaException as e:
        emsg = e.message.split('. ',1)[0]
        logger.error(f"【code:】{e.code}\n【message:】{emsg}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/alicloud/{account}/ecs/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{e.code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/ecs/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/ecs/{region}', data)

def redis(account,region):
    ak,sk = consul_kv.get_aksk('alicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/alicloud/group/{account}')

    config = open_api_models.Config(access_key_id=ak,access_key_secret=sk)
    config.endpoint = 'r-kvstore.aliyuncs.com'
    client = R_kvstore20150101Client(config)
    PageNumber = 1
    nextpage = True
    redis_dict = {}
    runtime = util_models.RuntimeOptions()
    try:
        while nextpage:
            describe_instances_request = r_kvstore_20150101_models.DescribeInstancesRequest(
                page_size=50,
                region_id=region,
                page_number=PageNumber
            )
            redisbaseinfo = client.describe_instances_with_options(describe_instances_request, runtime)
            redisbase_list = redisbaseinfo.body.to_map()['Instances']["KVStoreInstance"]

            redis_dict_temp = {i['InstanceId']:{'name':i.get('InstanceName',f"未命名{i['InstanceId']}"),
                                       'domain':i['ConnectionDomain'],
                                       'ip':i.get('PrivateIp','null'),
                                       'port':i['Port'],
                                       'region':region,
                                       'group':group_dict.get(i['ResourceGroupId'],'无'),
                                       'status':i['InstanceStatus'],
                                       'itype':i['ArchitectureType'],
                                       'ver':i['EngineVersion'],
                                       'mem':f"{i['Capacity']}MB",
                                       'exp': '-' if i.get('EndTime',None) == None else i.get('EndTime','-T').split('T')[0]
                                      } for i in redisbase_list}
            redis_dict.update(redis_dict_temp)
            if PageNumber == 1:
                total = redisbaseinfo.body.to_map()['TotalCount']
                pages = math.ceil(total/50)
            PageNumber += 1
            if PageNumber > pages:
                nextpage = False

        count = len(redis_dict)
        off,on = sync_redis.w2consul('alicloud',account,region,redis_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'redis同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/redis/{region}', data)
        logger.info(f'【JOB】===>alicloud_redis {account} {region} {data}')
    except TeaException as e:
        emsg = e.message.split('. ',1)[0]
        logger.error(f"【code:】{e.code}\n【message:】{e.message}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/alicloud/{account}/redis/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{e.code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/redis/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/redis/{region}', data)

def rds(account,region):
    ak,sk = consul_kv.get_aksk('alicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/alicloud/group/{account}')

    config = open_api_models.Config(access_key_id=ak,access_key_secret=sk)
    config.endpoint = 'rds.aliyuncs.com'
    client = Rds20140815Client(config)

    next_token = '0'
    rds_dict = {}
    runtime = util_models.RuntimeOptions()
    try:
        while next_token != '':
            if next_token == '0':
                describe_dbinstances_request = rds_20140815_models.DescribeDBInstancesRequest(
                    max_results=100,
                    engine='MySQL',
                    region_id=region
                )
            else:
                describe_dbinstances_request = rds_20140815_models.DescribeDBInstancesRequest(
                    max_results=100,
                    engine='MySQL',
                    region_id=region,
                    next_token=next_token
                )
            rdsbaseinfo = client.describe_dbinstances_with_options(describe_dbinstances_request, runtime)
            rdsbase_list = rdsbaseinfo.body.to_map()['Items']["DBInstance"]

            rds_dict_temp = {i['DBInstanceId']:{'name':i.get('DBInstanceDescription',f"未命名{i['DBInstanceId']}"),
                                       'domain':i['ConnectionString'],
                                       'ip':i['ConnectionString'],
                                       'port':3306,
                                       'region':region,
                                       'group':group_dict.get(i['ResourceGroupId'],'无'),
                                       'status':i['DBInstanceStatus'],
                                       'itype':i['DBInstanceType'],
                                       'ver':i['EngineVersion'],
                                       'exp': '-' if i.get('ExpireTime',None) == None else i.get('ExpireTime','-T').split('T')[0],
                                       'cpu':'无','mem':'无','disk':'无'
                                      } for i in rdsbase_list}
            rds_dict.update(rds_dict_temp)
            next_token = rdsbaseinfo.body.next_token

        try:
            for iid in rds_dict.keys():
                logger.info(f'【ali_DRS】===> {iid}')
                describe_dbinstance_attribute_request = rds_20140815_models.DescribeDBInstanceAttributeRequest(dbinstance_id=iid)
                rdsplusinfo = client.describe_dbinstance_attribute_with_options(describe_dbinstance_attribute_request, runtime)
                rdsplus_list = rdsplusinfo.body.to_map()['Items']["DBInstanceAttribute"]
                rds_plus = {i['DBInstanceId']:{'port':int(i['Port']),
                                        'cpu':f"{i['DBInstanceCPU']}核",
                                        'mem':f"{round(i['DBInstanceMemory']/1024)}GB",
                                        'disk':f"{i['DBInstanceStorage']}GB"
                                        } for i in rdsplus_list}
                for k,v in rds_plus.items():
                    if k in rds_dict:
                        rds_dict[k].update(v)
        except Exception as e:
            logger.error('DescribeDBInstancesAsCsvRequest ERROR' + f'{e}\n{traceback.format_exc()}')
            
        count = len(rds_dict)
        off,on = sync_rds.w2consul('alicloud',account,region,rds_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'rds同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/rds/{region}', data)
        logger.info(f'【JOB】===>alicloud_rds {account} {region} {data}')
    except TeaException as e:
        emsg = e.message.split('. ',1)[0]
        logger.error(f"【code:】{e.code}\n【message:】{e.message}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/alicloud/{account}/rds/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{e.code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/rds/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/rds/{region}', data)

def kafka(account,region):
    ak,sk = consul_kv.get_aksk('alicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/alicloud/group/{account}')

    config = open_api_models.Config(access_key_id=ak,access_key_secret=sk)
    config.endpoint = f'alikafka.{region}.aliyuncs.com'
    client = Alikafka20190916Client(config)

    kafka_dict = {}
    runtime = util_models.RuntimeOptions()
    try:
        get_instance_list_request = alikafka_20190916_models.GetInstanceListRequest(region_id=region)
        response = client.get_instance_list_with_options(get_instance_list_request, runtime)
        instance_list = response.body.instance_list.instance_vo if response.body.instance_list else []
        for i in (instance_list or []):
            iid = getattr(i,'instance_id',None)
            if not iid:
                continue
            status_code = getattr(i,'view_instance_status_code',None)
            service_status = getattr(i,'service_status',None)
            if status_code == 2 or (status_code is None and service_status == 5):
                status = '运行中'
                healthy = '健康'
                healthmsg = '服务中'
            else:
                status = '非运行中'
                healthy = '异常'
                healthmsg = {0:'待部署',1:'部署中',3:'已停机',4:'即将过期',5:'已过期',6:'已释放',
                             7:'升级中',8:'迁移中',21:'停机中',22:'启用中',23:'释放中',24:'库存锁定中',
                             30:'自动弹缩中',36:'库存锁定失败',101:'部署失败',102:'升级失败',
                             103:'迁移失败'}.get(status_code if status_code is not None else service_status,'未知')
            domain_endpoint = (getattr(i,'domain_endpoint',None) or getattr(i,'ssl_domain_endpoint',None) or
                               getattr(i,'sasl_domain_endpoint',None) or getattr(i,'vpc_sasl_domain_endpoint',None) or '')
            end_point = (getattr(i,'end_point',None) or getattr(i,'ssl_end_point',None) or
                         getattr(i,'sasl_end_point',None) or getattr(i,'vpc_sasl_end_point',None) or '')
            first_domain = domain_endpoint.split(',')[0].strip() if domain_endpoint else ''
            if ':' in first_domain:
                domain, port = first_domain.rsplit(':',1)
            else:
                domain, port = first_domain, '9092'
            first_ip = end_point.split(',')[0].strip() if end_point else ''
            ip = first_ip.rsplit(':',1)[0] if ':' in first_ip else first_ip
            domain = domain or ip
            ip = ip or domain
            if not str(port).isdigit():
                port = '9092'
            paid_type = getattr(i,'paid_type',None)
            expired_time = getattr(i,'expired_time',None)
            if paid_type in (1,3) or not expired_time:
                exp = '按量'
            else:
                ts = expired_time / 1000 if expired_time > 100000000000 else expired_time
                exp = (datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc) + datetime.timedelta(hours=8)).strftime('%Y-%m-%d')
            series = getattr(i,'series',None) or ''
            spec_type = getattr(i,'spec_type',None) or ''
            if series == 'confluent':
                itype = 'Confluent版'
            else:
                itype = {'normal':'标准版','professional':'专业版','professionalForHighRead':'专业版(高读)',
                         'basic':'Serverless基础版'}.get(spec_type,spec_type or '未知')
            upgrade_info = getattr(i,'upgrade_service_detail_info',None)
            ver = ''
            if upgrade_info is not None:
                ver = (getattr(upgrade_info,'current_2_open_source_version',None) or
                       getattr(upgrade_info,'current_2open_source_version',None) or
                       getattr(upgrade_info,'minor_version',None) or '')
            io_max = getattr(i,'io_max',None)
            bandwidth = f"{io_max}MB/s" if io_max is not None else (getattr(i,'io_max_spec',None) or '无')
            disk_size = getattr(i,'disk_size',None)
            v_switch_id = getattr(i,'v_switch_id',None) or ''
            if not v_switch_id:
                v_switch_ids = getattr(i,'v_switch_ids',None)
                v_switch_id = (getattr(v_switch_ids,'v_switch_ids',None) or [''])[0]
            kafka_dict[iid] = {
                'name':getattr(i,'name',None) or f"未命名{iid}",
                'domain':domain,
                'ip':ip,
                'port':str(port),
                'region':region,
                'group':group_dict.get(getattr(i,'resource_group_id',None),'无'),
                'status':status,
                'itype':itype,
                'ver':ver,
                'exp':exp,
                'bandwidth':bandwidth,
                'disk':f"{disk_size}GB" if disk_size is not None else '无',
                'topicnum':getattr(i,'used_topic_count',None) or 0,
                'vpc':getattr(i,'vpc_id',None) or '',
                'subnet':v_switch_id,
                'healthy':healthy,
                'healthmsg':healthmsg
            }
        count = len(kafka_dict)
        off,on = sync_kafka.w2consul('alicloud',account,region,kafka_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'kafka同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/kafka/{region}', data)
        logger.info(f'【JOB】===>alicloud_kafka {account} {region} {data}')
    except TeaException as e:
        emsg = e.message.split('. ',1)[0]
        logger.error(f"【code:】{e.code}\n【message:】{e.message}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/alicloud/{account}/kafka/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{e.code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/kafka/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/kafka/{region}', data)

def es(account,region):
    ak,sk = consul_kv.get_aksk('alicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/alicloud/group/{account}')

    config = open_api_models.Config(access_key_id=ak,access_key_secret=sk)
    config.endpoint = f'elasticsearch.{region}.aliyuncs.com'
    client = Elasticsearch20170613Client(config)

    page = 1
    size = 100
    es_dict = {}
    runtime = util_models.RuntimeOptions()
    try:
        while True:
            list_instance_request = elasticsearch_20170613_models.ListInstanceRequest(page=page,size=size)
            response = client.list_instance_with_options(list_instance_request, {}, runtime)
            result = response.body.result or []
            total = response.body.headers.x_total_count if response.body.headers else 0

            # 实例详情（规格、版本、到期时间等）需要按实例逐个查询（DescribeInstance）。
            # 实例多时串行调用很慢，这里改为「按页」有限并发：先取回这一页所有实例的详情，
            # 再逐个整理数据。分页之间仍然串行，整体流程与原来一致。
            # 单个实例查询失败时保持与原来一致：记一条错误日志，该实例只用列表接口的数据。
            def _describe(instance_id):
                return client.describe_instance_with_options(instance_id, {}, runtime).body.result

            def _describe_failed(instance_id, error):
                logger.error(f'ES DescribeInstance ERROR {instance_id}: {error}\n{traceback.format_exc()}')
                return None

            page_ids = list(dict.fromkeys(getattr(i,'instance_id',None) for i in result if getattr(i,'instance_id',None)))
            detail_dict = dict(zip(page_ids, map_concurrent(_describe, page_ids, on_error=_describe_failed,
                                                         concurrency=cloud_api_concurrency)))

            for i in result:
                iid = getattr(i,'instance_id',None)
                if not iid:
                    continue
                logger.info(f'【ali_ES】===> {iid}')
                detail = detail_dict.get(iid)
                description = getattr(i,'description',None)
                es_version = getattr(i,'es_version',None)
                status_raw = getattr(i,'status',None)
                payment_type = getattr(i,'payment_type',None)
                end_time = getattr(i,'end_time',None)
                domain = getattr(i,'domain',None) or ''
                port = getattr(i,'port',None)
                node_amount = getattr(i,'node_amount',None)
                node_spec = getattr(i,'node_spec',None)
                network_config = getattr(i,'network_config',None)
                zone_count = getattr(i,'zone_count',None)
                instance_category = getattr(i,'instance_category',None)
                kibana_domain = ''
                kibana_private_domain = ''
                if detail is not None:
                    description = getattr(detail,'description',None) or description
                    es_version = getattr(detail,'es_version',None) or es_version
                    status_raw = getattr(detail,'status',None) or status_raw
                    payment_type = getattr(detail,'payment_type',None) or payment_type
                    end_time = getattr(detail,'end_time',None) or end_time
                    domain = getattr(detail,'domain',None) or domain
                    port = getattr(detail,'port',None) or port
                    node_amount = getattr(detail,'node_amount',None) or node_amount
                    node_spec = getattr(detail,'node_spec',None) or node_spec
                    network_config = getattr(detail,'network_config',None) or network_config
                    zone_count = getattr(detail,'zone_count',None) or zone_count
                    instance_category = getattr(detail,'instance_category',None) or instance_category
                    kibana_domain = getattr(detail,'kibana_domain',None) or ''
                    kibana_private_domain = getattr(detail,'kibana_private_domain',None) or ''
                spec_info = getattr(node_spec,'spec_info',None) if node_spec is not None else None
                spec_name = getattr(node_spec,'spec',None) if node_spec is not None else None
                disk_size = getattr(node_spec,'disk',None) if node_spec is not None else None
                cpu,mem = '无','无'
                if spec_info:
                    cpu_match = re.search(r'(\d+)\s*C', str(spec_info), re.IGNORECASE)
                    mem_match = re.search(r'(\d+)\s*G', str(spec_info), re.IGNORECASE)
                    if cpu_match:
                        cpu = f"{cpu_match.group(1)}核"
                    if mem_match:
                        mem = f"{mem_match.group(1)}GB"
                if cpu == '无' and spec_name:
                    cpu = {'small':'1核','medium':'2核','large':'2核','xlarge':'4核','2xlarge':'8核',
                           '4xlarge':'16核','8xlarge':'32核','16xlarge':'64核'}.get(spec_name.rsplit('.',1)[-1].lower(),'无')
                vpc = ''
                subnet = ''
                if network_config is not None:
                    vpc = getattr(network_config,'vpc_id',None) or ''
                    subnet = getattr(network_config,'vswitch_id',None) or ''
                if payment_type == 'postpaid' or not end_time:
                    exp = '按量'
                elif isinstance(end_time,(int,float)) and end_time > 100000000000:
                    exp = (datetime.datetime.fromtimestamp(end_time / 1000, tz=datetime.timezone.utc) + datetime.timedelta(hours=8)).strftime('%Y-%m-%d')
                elif isinstance(end_time,(int,float)):
                    exp = (datetime.datetime.fromtimestamp(end_time, tz=datetime.timezone.utc) + datetime.timedelta(hours=8)).strftime('%Y-%m-%d')
                else:
                    exp = str(end_time).split('T')[0]
                es_dict[iid] = {
                    'name':description or f"未命名{iid}",
                    'domain':domain,
                    'ip':domain,
                    'port':str(port) if port not in (None,'') else '9200',
                    'region':region,
                    'group':group_dict.get(getattr(i,'resource_group_id',None),'无'),
                    'status':'运行中' if status_raw == 'active' else '非运行中',
                    'statustext':{'active':'运行中','activating':'生效中','inactive':'冻结','invalid':'失效',
                                  'unknown':'未知'}.get(status_raw,status_raw or ''),
                    'itype':{'x-pack':'商业版','advanced':'增强版','IS':'增强版',
                             'community':'基础版'}.get(instance_category,instance_category or '未知'),
                    'ver':es_version or '',
                    'exp':exp,
                    'cpu':cpu,
                    'mem':mem,
                    'disk':f"{disk_size}GB" if disk_size is not None else '无',
                    'nodenum':node_amount or 0,
                    'nodetype':spec_name or '',
                    'kibana':kibana_domain or kibana_private_domain or '',
                    'vpc':vpc,
                    'subnet':subnet,
                    'deploy':'多可用区' if zone_count and zone_count > 1 else '单可用区'
                }
            if not result or len(result) < size or (total and page * size >= total):
                break
            page += 1
        count = len(es_dict)
        off,on = sync_es.w2consul('alicloud',account,region,es_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'es同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/es/{region}', data)
        logger.info(f'【JOB】===>alicloud_es {account} {region} {data}')
    except TeaException as e:
        emsg = e.message.split('. ',1)[0]
        logger.error(f"【code:】{e.code}\n【message:】{e.message}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/alicloud/{account}/es/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{e.code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/es/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/es/{region}', data)

def lightserver(account,region):
    ak,sk = consul_kv.get_aksk('alicloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/alicloud/group/{account}')

    config = open_api_models.Config(access_key_id=ak,access_key_secret=sk)
    config.endpoint = f'swas.{region}.aliyuncs.com'
    client = SwasOpen20200601Client(config)

    page_number = 1
    page_size = 100
    lightserver_dict = {}
    runtime = util_models.RuntimeOptions()
    try:
        while True:
            list_instances_request = swas_open20200601_models.ListInstancesRequest(
                region_id=region,
                page_number=page_number,
                page_size=page_size
            )
            response = client.list_instances_with_options(list_instances_request, runtime)
            instances = response.body.instances or []
            total = response.body.total_count or 0
            for i in instances:
                iid = getattr(i,'instance_id',None)
                if not iid:
                    continue
                charge_type = getattr(i,'charge_type',None) or ''
                expired_time = getattr(i,'expired_time',None)
                if charge_type == 'PostPaid' or not expired_time:
                    exp = '按量'
                else:
                    exp = str(expired_time).split('T')[0]
                image = getattr(i,'image',None)
                os_type = (getattr(image,'os_type',None) or '') if image is not None else ''
                ostype = 'windows' if os_type.lower() == 'windows' else 'linux'
                resource_spec = getattr(i,'resource_spec',None)
                cpu = f"{getattr(resource_spec,'cpu',None)}核" if resource_spec is not None and getattr(resource_spec,'cpu',None) is not None else '无'
                mem = f"{getattr(resource_spec,'memory',None)}GB" if resource_spec is not None and getattr(resource_spec,'memory',None) is not None else '无'
                lightserver_dict[iid] = {
                    'name':getattr(i,'instance_name',None) or f"未命名{iid}",
                    'ip':getattr(i,'public_ip_address',None) or getattr(i,'inner_ip_address',None) or '',
                    'region':region,
                    'group':group_dict.get(getattr(i,'resource_group_id',None),'无'),
                    'status':'运行中' if getattr(i,'status',None) == 'Running' else '非运行中',
                    'ostype':ostype,
                    'cpu':cpu,
                    'mem':mem,
                    'exp':exp,
                    'publicip':getattr(i,'public_ip_address',None) or '',
                    'charge':{'PrePaid':'包年包月','PostPaid':'按量付费'}.get(charge_type,charge_type or '')
                }
            if not instances or len(instances) < page_size or page_number * page_size >= total:
                break
            page_number += 1
        count = len(lightserver_dict)
        off,on = sync_lightserver.w2consul('alicloud',account,region,lightserver_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'lightserver同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/lightserver/{region}', data)
        logger.info(f'【JOB】===>alicloud_lightserver {account} {region} {data}')
    except TeaException as e:
        emsg = e.message.split('. ',1)[0]
        logger.error(f"【code:】{e.code}\n【message:】{e.message}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/alicloud/{account}/lightserver/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{e.code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{e.code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/lightserver/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/alicloud/{account}/lightserver/{region}', data)
