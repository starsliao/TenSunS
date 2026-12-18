"""config.py 的配置校验测试：必填项、格式、占位符识别。

config.py 在模块顶层就执行校验并在失败时抛出 RuntimeError，
所以每个用例都是在设置了环境变量之后重新执行一遍模块源码。
"""
import io
import os
import unittest
from unittest import mock

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config.py')
SOURCE = io.open(CONFIG_PATH, encoding='utf-8').read()

# 测试用的合法配置。令牌是一个明显虚构的值（全 0 的 UUID 格式），不使用任何真实凭据。
VALID = {'consul_token': '00000000-0000-4000-8000-000000000000',
         'consul_url': 'http://consul:8500/v1', 'admin_passwd': 'real-password'}


def load(env):
    """在给定的环境变量下执行 config.py，返回 (模块命名空间 或 None, 错误信息 或 None)。"""
    with mock.patch.dict(os.environ, env, clear=True):
        namespace = {'__name__': 'config', '__file__': CONFIG_PATH}
        try:
            exec(compile(SOURCE, CONFIG_PATH, 'exec'), namespace)  # noqa: S102 - 被测对象就是配置模块本身
        except RuntimeError as e:
            return None, str(e)
    return namespace, None


class RequiredConfigTest(unittest.TestCase):
    def test_valid_config_passes(self):
        module, error = load(VALID)
        self.assertIsNone(error)
        self.assertEqual(module['consul_token'], VALID['consul_token'])

    def test_missing_values_fail_with_message(self):
        _, error = load({})
        self.assertIsNotNone(error)
        for name in ('consul_token', 'consul_url', 'admin_passwd'):
            self.assertIn(name, error)

    def test_empty_string_counts_as_missing(self):
        _, error = load({**VALID, 'admin_passwd': ''})
        self.assertIn('未配置 admin_passwd', error)

    def test_url_must_be_http_and_end_with_v1(self):
        for bad, fragment in (('consul:8500/v1', '必须以 http://'), ('ftp://consul:8500/v1', '必须以 http://'),
                              ('http://consul:8500', '必须以 /v1 结尾'), ('http://consul:8500/v2', '必须以 /v1 结尾')):
            with self.subTest(url=bad):
                _, error = load({**VALID, 'consul_url': bad})
                self.assertIn(fragment, error)

    def test_trailing_slash_is_normalized(self):
        """地址末尾带斜杠时，读取后就去掉。

        代码里是以 f'{consul_url}/kv/...' 的方式拼接的；如果末尾留着斜杠，会拼出 //v1//kv/，
        Consul 会用 301 重定向，而 PUT / DELETE 被重定向时会被改成 GET，写入会「看起来成功」却没有保存。
        """
        for raw, expected in (('http://consul:8500/v1/', 'http://consul:8500/v1'),
                              ('http://consul:8500/v1//', 'http://consul:8500/v1'),
                              ('http://consul:8500/v1', 'http://consul:8500/v1')):
            with self.subTest(url=raw):
                module, error = load({**VALID, 'consul_url': raw})
                self.assertIsNone(error, error)
                self.assertEqual(module['consul_url'], expected)

    def test_surrounding_whitespace_is_stripped(self):
        """粘贴地址时多带一个空格或制表符是很常见的事，不应该因此启动失败。"""
        for raw in (' http://consul:8500/v1', 'http://consul:8500/v1 ', '\thttp://consul:8500/v1\t'):
            with self.subTest(url=raw):
                module, error = load({**VALID, 'consul_url': raw})
                self.assertIsNone(error, error)
                self.assertEqual(module['consul_url'], 'http://consul:8500/v1')

    def test_token_and_password_are_not_stripped(self):
        """token 与密码不做归一化：首尾的空白是值的一部分，悄悄去掉会让人以为是另一个凭据。"""
        module, error = load({**VALID, 'consul_token': ' abc ', 'admin_passwd': ' pw '})
        self.assertIsNone(error)
        self.assertEqual(module['consul_token'], ' abc ')
        self.assertEqual(module['admin_passwd'], ' pw ')

    def test_whitespace_only_url_is_rejected_as_missing(self):
        _, error = load({**VALID, 'consul_url': '   '})
        self.assertIn('未配置 consul_url', error)

    def test_https_is_accepted(self):
        _, error = load({**VALID, 'consul_url': 'https://consul.internal:8501/v1'})
        self.assertIsNone(error)


