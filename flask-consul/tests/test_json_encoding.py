"""接口返回的 JSON 里中文不转义（manager.py 里的两项 JSON 设置）。

项目里有两套序列化路径：Flask 自带的 jsonify 读 app.json 的设置，
flask-restful 的接口读 app.config['RESTFUL_JSON']。只设置其中一项，另一条路径的中文仍会被转义成 \\uXXXX。
manager.py 导入时会连接 Consul，所以这里从源码中取出相关语句，在最小应用上验证效果。
"""
import ast
import io
import os
import sys
import types
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

MANAGER = os.path.join(BASE_DIR, 'manager.py')


def json_settings_from_manager():
    """取出 manager.py 里 app.json.* 与 app.config['RESTFUL_JSON'] 的赋值语句。"""
    source = io.open(MANAGER, encoding='utf-8').read()
    statements = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = ast.unparse(node.targets[0])
        if target.startswith('app.json.') or target == "app.config['RESTFUL_JSON']":
            statements.append((target, ast.unparse(node.value)))
    return statements


class JsonEncodingTest(unittest.TestCase):
    def setUp(self):
        from flask import Flask, jsonify
        from flask_restful import Api, Resource

        self.statements = json_settings_from_manager()
        self.app = Flask(__name__)
        for target, value in self.statements:
            exec(compile(f'{target} = {value}', MANAGER, 'exec'), {'app': self.app})
        self.jsonify = jsonify

        class Echo(Resource):
            def get(inner_self):
                return {'code': 20000, 'data': '同步成功！总数：3', 'items': ['阿里云', '腾讯云']}

        self.echo_class = Echo

    def flask_restful_response(self):
        from flask_restful import Api
        api = Api(self.app)
        api.add_resource(self.echo_class, '/api/echo')
        return self.app.test_client().get('/api/echo')

    def test_manager_sets_both_paths(self):
        targets = [t for t, _ in self.statements]
        self.assertIn('app.json.ensure_ascii', targets, 'Flask 自带的 jsonify 路径')
        self.assertIn("app.config['RESTFUL_JSON']", targets, 'flask-restful 路径：它只读这个配置项')

    def test_flask_restful_output_keeps_chinese(self):
        """项目里绝大多数接口是 flask-restful 的 Resource。"""
        response = self.flask_restful_response()
        text = response.get_data(as_text=True)
        self.assertIn('同步成功！总数：3', text, '中文应直接输出')
        self.assertNotIn('\\u', text, '不应出现 \\uXXXX 转义')
        self.assertEqual(response.get_json()['items'], ['阿里云', '腾讯云'])

    def test_flask_jsonify_keeps_chinese(self):
        self.app.add_url_rule('/jsonify', 'jsonify', view_func=lambda: self.jsonify({'data': '同步成功！'}))
        text = self.app.test_client().get('/jsonify').get_data(as_text=True)
        self.assertIn('同步成功！', text)
        self.assertNotIn('\\u', text)

    def test_setting_only_app_json_is_not_enough(self):
        """对照：只设置 app.json 时，flask-restful 的输出仍然是转义的——说明两项都需要。"""
        from flask import Flask
        from flask_restful import Api
        app = Flask('only_app_json')
        app.json.ensure_ascii = False
        Api(app).add_resource(self.echo_class, '/api/echo')
        text = app.test_client().get('/api/echo').get_data(as_text=True)
        self.assertIn('\\u', text, '只设置 app.json 时中文仍被转义')

    def test_json_still_parses_correctly(self):
        data = self.flask_restful_response().get_json()
        self.assertEqual(data, {'code': 20000, 'data': '同步成功！总数：3', 'items': ['阿里云', '腾讯云']})


if __name__ == '__main__':
    unittest.main()
