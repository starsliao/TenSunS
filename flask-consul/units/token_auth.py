import time
from flask_httpauth import HTTPTokenAuth
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from units import consul_kv
from units.config_log import logger

# 登录 token 的签名密钥（保存在 Consul，manager.py 启动时会自动初始化）
secret_key = consul_kv.get_value('ConsulManager/assets/secret/skey')['sk']
# token 有效期：8 小时（秒）
TOKEN_MAX_AGE = 28800
s = URLSafeTimedSerializer(secret_key, salt='tensuns-login-token')
auth = HTTPTokenAuth()


def generate_token(username):
    """签发登录 token：载荷只放用户名和签发时间，不包含密码等敏感信息。"""
    return s.dumps({'username': username, 'iat': int(time.time())})


def verify_token(token):
    """校验 token：签名正确且未过期才算通过。"""
    try:
        s.loads(token, max_age=TOKEN_MAX_AGE)
    except SignatureExpired:
        return False
    except BadSignature:
        return False
    except Exception as e:
        logger.error(f"【login】认证异常,{e}")
        return False
    return True


# flask-httpauth 通过装饰器注册校验函数
auth.verify_token(verify_token)


@auth.error_handler
def unauthorized():
    return {"code": 50000, "data": "403：认证异常，请重新登录！"}, 200
