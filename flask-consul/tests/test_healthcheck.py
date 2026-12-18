"""部署相关：docker compose 使用的健康检查接口，在全新环境（Consul 是空的）下的行为。

后端容器的健康检查访问 GET /api/login/logo。如果它在全新部署时不返回 200，
健康检查就永远不通过，前端（depends_on: service_healthy）就永远不启动。
"""
import os
import sys
import types
import unittest
from unittest import mock

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import load_module  # noqa: E402


class HealthEndpointTest(unittest.TestCase):
    def setUp(self):
        from flask import Flask, Request

        # 全新的 Consul：所有键都不存在，读取一律返回空
        fake_kv = types.ModuleType('units.consul_kv')
        fake_kv.get_value = lambda path: {}
        fake_kv.get_kv_dict = lambda path: {}
        fake_kv.get_keys_list = lambda path: []
        fake_kv.put_kv = lambda path, value: True
        fake_kv.get_session = lambda: None
        fake_auth = types.ModuleType('units.token_auth')
        fake_auth.auth = types.SimpleNamespace(login_required=lambda fn: fn)
        config = types.SimpleNamespace(consul_token='t', consul_url='http://consul:8500/v1', admin_passwd='pw')
        login, restore = load_module(
            'views.login', secret={'sk': 'k' * 32}, config=config, consul=fake_kv,
            extra_stubs={'units.token_auth': fake_auth,
                         'units.ldap.LdapUser': types.SimpleNamespace(Ldap=object)})
        self.addCleanup(restore)
        self.login_module = login

        class LenientJsonRequest(Request):
            # 与 manager.py 一致：让不带 JSON 请求体的 GET 请求也能通过 reqparse
            def get_json(self, force=False, silent=False, cache=True):
                return super().get_json(force=force, silent=True, cache=cache)

        app = Flask(__name__)
        app.request_class = LenientJsonRequest
        app.register_blueprint(login.blueprint)
        self.client = app.test_client()

    def test_logo_endpoint_returns_200_on_fresh_install(self):
        response = self.client.get('/api/login/logo')
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:200])
        body = response.get_json()
        self.assertEqual(body['code'], 20000)
        self.assertEqual(body['data'], 'default', '没有自定义 Logo 时返回 default')

    def test_curl_healthcheck_command_succeeds(self):
        """健康检查命令是 curl -fsS：遇到 4xx/5xx 会以非零状态退出。这里确认接口不会导致它失败。"""
        response = self.client.get('/api/login/logo')
        self.assertLess(response.status_code, 400, 'curl -f 在 4xx/5xx 时失败')

    def test_endpoint_reachable_without_auth_header(self):
        """健康检查不带登录令牌，接口必须允许匿名访问。"""
        response = self.client.get('/api/login/logo', headers={})
        self.assertEqual(response.status_code, 200)

    def test_read_is_public_but_writes_are_not_the_healthcheck_target(self):
        """健康检查只访问 GET。这里确认它访问的确实是不需要登录的读取接口：
        同一个资源上，修改 Logo 的写操作受登录保护，不会被健康检查触发。"""
        import inspect
        source = inspect.getsource(self.login_module.Logo)
        # 装饰器写在 def 的上一行，所以「写操作」的区间要从 class Logo 开始，到 def get 之前为止
        write_section = source[:source.index('    def get(self, logo_opt):')]
        read_section = source[source.index('    def get(self, logo_opt):'):]
        self.assertIn('def post(self, logo_opt):', write_section, '对照前提：这个类确实有写操作')
        self.assertIn('login_required', write_section, '写操作应受登录保护')
        self.assertNotIn('login_required', read_section, '读取操作不需要登录，健康检查才能访问')

class ComposeHealthcheckTest(unittest.TestCase):
    def test_backend_healthcheck_uses_this_endpoint(self):
        import io
        text = io.open(os.path.join(os.path.dirname(BASE_DIR), 'docker-compose.yml'), encoding='utf-8').read()
        self.assertIn('curl -fsS -o /dev/null http://127.0.0.1:2026/api/login/logo', text)

    def test_consul_healthcheck_uses_consul_binary(self):
        """Consul 用的是原来那个私有镜像，里面有没有 wget/curl 无法确认，
        所以健康检查只能用镜像里必然存在的 consul 命令。"""
        import io
        text = io.open(os.path.join(os.path.dirname(BASE_DIR), 'docker-compose.yml'), encoding='utf-8').read()
        self.assertIn('consul members -http-addr=http://127.0.0.1:8500', text)
        self.assertNotIn('wget', text, 'Consul 的健康检查不应依赖 wget（镜像里是否有它未经验证）')


if __name__ == '__main__':
    unittest.main()
