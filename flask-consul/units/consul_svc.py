import requests,json,threading
import sys 
sys.path.append("..") 
from config import consul_token,consul_url
from units.config_log import *
headers = {'X-Consul-Token': consul_token}
CONSUL_TIMEOUT = 15
_session_local = threading.local()

def get_session():
    if not hasattr(_session_local, 'session'):
        session = requests.Session()
        session.headers.update(headers)
        _session_local.session = session
    return _session_local.session

def get_sid(iid):
    url = f'{consul_url}/agent/service/{iid}'
    response = get_session().get(url, timeout=CONSUL_TIMEOUT)
    if response.status_code == 200:
        info = response.json()
        return {'code': 20000,'instance':info}
    else:
        return {'code': 50000, 'data': f'{response.status_code}:{response.text}'}

def del_sid(iid):
    reg = get_session().put(f'{consul_url}/agent/service/deregister/{iid}', timeout=CONSUL_TIMEOUT)
    if reg.status_code == 200:
        return {"code": 20000, "data": f"【{iid}】删除成功！"}
    else:
        return {"code": 50000, "data": f"{reg.status_code}【{iid}】{reg.text}"}

def add_sid(instance_dict):
    reg = get_session().put(f'{consul_url}/agent/service/register', data=json.dumps(instance_dict), timeout=CONSUL_TIMEOUT)
    if reg.status_code == 200:
        return {"code": 20000, "data": f"增加成功！"}
    else:
        logger.info(f"{reg.status_code}:{reg.text}")
        return {"code": 50000, "data": f"{reg.status_code}:{reg.text}"}

