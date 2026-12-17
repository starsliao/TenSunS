#!/usr/bin/python3
import requests,json
from units import consul_kv
from config import consul_token,consul_url,vendors,regions
from units.config_log import *
headers = {'X-Consul-Token': consul_token}
geturl = f'{consul_url}/agent/services'
delurl = f'{consul_url}/agent/service/deregister'
puturl = f'{consul_url}/agent/service/register'
def w2consul(vendor,account,region,lightserver_dict):
    service_name = f'{vendor}_{account}_lightserver'
    params = {'filter': f'Service == "{service_name}" and "{region}" in Tags and Meta.account == "{account}"'}
    try:
        consul_lightserver_iid_list = requests.get(geturl, headers=headers, params=params, timeout=15).json().keys()
    except:
        consul_lightserver_iid_list = []

    #在consul中删除云厂商不存在的轻量服务器
    for del_lightserver in [x for x in consul_lightserver_iid_list if x not in lightserver_dict.keys()]:
        dereg = requests.put(f'{delurl}/{del_lightserver}', headers=headers, timeout=15)
        if dereg.status_code == 200:
            logger.info(f"code: 20000, data: {account}-删除成功！")
        else:
            logger.info(f"code: 50000, data: {dereg.status_code}:{dereg.text}")
    off,on = 0,0
    for k,v in lightserver_dict.items():
        iid = k
        #对consul中关机的轻量服务器做标记。
        if v['status'] in ['SHUTOFF','Stopped','STOPPED','非运行中']:
            off = off + 1
            tags = ['OFF', v['ostype'] or 'linux', region]
            stat = 'off'
        else:
            on = on + 1
            tags = ['ON', v['ostype'] or 'linux', region]
            stat = 'on'
        custom_lightserver = consul_kv.get_value(f'ConsulManager/assets/sync_lightserver_custom/{iid}')
        port = custom_lightserver.get('port')
        ip = custom_lightserver.get('ip')
        if port == None:
            port = 9100 if v.get('ostype','linux') == 'linux' else 9182
        if ip == None:
            ip = v.get('ip')
            if isinstance(ip,list):
                ip = ip[0] if ip else ''
            ip = ip or ''
        instance = f'{ip}:{port}'
        data = {
            'id': iid,
            'name': service_name,
            'Address': ip,
            'port': port,
            'tags': tags,
            'Meta': {
                'iid': iid,
                'name': v.get('name') or '',
                'region': regions[vendor].get(region,'未找到'),
                'group': v.get('group') or '无',
                'instance': instance,
                'account': account,
                'vendor': vendors.get(vendor,'未找到'),
                'os': v.get('ostype') or 'linux',
                'cpu': v.get('cpu') or '无',
                'mem': v.get('mem') or '无',
                'exp': v.get('exp') or '按量',
                'stat': stat,
                'statustext': '运行中' if stat == 'on' else '已关机',
                'ip': ip or '',
                'publicip': v.get('publicip') or '',
                'charge': v.get('charge') or ''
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