class PlaceholderTest(unittest.TestCase):
    """安装脚本模板里用的是占位符；用户忘了改时不应「成功」启动。"""

    def test_script_placeholders_are_rejected(self):
        cases = {
            'consul_token': ('xxxxx-xxxxx-xxxxx', 'consul_token 还是安装脚本里的占位符'),
            'admin_passwd': ('xxxxxxxx', 'admin_passwd 还是安装脚本里的占位符'),
            'consul_url': ('http://x.x.x.x:8500/v1', 'consul_url 还是安装脚本里的占位符'),
        }
        for key, (value, fragment) in cases.items():
            with self.subTest(key=key):
                _, error = load({**VALID, key: value})
                self.assertIn(fragment, error)

    def test_x_only_tokens_are_rejected(self):
        """Consul token 是 UUID 形式；由 x 组成的值只会是没改过的占位符。"""
        for value in ('xxxx-xxxx', 'xxxx xxxx xxxx', 'XXXXXXXX-XXXX'):
            with self.subTest(value=value):
                _, error = load({**VALID, 'consul_token': value})
                self.assertIn('consul_token 还是安装脚本里的占位符', error)

    def test_partially_edited_address_is_rejected(self):
        _, error = load({**VALID, 'consul_url': 'http://10.x.x.x:8500/v1'})
        self.assertIn('consul_url 还是安装脚本里的占位符', error)

    def test_real_values_containing_x_are_accepted(self):
        """占位符规则不能误伤真实取值。"""
        accepted = {
            'consul_url': ('http://192.168.1.10:8500/v1', 'http://consul:8500/v1',
                           'http://proxy.x.example.com:8500/v1', 'http://xenon-host:8500/v1'),
            'admin_passwd': ('Xx123', 'x', 'maxixuxi', 'xxxx', 'xx-xx', 'P@ssw0rd!x'),
            'consul_token': ('x', 'xxxx', 'a1b2c3', '00000000-1111-2222-3333-444444444444'),
        }
        for key, values in accepted.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    _, error = load({**VALID, key: value})
                    self.assertIsNone(error, f'{key}={value!r} 是合理的真实值，不应被当成占位符: {error}')

    def test_short_x_runs_are_not_placeholders(self):
        """少于 8 个 x 的值不算占位符（安装脚本里的占位符都是 8 个以上）。"""
        _, error = load({**VALID, 'admin_passwd': 'xxxxxxx'})
        self.assertIsNone(error)


