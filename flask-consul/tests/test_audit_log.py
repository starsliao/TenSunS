"""写接口审计日志（manager.py 的 audit_write_requests）。

审计日志记录：方法、路径、来源 IP、是否带认证头。不记录请求体与 token 的值。
"""
import ast
import io
import os
import re
import sys
import types
import unittest
from unittest import mock

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

MANAGER = os.path.join(BASE_DIR, 'manager.py')


def extract():
    """从 manager.py 里取出审计相关的两个函数的源码。

    manager.py 在导入时会连接 Consul、注册全部蓝图，无法在单元测试里直接导入，
    所以这里只把这两个函数取出来，放进一个最小的 Flask 应用里执行——执行的是仓库里的真实代码。
    """
    source = io.open(MANAGER, encoding='utf-8').read()
    tree = ast.parse(source)
    wanted = {'audit_write_requests', '_audit_safe'}
    found = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in wanted:
            start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
            found[node.name] = '\n'.join(source.splitlines()[start:node.end_lineno])
    assert set(found) == wanted, f'在 manager.py 里没有找到: {wanted - set(found)}'
    return found


FUNCTIONS = extract()


class AuditLogTest(unittest.TestCase):
    def build(self, enabled=True):
        """建一个最小应用，装上从 manager.py 里取出的审计函数（执行的是仓库里的真实代码）。"""
        from flask import Flask, request
        lines = []

        def info(message):
            lines.append(message)

        app = Flask(__name__)
        # 审计函数带 @app.before_request 装饰器，所以 app 要在执行它之前就放进命名空间
        namespace = {'request': request, 'audit_log': enabled, 'logger': types.SimpleNamespace(info=info), 'app': app}
        for code in FUNCTIONS.values():
            exec(compile(code, MANAGER, 'exec'), namespace)

        @app.route('/api/x', methods=['GET', 'POST', 'PUT', 'DELETE', 'PATCH'])
        def endpoint():
            return 'ok'

        return app, lines, namespace['_audit_safe']

    def setUp(self):
        self.app, self.lines, self._audit_safe = self.build()
        self.client = self.app.test_client()

    def audit_line(self):
        self.assertEqual(len(self.lines), 1, self.lines)
        return self.lines[0]

    def test_write_methods_are_logged(self):
        for method in ('post', 'put', 'delete', 'patch'):
            self.lines.clear()
            getattr(self.client, method)('/api/x')
            self.assertIn(method.upper(), self.audit_line())

    def test_get_is_not_logged(self):
        self.client.get('/api/x')
        self.assertEqual(self.lines, [])

    def test_source_ip_prefers_x_real_ip(self):
        """来源 IP 取 nginx 设置的 X-Real-IP，不用可被客户端任意填写的 X-Forwarded-For。"""
        self.client.post('/api/x', headers={'X-Real-IP': '10.0.0.8', 'X-Forwarded-For': '1.1.1.1, 2.2.2.2', 'X-Token': 't'})
        self.assertIn('来源=10.0.0.8', self.audit_line())
        self.assertNotIn('1.1.1.1', self.audit_line())

    def test_source_ip_falls_back_to_remote_addr(self):
        self.client.post('/api/x')
        self.assertIn('来源=127.0.0.1', self.audit_line())

    def test_token_value_is_never_logged(self):
        self.client.post('/api/x', headers={'Authorization': 'Bearer SECRET-TOKEN-VALUE', 'X-Token': 'ANOTHER-SECRET'})
        line = self.audit_line()
        self.assertIn('认证=是', line)
        self.assertNotIn('SECRET', line)

    def test_request_body_is_never_logged(self):
        self.client.post('/api/x', json={'password': 'SUPER-PASSWORD', 'ak': 'AK-SECRET', 'sk': 'SK-SECRET'})
        self.assertNotIn('PASSWORD', self.audit_line())
        self.assertNotIn('SECRET', self.audit_line())

    def test_no_token_marked_as_such(self):
        self.client.post('/api/x')
        self.assertIn('认证=否', self.audit_line())

    def test_newline_in_path_cannot_forge_a_log_line(self):
        """URL 编码的换行符解码后会进入 request.path；写入日志前必须转义，
        否则任何人都能在审计日志里伪造出一条记录。"""
        from urllib.parse import quote
        forged = quote('x\n【审计】DELETE /api/fake 来源=9.9.9.9 认证=是')
        self.client.post('/api/' + forged)
        line = self.audit_line()
        # 修复是否有效，看的是「这一条记录有没有被拆成多行」：
        # 路径里那段伪造的文字本来就含有「【审计】」字样，所以不能靠数它出现的次数来判断
        self.assertNotIn('\n', line, '换行符不能原样写入日志，否则会多出一条伪造的记录')
        self.assertNotIn('\r', line)
        self.assertIn('\\x0a', line, '换行符应以可见的转义形式保留，便于排查')
        self.assertTrue(line.startswith('【审计】POST /api/x\\x0a'), line)

    def test_carriage_return_and_ansi_escape_are_escaped(self):
        for char, escaped in (('\r', '\\x0d'), ('\x1b', '\\x1b'), ('\x00', '\\x00'), ('\t', '\\x09')):
            with self.subTest(char=escaped):
                self.assertEqual(self._audit_safe(f'a{char}b'), f'a{escaped}b')

    def test_normal_text_is_unchanged(self):
        for text in ('/api/selfnode/service', '/api/云资源', '10.0.0.1', 'a b', '', "it's"):
            with self.subTest(text=text):
                self.assertEqual(self._audit_safe(text), text)

    def test_can_be_disabled(self):
        app, lines, _ = self.build(enabled=False)
        app.test_client().post('/api/x')
        self.assertEqual(lines, [])


class AuditConfigTest(unittest.TestCase):
    def test_switch_reads_common_truthy_values(self):
        SOURCE = io.open(os.path.join(BASE_DIR, 'config.py'), encoding='utf-8').read()
        VALID = {'consul_token': 'abc', 'admin_passwd': 'pw', 'consul_url': 'http://consul:8500/v1'}
        expected = {'true': True, '1': True, 'yes': True, 'on': True, 'TRUE': True, 'false': False, '0': False, 'no': False, '': True}
        for raw, want in expected.items():
            with self.subTest(value=raw):
                namespace = {'__name__': 'config', '__file__': os.path.join(BASE_DIR, 'config.py')}
                with mock.patch.dict(os.environ, {**VALID, 'audit_log': raw}, clear=True):
                    exec(compile(SOURCE, namespace['__file__'], 'exec'), namespace)
                self.assertIs(namespace['audit_log'], want)


class NginxConfigTest(unittest.TestCase):
    def test_proxy_passes_real_client_ip(self):
        """nginx 要把客户端地址传给后端，否则审计日志里的来源 IP 全是 nginx 容器的地址。"""
        path = os.path.join(os.path.dirname(BASE_DIR), 'vue-consul', 'http-ops.conf')
        conf = io.open(path, encoding='utf-8').read()
        self.assertRegex(conf, r'proxy_set_header\s+X-Real-IP\s+\$remote_addr\s*;')
        self.assertRegex(conf, r'proxy_set_header\s+X-Forwarded-For\s+\$proxy_add_x_forwarded_for\s*;')
        self.assertRegex(conf, r'proxy_pass\s+http://flask-consul:2026\s*;')
        self.assertRegex(conf, r'proxy_read_timeout\s+60s\s*;', '读超时应与后端 gunicorn 的 --timeout 一致')


if __name__ == '__main__':
    unittest.main()
