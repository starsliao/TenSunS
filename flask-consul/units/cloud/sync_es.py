#!/usr/bin/python3
import requests,json
from units import consul_kv
from config import consul_token,consul_url,vendors,regions
from units.config_log import *
headers = {'X-Consul-Token': consul_token}
geturl = f'{consul_url}/agent/services'
delurl = f'{consul_url}/agent/service/deregister'
puturl = f'{consul_url}/agent/service/register'
def w2consul(vendor,account,region,es_dict):
    service_name = f'{vendor}_{account}_es'
    params = {'filter': f'Service == "{service_name}" and "{region}" in Tags and Meta.account == "{account}"'}
    try:
        consul_es_iid_list = requests.get(geturl, headers=headers, params=params, timeout=15).json().keys()
    except:
        consul_es_iid_list = []

    #在consul中删除云厂商不存在的es
    for del_es in [x for x in consul_es_iid_list if x not in es_dict.keys()]:
        dereg = requests.put(f'{delurl}/{del_es}', headers=headers, timeout=15)
        if dereg.status_code == 200:
            logger.info(f"code: 20000, data: {account}-删除成功！")
        else:
            logger.info(f"code: 50000, data: {dereg.status_code}:{dereg.text}")
    off,on = 0,0
    for k,v in es_dict.items():
        iid = k
        #对consul中关机的es做标记。
        if v['status'] in ['SHUTDOWN','Unavailable','Inactive','Released','非运行中']:
            off = off + 1
            tags = ['OFF', v['itype'] or '未知', v['ver'] or '未知', region]
            stat = 'off'
        else:
            on = on + 1
            tags = ['ON', v['itype'] or '未知', v['ver'] or '未知', region]
            stat = 'on'
        custom_es = consul_kv.get_value(f'ConsulManager/assets/sync_es_custom/{iid}')
        port = custom_es.get('port')
        ip = custom_es.get('ip')
        exporter = custom_es.get('exporter')
        if port == None:
            port = v['port']
        if ip == None:
            ip = v['domain']
        if exporter == None:
            exporter = ''
        instance = f'{ip}:{port}'
        data = {
            'id': iid,
            'name': service_name,
            'Address': ip,
            'port': int(port),
            'tags': tags,
            'Meta': {
                'iid': iid,
                'name': v['name'] or '',
                'region': regions[vendor].get(region,'未找到'),
                'group': v['group'] or '无',
                'instance': instance,
                'account': account,
                'itype': v['itype'] or '未知',
                'vendor': vendors.get(vendor,'未找到'),
                'ver': v['ver'] or '',
                'exp': v['exp'] or '按量',
                'stat': stat,
                'statustext': v.get('statustext','') or '',
                'cpu': v.get('cpu','') or '无',
                'mem': v.get('mem','') or '无',
                'disk': v.get('disk','') or '无',
                'nodenum': str(v.get('nodenum','')),
                'nodetype': v.get('nodetype','') or '',
                'kibana': v.get('kibana','') or '',
                'domain': v.get('domain','') or '',
                'ip': v.get('ip','') or '',
                'vpc': v.get('vpc','') or '',
                'subnet': v.get('subnet','') or '',
                'deploy': v.get('deploy','') or '',
                'exporter': exporter
            },
            "check": {
                "tcp": f"{ip}:{port}",
                "interval": "60s"
            }
        }
        reg = requests.put(puturl, headers=headers, data=json.dumps(data), timeout=15)
        if reg.status_code == 200:
            pass
        else:
            logger.info(f"{account}:code: 5000, data: {reg.status_code}:{reg.text}")
    return off,on