class OptionalConfigTest(unittest.TestCase):
    def test_defaults(self):
        module, error = load(VALID)
        self.assertIsNone(error)
        self.assertEqual(module['log_level'], 'INFO')
        self.assertEqual(module['sd_token'], '')
        self.assertEqual(module['sd_refresh_interval'], 30)
        self.assertEqual(module['cors_origins'], [])
        self.assertTrue(module['audit_log'])
        self.assertEqual(module['consul_kv_cache_ttl'], 5)
        self.assertEqual(module['metrics_cache_ttl'], 30)

    def test_sd_settings_are_preserved(self):
        """codex 实现的 HTTP SD 用到的两项配置，行为保持不变。"""
        module, _ = load({**VALID, 'sd_token': 'secret', 'sd_refresh_interval': '120'})
        self.assertEqual(module['sd_token'], 'secret')
        self.assertEqual(module['sd_refresh_interval'], 120)
        module, _ = load({**VALID, 'sd_refresh_interval': '1'})
        self.assertEqual(module['sd_refresh_interval'], 5, '最小 5 秒')
        module, _ = load({**VALID, 'sd_refresh_interval': 'abc'})
        self.assertEqual(module['sd_refresh_interval'], 30, '非法值回退到 30')
        module, _ = load({**VALID, 'sd_refresh_interval': ''})
        self.assertEqual(module['sd_refresh_interval'], 30, '空值回退到 30')

    def test_cors_origins(self):
        module, _ = load({**VALID, 'cors_origins': 'https://ops.example.com, https://ops2.example.com ,'})
        self.assertEqual(module['cors_origins'], ['https://ops.example.com', 'https://ops2.example.com'])

    def test_cache_ttls_can_be_disabled_and_invalid_falls_back(self):
        module, _ = load({**VALID, 'consul_kv_cache_ttl': '0', 'metrics_cache_ttl': '0'})
        self.assertEqual((module['consul_kv_cache_ttl'], module['metrics_cache_ttl']), (0, 0))
        module, _ = load({**VALID, 'metrics_cache_ttl': 'not-a-number'})
        self.assertEqual(module['metrics_cache_ttl'], 30)
        module, _ = load({**VALID, 'metrics_cache_ttl': '90.5'})
        self.assertEqual(module['metrics_cache_ttl'], 90.5)

    def test_cache_ttl_never_becomes_infinite(self):
        """缓存时间不能是无穷大，也不能大到等于永不过期。

        指标接口的数据带有云厂商的时间戳，Prometheus 会丢弃过旧的样本；
        Consul 读取缓存依赖「写入后失效」，别的进程或副本的写入不会让本进程的缓存失效。
        """
        for key, default in (('consul_kv_cache_ttl', 5), ('metrics_cache_ttl', 30)):
            for raw in ('inf', '-inf', 'nan', 'Infinity', '-1'):
                with self.subTest(key=key, value=raw):
                    module, error = load({**VALID, key: raw})
                    self.assertIsNone(error, error)
                    self.assertEqual(module[key], default, f'{key}={raw!r} 应回退到默认值')

    def test_metrics_cache_ttl_is_capped(self):
        """指标缓存最长 5 分钟：再长的话返回的都是 Prometheus 会丢弃的旧样本。"""
        for raw in ('300', '301', '600', '1e300', '99999999999'):
            with self.subTest(value=raw):
                module, error = load({**VALID, 'metrics_cache_ttl': raw})
                self.assertIsNone(error, error)
                self.assertEqual(module['metrics_cache_ttl'], 300.0)
        module, _ = load({**VALID, 'metrics_cache_ttl': '120'})
        self.assertEqual(module['metrics_cache_ttl'], 120.0)

    def test_consul_cache_ttl_is_capped_at_one_day(self):
        module, _ = load({**VALID, 'consul_kv_cache_ttl': '99999999999'})
        self.assertEqual(module['consul_kv_cache_ttl'], 86400.0)
        module, _ = load({**VALID, 'consul_kv_cache_ttl': '3600'})
        self.assertEqual(module['consul_kv_cache_ttl'], 3600.0)

    def test_cloud_api_concurrency_is_bounded(self):
        """云 API 并发数：默认 8，限制在 1~32，非法值回退。"""
        expected = {'8': 8, '1': 1, '16': 16, '0': 1, '999': 32, '-5': 1,
                    'abc': 8, '': 8, '2.5': 8, ' 12 ': 12}
        for raw, want in expected.items():
            with self.subTest(value=raw):
                module, error = load({**VALID, 'cloud_api_concurrency': raw})
                self.assertIsNone(error, error)
                self.assertEqual(module['cloud_api_concurrency'], want)

    def test_log_level_is_upper_cased(self):
        module, _ = load({**VALID, 'log_level': 'debug'})
        self.assertEqual(module['log_level'], 'DEBUG')


if __name__ == '__main__':
    unittest.main()
