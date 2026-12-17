from Tea.exceptions import TeaException
import boto3
from botocore.exceptions import ClientError

import sys,datetime,hashlib,math,traceback
from units import consul_kv,consul_svc
from units.cloud import sync_ecs,sync_rds,sync_redis,notify
from units.config_log import *

def exp(account,collect_days,notify_days,notify_amount):
    pass

def _aws_error(e):
    """Return (code, message) for boto3 ClientError or TeaException."""
    if isinstance(e, ClientError):
        err = e.response.get('Error', {}) if isinstance(e.response, dict) else {}
        code = err.get('Code', 'ClientError')
        message = err.get('Message', str(e))
        return code, message.split('. ', 1)[0]
    return e.code, e.message.split('. ', 1)[0]

def group(account):
    try:
        now = datetime.datetime.now().strftime('%m.%d/%H:%M')
        group_dict = {"1": "1"} # AWS没有资产组概念
        consul_kv.put_kv(f'ConsulManager/assets/awscloud/group/{account}',group_dict)
        count = len(group_dict)
        data = {'count':count,'update':now,'status':20000,'msg':f'同步资源组成功！总数：{count}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/group', data)
        logger.info(f'【JOB】===>awscloud_group {account} {data}')
    except TeaException as e:
        emsg = e.message.split('. ',1)[0]
        logger.error(f"【code:】{e.code}\n【message:】{emsg}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/awscloud/{account}/group')
        if data == {}:
            data = {'count':'无','update':f'失败{e.code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{e.code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/group', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/group', data)

def ecs(account,region,isextip=False):
    ak,sk = consul_kv.get_aksk('awscloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/awscloud/group/{account}')  # {"1":"1"}

    ecs_dict = {}
    try:
        ec2 = boto3.client(
            "ec2",
            aws_access_key_id=ak,
            aws_secret_access_key=sk,
            region_name=region,
        )
        # describe_instances is paginated (NextToken/MaxResults); without this,
        # only the first page of reservations is returned.
        paginator = ec2.get_paginator('describe_instances')
        for page in paginator.paginate():
            for reservations in page.get('Reservations', []):
                for instances in reservations.get('Instances', []):
                    InstanceId = instances["InstanceId"]
                    ecs_dict_temp = {InstanceId: {}}
                    name = InstanceId
                    for tag in instances.get("Tags", []):
                        if tag.get("Key") == "Name" and tag.get("Value"):
                            name = tag["Value"]
                    ecs_dict_temp[InstanceId]["name"] = name
                    ecs_dict_temp[InstanceId]["group"] = "无"
                    platform_details = instances.get("PlatformDetails") or instances.get("Platform") or ""
                    ecs_dict_temp[InstanceId]["ostype"] = "windows" if "win" in platform_details.lower() else "linux"
                    state = (instances.get("State") or {}).get("Name", "")
                    ecs_dict_temp[InstanceId]["status"] = "Stopped" if state in ("stopped", "stopping", "shutting-down", "terminated") else state
                    ecs_dict_temp[InstanceId]["region"] = region
                    private_ip = instances.get("PrivateIpAddress") or ""
                    public_ip = instances.get("PublicIpAddress") or ""
                    ecs_dict_temp[InstanceId]["ip"] = public_ip if isextip and public_ip else private_ip
                    cpu_options = instances.get("CpuOptions") or {}
                    cores = (cpu_options.get("CoreCount") or 0) * (cpu_options.get("ThreadsPerCore") or 0)
                    ecs_dict_temp[InstanceId]["cpu"] = f'{cores}核' if cores else "0"
                    ecs_dict_temp[InstanceId]["mem"] = "0"
                    ecs_dict_temp[InstanceId]["exp"] = "按量" # AWS仅按量
                    ecs_dict.update(ecs_dict_temp)

        count = len(ecs_dict)
        off,on = sync_ecs.w2consul('awscloud',account,region,ecs_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'ECS同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/ecs/{region}', data)
        logger.info(f'【JOB】===>awscloud_ecs {account} {region} {data}')
    except (TeaException, ClientError) as e:
        code, emsg = _aws_error(e)
        logger.error(f"【code:】{code}\n【message:】{emsg}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/awscloud/{account}/ecs/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/ecs/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/ecs/{region}', data)

def redis(account,region):
    ak,sk = consul_kv.get_aksk('awscloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/awscloud/group/{account}')

    redis_dict = {}
    try:
        elasticache = boto3.client(
            'elasticache',
            aws_access_key_id=ak,
            aws_secret_access_key=sk,
            region_name=region,
        )
        # ShowCacheNodeInfo=True is required to get CacheNodes[].Endpoint;
        # there is no PrivateIp field on CacheCluster.
        paginator = elasticache.get_paginator('describe_cache_clusters')
        for page in paginator.paginate(ShowCacheNodeInfo=True):
            for rdb in page.get("CacheClusters", []):
                CacheClusterId = rdb["CacheClusterId"]
                redis_dict_temp = {CacheClusterId: {}}
                endpoint = rdb.get("ConfigurationEndpoint") or {}
                if not endpoint:
                    cache_nodes = rdb.get("CacheNodes") or []
                    endpoint = (cache_nodes[0].get("Endpoint") if cache_nodes else {}) or {}
                domain = endpoint.get("Address") or ""
                port = endpoint.get("Port") or 6379
                redis_dict_temp[CacheClusterId]["name"] = rdb["CacheClusterId"]
                redis_dict_temp[CacheClusterId]["domain"] = domain
                redis_dict_temp[CacheClusterId]["ip"] = domain
                redis_dict_temp[CacheClusterId]["port"] = port
                redis_dict_temp[CacheClusterId]["region"] = region
                redis_dict_temp[CacheClusterId]["group"] = rdb.get("ReplicationGroupId") or "无"
                raw_status = rdb.get("CacheClusterStatus") or ""
                redis_dict_temp[CacheClusterId]["status"] = "非运行中" if raw_status in ("deleted", "deleting", "incompatible-network", "restore-failed") else raw_status
                redis_dict_temp[CacheClusterId]["itype"] = rdb.get("Engine") or "redis"
                redis_dict_temp[CacheClusterId]["ver"] = rdb.get("EngineVersion") or ""
                redis_dict_temp[CacheClusterId]["mem"] = "0"
                redis_dict_temp[CacheClusterId]["exp"] = "按量"
                redis_dict.update(redis_dict_temp)

        count = len(redis_dict)
        off,on = sync_redis.w2consul('awscloud',account,region,redis_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'redis同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/redis/{region}', data)
        logger.info(f'【JOB】===>awscloud_redis {account} {region} {data}')
    except (TeaException, ClientError) as e:
        code, emsg = _aws_error(e)
        logger.error(f"【code:】{code}\n【message:】{emsg}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/awscloud/{account}/redis/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/redis/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/redis/{region}', data)

def rds(account,region):
    ak,sk = consul_kv.get_aksk('awscloud',account)
    now = datetime.datetime.now().strftime('%m.%d/%H:%M')
    group_dict = consul_kv.get_value(f'ConsulManager/assets/awscloud/group/{account}')

    rds_dict = {}
    try:
        rds = boto3.client(
            "rds",
            aws_access_key_id=ak,
            aws_secret_access_key=sk,
            region_name=region,
        )
        # describe_db_instances is paginated (Marker/MaxRecords).
        paginator = rds.get_paginator('describe_db_instances')
        for page in paginator.paginate():
            for db in page.get("DBInstances", []):
                DBInstanceId = db["DBInstanceIdentifier"]
                rds_dict_temp = {DBInstanceId: {}}
                endpoint = db.get("Endpoint") or {}
                raw_status = db.get("DBInstanceStatus") or ""
                rds_dict_temp[DBInstanceId]["name"] = db["DBInstanceIdentifier"]
                rds_dict_temp[DBInstanceId]["domain"] = endpoint.get("Address") or ""
                rds_dict_temp[DBInstanceId]["ip"] = endpoint.get("Address") or ""
                rds_dict_temp[DBInstanceId]["port"] = endpoint.get("Port") or 0
                rds_dict_temp[DBInstanceId]["region"] = region
                rds_dict_temp[DBInstanceId]["group"] = db.get("DBClusterIdentifier") or "无"
                rds_dict_temp[DBInstanceId]["status"] = "非运行中" if raw_status in ("stopped", "stopping", "deleting", "deleted", "failed", "incompatible-restore") else raw_status
                rds_dict_temp[DBInstanceId]["itype"] = db.get("Engine") or ""
                rds_dict_temp[DBInstanceId]["ver"] = db.get("EngineVersion") or ""
                rds_dict_temp[DBInstanceId]["exp"] = "按量"
                rds_dict_temp[DBInstanceId]["cpu"] = "0"
                rds_dict_temp[DBInstanceId]["mem"] = "0"
                rds_dict_temp[DBInstanceId]["disk"] = "0"
                rds_dict.update(rds_dict_temp)

        count = len(rds_dict)
        off,on = sync_rds.w2consul('awscloud',account,region,rds_dict)
        data = {'count':count,'update':now,'status':20000,'on':on,'off':off,'msg':f'rds同步成功！总数：{count}，开机：{on}，关机：{off}'}
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/rds/{region}', data)
        logger.info(f'【JOB】===>awscloud_rds {account} {region} {data}')
    except (TeaException, ClientError) as e:
        code, emsg = _aws_error(e)
        logger.error(f"【code:】{code}\n【message:】{emsg}\n{traceback.format_exc()}")
        data = consul_kv.get_value(f'ConsulManager/record/jobs/awscloud/{account}/rds/{region}')
        if data == {}:
            data = {'count':'无','update':f'失败{code}','status':50000,'msg':emsg}
        else:
            data['update'] = f'失败{code}'
            data['msg'] = emsg
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/rds/{region}', data)
    except Exception as e:
        logger.error(f'{e}\n{traceback.format_exc()}')
        data = {'count':'无','update':f'失败','status':50000,'msg':str(e)}
        consul_kv.put_kv(f'ConsulManager/record/jobs/awscloud/{account}/rds/{region}', data)
