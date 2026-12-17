# -*- coding:utf-8 -*-
import requests,json,sys,os,threading
from base64 import b64decode
from config import consul_token,consul_url,consul_kv_cache_ttl
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from units.ttl_cache import TTLCache, Entry
#import myaes

headers = {'X-Consul-Token': consul_token}
CONSUL_TIMEOUT = 15
_session_local = threading.local()

def get_session():
    if not hasattr(_session_local, 'session'):
        session = requests.Session()
        session.headers.update(headers)
        _session_local.session = session
    return _session_local.session

# Consul KV 读取缓存（过期时间由环境变量 consul_kv_cache_ttl 控制，默认 5 秒，0 为关闭）。
# 缓存的是 Consul 的原始响应文本；每次调用仍会重新解码，所以调用方拿到的都是独立的新对象，
# 可以放心修改（原代码就有 upjob_dict['minutes'] = interval 这类用法）。
# 写操作会立即让相关缓存失效，新值最迟在下一次读取时可见。
_kv_cache = TTLCache(default_ttl=consul_kv_cache_ttl, stale_while_error=False)

class _NotCacheable(Exception):
    """内部信号：这次的读取结果不应写入缓存。"""
    def __init__(self, text):
        super().__init__()
        self.text = text

def _cached(url):
    """带缓存地读取 Consul KV，返回原始响应文本。

    - 键不存在（404）或内容为空：返回 None，只缓存 1 秒（键被创建后很快就能读到）
    - Consul 返回其它错误（连接失败、权限错误等）：返回 None 但不缓存，下次读取会重试
    与加缓存之前的行为一致：任何读取失败都按「空」处理，不抛异常。
    """
    if consul_kv_cache_ttl <= 0:
        return _fetch_text(url)[0]

    def load():
        text, cacheable, cache_ttl = _fetch_text(url)
        if not cacheable:
            # 不缓存错误结果：抛出异常让 TTLCache 跳过写入，在这里转回空值
            raise _NotCacheable(text)
        return Entry(text, cache_ttl) if cache_ttl is not None else text

    try:
        return _kv_cache.get(url, load)
    except _NotCacheable as e:
        return e.text

def _fetch_text(url):
    """请求 Consul，返回 (响应文本或 None, 结果是否可以缓存, 单独指定的缓存时间或 None)。"""
    try:
        response = get_session().get(url, timeout=CONSUL_TIMEOUT)
    except requests.RequestException:
        # Consul 连接失败：与原行为一致，按空处理，且不缓存
        return None, False, None
    response.encoding='utf-8'
    if response.status_code == 200:
        return (response.text if response.text != '' else None), True, None
    if response.status_code == 404:
        # 键不存在是正常情况；只短暂缓存，键被创建后很快就能读到
        return None, True, 1
    return None, False, None

def _invalidate(*paths):
    """写入后让相关的读取缓存失效。

    缓存是按请求 URL 存的，一个键被写入后，所有「可能包含它」的查询都要作废：
    - 对它自己或它的祖先路径做的读取（?raw）、递归查询（?recurse）、键名查询（?keys）
    - 对它的子孙路径做的查询（删除时子孙也不存在了）
    不相关的路径不受影响，继续使用缓存。
    """
    base = f'{consul_url}/kv/'
    targets = ['/'.join(p.strip('/').split('/')) for p in paths]
    self_and_ancestors = set()
    for path in targets:
        parts = path.split('/')
        self_and_ancestors.update('/'.join(parts[:i]) for i in range(1, len(parts) + 1))

    def affected(url):
        if not url.startswith(base):
            return False
        queried = url[len(base):].split('?', 1)[0].strip('/')
        if queried in self_and_ancestors:
            return True
        return any(queried.startswith(t + '/') for t in targets)

    _kv_cache.invalidate_if(affected)

def get_value(path):
    url = f'{consul_url}/kv/{path}?raw'
    text = _cached(url)
    return json.loads(text) if text is not None else {}

def get_kv_dict(path):
    url = f'{consul_url}/kv/{path}?recurse'
    text = _cached(url)
    if text is None:
        return {}
    info = json.loads(text)
    kv_dict = {i['Key']:json.loads(b64decode(i['Value']).decode('utf-8')) for i in info if i['Value'] != None}
    return kv_dict

def get_keys_list(path):
    url = f'{consul_url}/kv/{path}?keys'
    text = _cached(url)
    return json.loads(text) if text is not None else []
def put_kv(path,value):
    url = f'{consul_url}/kv/{path}'
    payload = json.dumps(value,ensure_ascii=False).encode("utf-8")
    response = get_session().put(url, data=payload, timeout=CONSUL_TIMEOUT)
    _invalidate(path)
    return response.json()

def del_key(path):
    url = f'{consul_url}/kv/{path}'
    response = get_session().delete(url, timeout=CONSUL_TIMEOUT)
    _invalidate(path)
    if response.status_code == 200:
        return response.json()
    else:
        return None
def del_key_all(path):
    url = f'{consul_url}/kv/{path}?recurse=true'
    response = get_session().delete(url, timeout=CONSUL_TIMEOUT)
    _invalidate(path)
    if response.status_code == 200:
        return response.json()
    else:
        return None

def get_res_services(job_id):
    cloud,account,itype,region = job_id.split('/')
    service = f'{cloud}_{account}_{itype}'
    region = f'and "{region}" in Tags'
    url = f'{consul_url}/agent/services?filter=Service == "{service}" {region}'
    response = get_session().get(url, timeout=CONSUL_TIMEOUT)
    if response.status_code == 200:
        info = response.json()
        res_list = [i['Meta'] for i in info.values()]
        return {'code': 20000,'res_list': res_list}
    else:
        return {'code': 50000, 'data': f'{response.status_code}:{response.text}'}
 
def get_services_meta(services_name):
    url = f'{consul_url}/agent/services?filter=Service == "{services_name}"'
    response = get_session().get(url, timeout=CONSUL_TIMEOUT)
    if response.status_code == 200:
        info = response.json()
        ecs_list = [i['Meta'] for i in info.values()]
        return {'code': 20000,'ecs_list': ecs_list}
    else:
        return {'code': 50000, 'data': f'{response.status_code}:{response.text}'}

def get_services_list_by_region(services_name,region):
    region = f'and "{region}" in Tags and "ON" in Tags'
    url = f'{consul_url}/agent/services?filter=Service == "{services_name}" {region}'
    response = get_session().get(url, timeout=CONSUL_TIMEOUT)
    if response.status_code == 200:
        info = response.json()
        res_list = info.keys()
        return res_list
    else:
        return []

def get_aksk(cloud,account):
    import myaes
    aksk_dict = get_value(f'ConsulManager/assets/{cloud}/aksk/{account}')
    ak = myaes.decrypt(aksk_dict['ak'])
    sk = myaes.decrypt(aksk_dict['sk'])
    return ak, sk

def put_aksk(cloud,account,ak,sk):
    import myaes
    encrypt_aksk = {'ak': myaes.encrypt(ak), 'sk': myaes.encrypt(sk)}
    return put_kv(f'ConsulManager/assets/{cloud}/aksk/{account}', encrypt_aksk)
